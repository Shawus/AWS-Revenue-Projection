import os
import sys

from dotenv import load_dotenv

# Add project root directory to PYTHONPATH
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '../')))
from config import config
from src.Modeling.aws_helper import S3

# Load environment variables
load_dotenv(dotenv_path=os.path.abspath(os.path.join(os.path.dirname(__file__), '../config/.env')))

def upload_folder(s3, folder_path: str, bucket_name: str, s3_folder_path: str = ''):
    """
    Upload a folder to an S3 bucket
    """
    for root, dirs, files in os.walk(folder_path):
        for file in files:
            file_path = os.path.join(root, file)
            relative_path = os.path.relpath(file_path, folder_path)
            s3_file_path = os.path.join(s3_folder_path, relative_path).replace('\\', '/')
            s3.upload_file(file_path, bucket_name, s3_file_path)

# Set up paths and initialize S3 helper
bucket_name = os.getenv('S3_BUCKET_NAME', 'your-s3-bucket-name')
local_base_path = os.path.join(os.path.dirname(__file__), '..', 'data')
s3_base_path = 'data'

s3 = S3()

# Upload the folder to S3
upload_folder(s3, local_base_path, bucket_name, s3_base_path)

