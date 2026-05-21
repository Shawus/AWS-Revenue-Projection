import json
import logging
import os
import sys

import boto3
import botocore
from dotenv import load_dotenv

# Add project root directory to PYTHONPATH
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '../..')))

load_dotenv(dotenv_path=os.path.abspath(os.path.join(os.path.dirname(__file__), '../../config/.env')))


logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)



class AWSForecast:
    """
    Base class for AWS Forecast operations
    """
    def __init__(self):
        self.forecast_client = boto3.client(
            'forecast',
            region_name=os.getenv('REGION_NAME'),
            aws_access_key_id=os.getenv('AWS_ACCESS_KEY_ID'),
            aws_secret_access_key=os.getenv('AWS_SECRET_ACCESS_KEY')
        )


class Dataset(AWSForecast):
    """
    Dataset related operations
    """
    def create_dataset_group(self, dataset_group_name: str, dataset_arns: list, domain: str="INVENTORY_PLANNING") -> str:
        """
        Create a dataset group
        """
        try:
            response = self.forecast_client.create_dataset_group(
                DatasetGroupName=dataset_group_name,
                Domain=domain,
                DatasetArns=dataset_arns
            )
            return response['DatasetGroupArn']
        except Exception as e:
            logger.error(f"Error creating dataset group: {e}")

    def create_dataset(self, dataset_name: str, dataset_type: str, data_frequency: str, schema: dict, domain: str="INVENTORY_PLANNING") -> str:
        """
        Create a dataset
        """
        try:
            response = self.forecast_client.create_dataset(
                DatasetName=dataset_name,
                Domain=domain,
                DatasetType=dataset_type,
                DataFrequency=data_frequency,
                Schema=schema
            )
            return response['DatasetArn']
        except Exception as e:
            logger.error(f"Error creating dataset: {e}")

    def create_dataset_import_job(self, dataset_import_job_name: str, dataset_arn: str, datasource: dict, import_mode: str = "FULL") -> str:
        """
        Create a dataset import job
        """
        try:
            response = self.forecast_client.create_dataset_import_job(
                DatasetImportJobName=dataset_import_job_name,
                DatasetArn=dataset_arn,
                DataSource=datasource,
                TimestampFormat="yyyy-MM-dd",
                ImportMode=import_mode
            )
            return response['DatasetImportJobArn']
        except Exception as e:
            logger.error(f"Error creating dataset import job: {e}")

    # def describe_dataset_import_job(self, dataset_import_job: str):
    #     try:
    #         response = self.forecast.client.describe_dataset_import_job(
    #             DatasetImportArn = dataset_import_job
    #         )
    #         return response
    #     except Exception as e:
    #         logger.info(f"Error Describe Dataset Import Job: {e}")

    def list_dataset_import_jobs(self):
        """
        List dataset import jobs
        """
        try:
            response = self.forecast_client.list_dataset_import_jobs()
            return response['DatasetImportJobs']
        except Exception as e:
            logger.error(f"Error listing dataset import jobs: {e}")
            return []

