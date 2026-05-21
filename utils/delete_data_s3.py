import sys
import os
import logging

import boto3
from dotenv import load_dotenv


# Add project root directory to PYTHONPATH
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '../')))

load_dotenv(dotenv_path=os.path.abspath(os.path.join(os.path.dirname(__file__), '../config/.env')))


logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)



s3 = boto3.client('s3',
                  region_name=os.getenv('REGION_NAME'),
                  aws_access_key_id=os.getenv('AWS_ACCESS_KEY_ID'),
                  aws_secret_access_key=os.getenv('AWS_SECRET_ACCESS_KEY'))


# Define the bucket name and the folder path
bucket_name = os.getenv('S3_BUCKET_NAME', 'your-s3-bucket-name')
folder_path = 'data/output_data/'  # Set the S3 folder path to delete

# List and delete all objects within the specified folder
def delete_s3_folder(bucket_name, folder_path):
    try:
        # List all objects in the specified folder
        response = s3.list_objects_v2(Bucket=bucket_name, Prefix=folder_path)
        if 'Contents' in response:
            objects_to_delete = [{'Key': obj['Key']} for obj in response['Contents']]
            # Delete all objects in the specified folder
            delete_response = s3.delete_objects(
                Bucket=bucket_name,
                Delete={'Objects': objects_to_delete}
            )
            print(f"Deleted objects: {delete_response}")
        else:
            print("The folder is already empty or does not exist.")
    except Exception as e:
        print(f"Error deleting folder {folder_path} in bucket {bucket_name}: {str(e)}")


if __name__ == "__main__":
    delete_s3_folder(bucket_name, folder_path)
