# %%
"""
AWS Forecast Training & Prediction Pipeline
============================================
Step 3 of the pipeline:
- Creates IAM roles and policies for AWS Forecast
- Scans training data folders and creates dataset schemas
- Creates Dataset Groups, Datasets, and Import Jobs
- Trains AutoPredictors (6-month horizon, monthly frequency)
- Generates forecasts and exports results to S3
"""

import os
import sys
import time
import posixpath

import aws_helper
import botocore
import pandas as pd
import yaml
from dotenv import load_dotenv

from config.logging_config import setup_logger

logger = setup_logger(__name__)

# Define the project root directory
project_root = os.path.abspath(os.path.join(os.getcwd(), '../..'))

# Load environment variables
dotenv_path = os.path.join(project_root, 'config', '.env')
load_dotenv(dotenv_path=dotenv_path)

# Add project root directory to PYTHONPATH
sys.path.append(project_root)

from config import config


# %%
# =============================================================================
# Helper Functions
# =============================================================================

# Helper function to create or get existing policy
def create_or_get_policy(policy_name, policy_document):
    policy_arn = None
    try:
        policy_arn = iam_helper.create_policy(policy_name, policy_document)
        logger.info(f"Policy '{policy_name}' created successfully.")
        logger.info(f"Policy ARN: {policy_arn}")
    except botocore.exceptions.ClientError as error:
        if error.response['Error']['Code'] == 'EntityAlreadyExists':
            policy_arn = iam_helper.get_policy_arn(policy_name)
            logger.info(f"Policy '{policy_name}' already exists. Using existing policy ARN: {policy_arn}")
        else:
            logger.error(f"Error creating policy '{policy_name}': {error}")
    return policy_arn

# %%
def create_import_job(dataset_helper, role_arn, dataset_arn, schema_file_path, base_name, parent_name, s3_base_path, training_data_path):
    try:
        # Construct S3 path
        s3_path = posixpath.join(s3_base_path, training_data_path, parent_name, base_name, os.path.basename(schema_file_path))

        logger.info(f"S3 path: {s3_path}")
        
        # Configure data source
        datasource = {
            "S3Config": {
                "Path": s3_path,
                "RoleArn": role_arn,
            }
        }
        
        # Set dataset import job name
        dataset_import_job_name = f"{os.path.basename(dataset_arn)}_import_job"
        
        # Create dataset import job
        dataset_import_job_arn = dataset_helper.create_dataset_import_job(
            dataset_import_job_name=dataset_import_job_name,
            dataset_arn=dataset_arn,
            datasource=datasource
        )
        logger.info(f"Created dataset import job {dataset_import_job_name} with ARN: {dataset_import_job_arn}")
    except Exception as e:
        logger.error(f"Error creating dataset import job for {dataset_arn}: {e}")

# %%
def generate_related_schema(file_paths: list) -> list:
    """
    Generate the schema for related time series by reading the columns from a list of CSV files.
    Maps internal column names to AWS Forecast expected names.
    """
    schemas = []
    for file_path in file_paths:
        try:
            df = pd.read_csv(file_path)
            
            schema = {
                "Attributes": [
                    {"AttributeName": "timestamp", "AttributeType": "timestamp"} if col == "order_date" else
                    {"AttributeName": "item_id", "AttributeType": "string"} if col == "product_id" else
                    {"AttributeName": col, "AttributeType": "integer"} for col in df.columns
                ]
            }
            schemas.append(schema)
        except Exception as e:
            logger.error(f"Error generating related schema for file {file_path}: {e}")
            raise e
    return schemas

# %%
def generate_target_schema(file_path: str) -> dict:
    """
    Generate the schema for target time series by reading the columns from a CSV file.
    Maps internal column names to AWS Forecast expected names.
    """
    try:
        df = pd.read_csv(file_path)
        schema = {
            "Attributes": [
                {"AttributeName": "timestamp", "AttributeType": "timestamp"} if col == "order_date" else
                {"AttributeName": "item_id", "AttributeType": "string"} if col == "product_id" else
                {"AttributeName": "demand", "AttributeType": "float"} if col == "monthly_qty" else
                {"AttributeName": col, "AttributeType": "string"} for col in df.columns
            ]
        }
        return schema
    except Exception as e:
        logger.error(f"Error generating target schema for file {file_path}: {e}")
        raise e

