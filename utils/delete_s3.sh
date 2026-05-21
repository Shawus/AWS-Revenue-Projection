# Configuration
REGION="${REGION_NAME:-us-east-1}"
BUCKET_NAME="${S3_BUCKET_NAME:-your-s3-bucket-name}"

# List all objects
echo "Listing all objects in the bucket $BUCKET_NAME..."
objects=$(aws s3api list-objects-v2 --bucket $BUCKET_NAME --query 'Contents[*].Key' --output text --region $REGION)

if [ -z "$objects" ]; then
  echo "No objects found in the bucket $BUCKET_NAME."
else
  echo "Objects found in the bucket:"
  echo "$objects"
  # Delete all objects
  for object_key in $objects; do
    echo "Deleting object: $object_key"
    aws s3api delete-object --bucket $BUCKET_NAME --key "$object_key" --region $REGION
  done
fi

echo "All objects in the bucket $BUCKET_NAME have been deleted."