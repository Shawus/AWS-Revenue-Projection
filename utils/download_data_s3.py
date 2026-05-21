import os
import sys
import pandas as pd

import datetime

import shutil

# Add project root directory to PYTHONPATH
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '../')))
from dotenv import load_dotenv

from config import config
from src.Modeling.aws_helper import S3

load_dotenv(dotenv_path=os.path.abspath(os.path.join(os.path.dirname(__file__), '../config/.env')))


bucket_name = os.getenv('S3_BUCKET_NAME', 'your-s3-bucket-name')
local_directory = os.path.join(os.path.dirname(__file__), '..')
    
def download_all_files_from_s3(bucket_name, local_directory):
    s3 = S3()

    if not os.path.exists(local_directory):
        os.makedirs(local_directory)

    files = s3.list_files(bucket_name)

    if not files:
        print(f"No files found in bucket {bucket_name}.")
        return

    for file_key in files:
        
        new_file_key = file_key.replace('data/output_data', 'forecast_result')
        local_file_path = os.path.join(local_directory, new_file_key)
        
        if not os.path.exists(os.path.dirname(local_file_path)):
            os.makedirs(os.path.dirname(local_file_path))
        s3.download_file(bucket_name, file_key, local_file_path)


# Download all files from the bucket to local directory
download_all_files_from_s3(bucket_name, local_directory)




# Define the base directory where your data is stored
fcst_base_directory = config["base_directory"] + "/data" + '/forecast_result'

# Get the current year and month
current_time = datetime.datetime.now()
year_month = current_time.strftime("%b_%y")  # Format as Aug_24

# Define the forecast folder names dynamically based on the current year and month
forecast_folders = [f'{year_month}_version_shipment_forecast', f'{year_month}_version_so_forecast']

# Create a new folder for the current year and month
new_folder_path = os.path.join(fcst_base_directory, year_month)
os.makedirs(new_folder_path, exist_ok=True)

# Function to concatenate CSV files and save the result
def concatenate_csv_files(source_folder, output_filename):
    csv_files = [f for f in os.listdir(source_folder) if f.endswith('.csv')]
    dataframes = [pd.read_csv(os.path.join(source_folder, csv_file)) for csv_file in csv_files]
    concatenated_df = pd.concat(dataframes, ignore_index=True)
    output_file_path = os.path.join(new_folder_path, output_filename)
    concatenated_df.to_csv(output_file_path, index=False)
    print(f'Saved concatenated file to {output_file_path}')


# Loop through each forecast folder and process the CSV files
for folder in forecast_folders:
    source_folder_path = os.path.join(fcst_base_directory, folder)
    if 'shipment' in folder:
        output_filename = f'{year_month}_shipment_forecast.csv'
    elif 'so' in folder:
        output_filename = f'{year_month}_so_forecast.csv'
    else:
        continue  # Skip folders that do not match the expected pattern

    concatenate_csv_files(source_folder_path, output_filename)

for folder in forecast_folders:
    source_folder_path = os.path.join(fcst_base_directory, folder)
    shutil.rmtree(source_folder_path)
    