# %%
def wait_for_dataset_import_to_complete(dataset_helper, max_jobs=3):
    while True:
        active_jobs = [job for job in dataset_helper.list_dataset_import_jobs() if job['Status'] in ['CREATE_PENDING', 'CREATE_IN_PROGRESS']]
        if len(active_jobs) < max_jobs:
            break
        logger.info(f"There are {len(active_jobs)} import dataset jobs, waiting...")
        time.sleep(60)  # Wait 60 seconds before checking again

# %%
def wait_for_predictor_job_to_complete(dataset_helper, max_jobs=3):
    while True:
        active_jobs = [job for job in dataset_helper.list_predictors() if job['Status'] in ['CREATE_PENDING', 'CREATE_IN_PROGRESS']]
        if len(active_jobs) < max_jobs:
            break
        logger.info(f"There are {len(active_jobs)} predictor jobs, waiting...")
        time.sleep(60)  # Wait 60 seconds before checking again

# %%
def wait_for_create_forecasts_to_complete(dataset_helper, max_jobs=3):
    while True:
        active_jobs = [job for job in dataset_helper.list_create_forecasts() if job['Status'] in ['CREATE_PENDING', 'CREATE_IN_PROGRESS']]
        if len(active_jobs) < max_jobs:
            break
        logger.info(f"There are {len(active_jobs)} forecast jobs, waiting ...")
        time.sleep(60)  # Wait 60 seconds before checking again

# %%
def wait_for_forecast_export_job_to_complete(dataset_helper, max_jobs=3):
    while True:
        active_jobs = [job for job in dataset_helper.list_forecast_export_job() if job['Status'] in ['CREATE_PENDING', 'CREATE_IN_PROGRESS']]
        if len(active_jobs) < max_jobs:
            break
        logger.info(f"There are {len(active_jobs)} forecast export jobs, waiting...")
        time.sleep(60)  # Wait 60 seconds before checking again

# %%
def get_subfolders(path):
    """Get all subfolders under the specified path."""
    return [os.path.join(path, f) for f in os.listdir(path) if os.path.isdir(os.path.join(path, f))]

# %%
# =============================================================================
# IAM Role Setup (reuse existing if already created)
# =============================================================================

# Initialize IAMHelper
iam_helper = aws_helper.IAM()

#* IAM role name and permission configuration
role_name = "MyForecastRole"
assume_role_policy_document = '''
{
    "Version": "2012-10-17",
    "Statement": [
        {
            "Effect": "Allow",
            "Principal": {
                "Service": "forecast.amazonaws.com"
            },
            "Action": "sts:AssumeRole"
        }
    ]
}
'''.strip()

try:
    # Create IAM role
    role_response = iam_helper.create_iam_role(role_name, assume_role_policy_document)
    role_name = role_response["RoleName"]
    role_arn = role_response['Arn']
    logger.info(f"Role created successfully: {role_response}")
    logger.info(f"Role Name: {role_name}")
    logger.info(f"ARN: {role_arn}")
except botocore.exceptions.ClientError as error:
    if error.response['Error']['Code'] == 'EntityAlreadyExists':
        # Get the existing role's ARN
        try:
            existing_role = iam_helper.get_role(role_name)
            role_arn = existing_role['Arn']
            logger.info(f"Role already exists. Using existing role ARN: {role_arn}")
        except botocore.exceptions.ClientError as get_role_error:
            logger.error(f"Error getting the existing role: {get_role_error}")
            raise get_role_error
    else:
        logger.error(f"Error creating role: {error}")
        raise error

# %%
# =============================================================================
# IAM Policies - Attach to Role
# =============================================================================

# Define S3 bucket policy
s3_bucket_name = os.getenv('S3_BUCKET_NAME', 'your-s3-bucket-name')
s3_policy = {
    "Version": "2012-10-17",
    "Statement": [
        {
            "Effect": "Allow",
            "Action": "s3:*",
            "Resource": [
                f"arn:aws:s3:::{s3_bucket_name}/*"
            ]
        }
    ]
}

# Define Forecast policy
forecast_policy = {
    "Version": "2012-10-17",
    "Statement": [
        {
            "Effect": "Allow",
            "Action": "forecast:*",
            "Resource": "*"
        }
    ]
}


# Create or get S3 and Forecast policies
s3_policy_name = "S3AccessPolicy"
forecast_policy_name = "ForecastAccessPolicy"