class Forecast(AWSForecast):
    """
    Forecast related operations
    """
    def create_auto_predictor(self, predictor_name: str, dataset_group_arn: str, forecast_frequency: str, forecast_horizon: int) -> str:
        """
        Create an auto predictor
        """
        try:
            response = self.forecast_client.create_auto_predictor(
                PredictorName=predictor_name,
                DataConfig={"DatasetGroupArn": dataset_group_arn},
                ForecastFrequency=forecast_frequency,
                ForecastHorizon=forecast_horizon
            )
            return response["PredictorArn"]
        except Exception as e:
            logger.error(f"Error creating auto predictor: {e}")

    # def create_explainability(self, explainability_name: str, resource_arn: str, time_point_granularity: str, time_series_granularity: str, data_source: dict, enable_visualization: bool=True) -> dict:
    #     """
    #     Create explainability for a forecast
    #     """
    #     try:
    #         response = self.forecast_client.create_explainability(
    #             ExplainabilityName=explainability_name,
    #             ResourceArn=resource_arn,
    #             ExplainabilityConfig={
    #                 "TimeSeriesGranularity": time_series_granularity,
    #                 "TimePointGranularity": time_point_granularity
    #             },
    #             DataSource=data_source,
    #             EnableVisualization=enable_visualization
    #         )
    #         return response
    #     except Exception as e:
    #         logger.error(f"Error creating explainability: {e}")
            
    def create_forecast(self, forecast_name: str, predictor_arn: str, forecast_type:list) -> str:
        """
        Create a forecast
        ForecastTypes (list) 
            The quantiles at which probabilistic forecasts are generated. You can currently specify up to 5 quantiles per forecast. Accepted values include 0.01 to 0.99 (increments of .01 only) and mean. The mean forecast is different from the median (0.50) when the distribution is not symmetric (for example, Beta and Negative Binomial)
            The default quantiles are the quantiles you specified during predictor creation. If you didn’t specify quantiles, the default values are ["0.1", "0.5", "0.9"]

        """
        try:
            response = self.forecast_client.create_forecast(
                ForecastName=forecast_name,
                PredictorArn=predictor_arn,
                ForecastTypes=forecast_type
            )
            return response
        except Exception as e:
            logger.error(f"Error creating forecast: {e}")

    # def get_accuracy_metrics(self, predictor_arn: str) -> dict:
    #     """
    #     Get accuracy metrics of a predictor
    #     """
    #     try:
    #         response = self.forecast_client.get_accuracy_metrics(PredictorArn=predictor_arn)
    #         return response
    #     except Exception as e:
    #         logger.error(f"Error getting accuracy metrics: {e}")
    
    def create_forecast_export_job(self, forecast_export_job_name: str, forecast_arn: str, destination: dict):
        try:
            response = self.forecast_client.create_forecast_export_job(
                ForecastExportJobName=forecast_export_job_name,
                ForecastArn=forecast_arn,
                Destination=destination
            )
            return response["ForecastExportJobArn"]
        except Exception as e:
            logger.error(f"Error creating forecast export job: {e}")
              
    def list_forecast_export_job(self):
        """
        List forecast export job
        """
        try:
            response = self.forecast_client.list_forecast_export_jobs()
            return response["ForecastExportJobs"]
        except Exception as e:
            logger.error(f"Error listing forecast export job: {e}")
            return []
        
    def list_predictors(self):
        """
        List predictor job
        """
        try:
            response = self.forecast_client.list_predictors()
            return response["Predictors"]
        except Exception as e:
            logger.error(f"Error listing predictors job: {e}")
            return []
        
    def list_create_forecasts(self):
        """
        List create forecast job
        """
        try:
            response = self.forecast_client.list_forecasts()
            if 'Forecasts' in response:
                return response['Forecasts']
            else:
                logger.error("No 'Forecasts' key in response")
                return []
        except Exception as e:
            logger.error(f"Error listing create forecast job: {e}")
            return []