s3_policy_arn = create_or_get_policy(s3_policy_name, s3_policy)
forecast_policy_arn = create_or_get_policy(forecast_policy_name, forecast_policy)

# Attach policies to role
role_name = role_name 

if s3_policy_arn:
    try:
        iam_helper.attach_policy_to_role(role_name, s3_policy_arn)
        logger.info(f"Policy '{s3_policy_name}' attached successfully to the role.")
    except botocore.exceptions.ClientError as error:
        logger.error(f"Error attaching policy '{s3_policy_name}': {error}")

if forecast_policy_arn:
    try:
        iam_helper.attach_policy_to_role(role_name, forecast_policy_arn)
        logger.info(f"Policy '{forecast_policy_name}' attached successfully to the role.")
    except botocore.exceptions.ClientError as error:
        logger.error(f"Error attaching policy '{forecast_policy_name}': {error}")


# %%
# =============================================================================
# Scan Training Data Folders to Determine Datasets（don't place training data under data/training_data/ if not training）
# =============================================================================

base_directory = config["base_directory"]
training_data_path = config["data_processing"]["training_data"]["base_path"]
month_path = os.path.join(base_directory, training_data_path)
# Initialize AWS Helper
dataset_helper = aws_helper.Dataset()

# init dataset group list
dataset_group_list = []

try:
    # Get the parent directory of base_training_path
    base_training_path = os.path.join(base_directory, training_data_path.replace("{month_year}", ""))
    
    # Get all month_year folders
    for month_year in get_subfolders(base_training_path):
        month_path = os.path.join(base_training_path, month_year)
        
        # Get full paths of all subfolders under month_year folder
        for subfolder in get_subfolders(month_path):
            dataset_group_list.append(subfolder)
except FileNotFoundError as e:
    logger.error(f"Error: {e}")
logger.info(f"Dataset group list: {dataset_group_list}")

# %%
logger.info(f"Number of dataset groups: {len(dataset_group_list)}")

# %%
# =============================================================================
# Create Dataset Group, Datasets, Schema and Import Jobs
# 1. create dataset schema
# 2. create dataset and bind with schema
# 3. add dataset to corresponding dataset group
# 4. create dataset import job to import data into Forecast
# =============================================================================

s3_base_path = config['s3']['base_path']
forecast = aws_helper.Forecast()

dataset_group_info = []

# First loop: process datasets and create dataset groups
for index, folder_path in enumerate(dataset_group_list):
    try:
        # Check if folder is empty
        if not os.listdir(folder_path):
            logger.info(f"Folder {folder_path} is empty, skipping.")
            continue

        # Extract base name from folder path
        base_name = os.path.basename(folder_path)
        parent_name = os.path.basename(os.path.dirname(folder_path))

        # Extract month, year, and version from parent name
        year, month, version = parent_name.split('_')
        # Ensure dataset group name starts with a letter
        dataset_group_name = f"{month}_{year}_{version}_{base_name}"

        # Collect dataset ARNs
        dataset_arns = []

        # Replace {month_year} in training_data_path
        training_data_path = training_data_path.replace("{month_year}", "")
        
        # Build S3 path without duplicating month_year
        s3_related_schema_file_path = os.path.join(s3_base_path, training_data_path, base_name, 'related_time_series.csv')
        s3_target_schema_file_path = os.path.join(s3_base_path, training_data_path, base_name, 'target_time_series.csv')

        # Process related time series schema
        related_schema_file_path = os.path.join(folder_path, 'related_time_series.csv')
        
        if os.path.isfile(related_schema_file_path):
            related_schema = generate_related_schema([related_schema_file_path])[0]
            logger.debug(f"Related schema: {related_schema}")
            
            # Create related time series dataset
            related_dataset_arn = dataset_helper.create_dataset(
                dataset_name=f"{dataset_group_name}_related",
                dataset_type="RELATED_TIME_SERIES",
                data_frequency="M",
                schema=related_schema
            )
            dataset_arns.append(related_dataset_arn)
            
            logger.info(f"Created related time series dataset: {related_dataset_arn}")
            
            # Ensure active jobs < 3 before submitting new import job
            wait_for_dataset_import_to_complete(dataset_helper)
            
            # Create related time series dataset import job
            create_import_job(dataset_helper, role_arn, related_dataset_arn, related_schema_file_path, base_name, parent_name, s3_base_path, training_data_path)
        else:
            logger.error(f"{related_schema_file_path} is not a valid file.")
        
        # Process target time series schema
        target_schema_file_path = os.path.join(folder_path, 'target_time_series.csv')
        if os.path.isfile(target_schema_file_path):
            target_schema = generate_target_schema(target_schema_file_path)
            
            # Create target time series dataset
            target_dataset_arn = dataset_helper.create_dataset(
                dataset_name=f"{dataset_group_name}_target",
                dataset_type="TARGET_TIME_SERIES",
                data_frequency="M",
                schema=target_schema
            )
            dataset_arns.append(target_dataset_arn)
            
            logger.info(f"Created target time series dataset: {target_dataset_arn}")
            
            # Ensure active jobs < 3 before submitting new import job
            wait_for_dataset_import_to_complete(dataset_helper)
            
            # Create target time series dataset import job
            create_import_job(dataset_helper, role_arn, target_dataset_arn, target_schema_file_path, base_name, parent_name, s3_base_path, training_data_path)
        else:
            logger.error(f"{target_schema_file_path} is not a valid file.")

        # Create dataset group
        dataset_group_arn = dataset_helper.create_dataset_group(
            dataset_group_name=dataset_group_name,
            dataset_arns=dataset_arns
        )
        
        logger.info(f"Created dataset group: {dataset_group_arn}")

        # Save dataset group info
        dataset_group_info.append((dataset_group_name, dataset_group_arn))

    except Exception as e:
        logger.error(f"Processing {folder_path} error: {e}")
        continue

# %%
# =============================================================================
# Train Models - Create Predictors
# =============================================================================

dataset_group_info

# %%
forcast = aws_helper.Forecast()
predictor_info = []

# Ensure active import jobs <= 3 before creating predictor
for dataset_group_name, dataset_group_arn in dataset_group_info:
    if not dataset_group_arn:
        logger.error(f"Dataset group ARN is None for dataset group {dataset_group_name}. Skipping predictor creation.")
        continue
    try:
        wait_for_dataset_import_to_complete(dataset_helper, 1)
        # Wait for import jobs to complete
        wait_for_predictor_job_to_complete(forecast)
        
        predictor_name = f"{dataset_group_name}_predictor"
        forecast_frequency = "M"
        forecast_horizon = 6

        predictor_arn = forecast.create_auto_predictor(
            predictor_name=predictor_name,
            dataset_group_arn=dataset_group_arn,
            forecast_frequency=forecast_frequency,
            forecast_horizon=forecast_horizon
        )
        if predictor_arn:
            logger.info(f"Created predictor: {predictor_arn}")
            predictor_info.append((dataset_group_name, predictor_arn))
        else:
            logger.error(f"Failed to create predictor for {dataset_group_name}, received None predictor ARN.")
    except Exception as e:
        logger.error(f"Error creating predictor for {dataset_group_name}: {e}")

# %%
# Create forecasts
forecast_info = []
forecast = aws_helper.Forecast()

for dataset_group_name, predictor_arn in predictor_info:
    try:
        wait_for_predictor_job_to_complete(forecast, max_jobs=1)
        # Wait for forecast training to complete
        wait_for_create_forecasts_to_complete(forecast, max_jobs=3)
        forecast_name = f"{dataset_group_name}_forecast"
        response = forecast.create_forecast(
            forecast_name,
            predictor_arn,
            ["0.5"]
        )
        forecast_arn = response['ForecastArn']
        logger.info(f"Created forecast: {forecast_arn}")
        forecast_info.append((forecast_name, forecast_arn))
    except Exception as e:
        logger.error(f"Error creating forecast for {dataset_group_name}: {e}")

# %%
# get output
for dataset_group_name, forecast_arn in forecast_info:
    forecast_export_job_name = f"{dataset_group_name}_export_job"
    destination = {
        "S3Config": {
            "Path": f"{s3_base_path}/data/output_data/{dataset_group_name}/",
            "RoleArn": role_arn
        }
    }
    try:
        wait_for_create_forecasts_to_complete(forecast, 1)
        wait_for_forecast_export_job_to_complete(forecast)
        forecast_export_job_arn = forecast.create_forecast_export_job(
            forecast_export_job_name=forecast_export_job_name,
            forecast_arn=forecast_arn,
            destination=destination
        )
        logger.info(f"Created forecast export job: {forecast_export_job_arn}")
    except Exception as e:
        logger.error(f"Error creating forecast export job for {dataset_group_name}: {e}")

# %%