class S3:
    """
    S3 operations
    """
    def __init__(self):
        self.s3_client = boto3.client(
            's3',
            region_name=os.getenv('REGION_NAME'),
            aws_access_key_id=os.getenv('AWS_ACCESS_KEY_ID'),
            aws_secret_access_key=os.getenv('AWS_SECRET_ACCESS_KEY')
        )

    def create_bucket(self, bucket_name: str):
        """
        Create an S3 bucket
        """
        try:
            self.s3_client.create_bucket(
                Bucket=bucket_name,
                CreateBucketConfiguration={'LocationConstraint': os.getenv('REGION_NAME')}
            )
            logger.info(f"Bucket {bucket_name} created successfully.")
        except Exception as e:
            logger.error(f"Error creating bucket {bucket_name}: {e}")

    def upload_file(self, file_name: str, bucket_name: str, object_name: str = None):
        """
        Upload a file to an S3 bucket
        """
        if object_name is None:
            object_name = file_name

        try:
            self.s3_client.upload_file(file_name, bucket_name, object_name)
            logger.info(f"File {file_name} uploaded to {bucket_name}/{object_name} successfully.")
        except Exception as e:
            logger.error(f"Error uploading file {file_name} to {bucket_name}/{object_name}: {e}")

    def list_files(self, bucket_name: str):
        """
        List files in an S3 bucket
        """
        try:
            response = self.s3_client.list_objects_v2(Bucket=bucket_name)
            if 'Contents' in response:
                for obj in response['Contents']:
                    logger.info(f"Found file: {obj['Key']}")
            else:
                logger.info(f"No files found in bucket {bucket_name}.")
        except Exception as e:
            logger.error(f"Error listing files in bucket {bucket_name}: {e}")

    def download_file(self, bucket_name: str, file_key: str, local_file_path: str):
        """
        Download a single file from an S3 bucket to a local path
        """
        try:
            self.s3_client.download_file(bucket_name, file_key, local_file_path)
            logger.info(f"Downloaded {file_key} to {local_file_path}")
        except Exception as e:
            logger.error(f"Error downloading file {file_key} from bucket {bucket_name}: {e}")

    def list_files(self, bucket_name: str):
        """
        List all files in an S3 bucket
        """
        try:
            response = self.s3_client.list_objects_v2(Bucket=bucket_name)
            if 'Contents' in response:
                return [obj['Key'] for obj in response['Contents']]
            else:
                logger.info(f"No files found in bucket {bucket_name}.")
                return []
        except Exception as e:
            logger.error(f"Error listing files in bucket {bucket_name}: {e}")
            return []

class IAM:
    """ Helper class for IAM operations. """
    
    def __init__(self):
        self.iam_client = boto3.client(
            "iam", 
            region_name=os.getenv('REGION_NAME'), 
            aws_access_key_id=os.getenv('AWS_ACCESS_KEY_ID'), 
            aws_secret_access_key=os.getenv('AWS_SECRET_ACCESS_KEY')
        )

    def create_iam_role(self, role_name: str, assume_role_policy_document: str) -> dict:
        """ Create IAM role. """
        try:
            response = self.iam_client.create_role(
                RoleName=role_name, 
                AssumeRolePolicyDocument=assume_role_policy_document
            )
            return response['Role']
        except botocore.exceptions.ClientError as error:
            if error.response['Error']['Code'] == 'EntityAlreadyExists':
                return self.get_role(role_name)
            else:
                raise error

    def get_role(self, role_name: str) -> dict:
        """ Get IAM role details. """
        response = self.iam_client.get_role(RoleName=role_name)
        return response['Role']

    def create_policy(self, policy_name: str, policy_document: dict) -> str:
        """ Create or get an existing policy and return the policy ARN. """
        try:
            response = self.iam_client.create_policy(
                PolicyName=policy_name,
                PolicyDocument=json.dumps(policy_document)
            )
            return response['Policy']['Arn']
        except botocore.exceptions.ClientError as error:
            if error.response['Error']['Code'] == 'EntityAlreadyExists':
                return self.get_policy_arn(policy_name)
            else:
                raise error

    def get_policy_arn(self, policy_name: str) -> str:
        """ Get the ARN of an existing policy. """
        response = self.iam_client.get_policy(
            PolicyArn=f'arn:aws:iam::{os.getenv("AWS_ACCOUNT_ID")}:policy/{policy_name}'
        )
        return response['Policy']['Arn']

    def attach_policy_to_role(self, role_name: str, policy_arn: str):
        """ Attach a policy to a role. """
        try:
            self.iam_client.attach_role_policy(
                RoleName=role_name,
                PolicyArn=policy_arn
            )
        except botocore.exceptions.ClientError as error:
            raise error