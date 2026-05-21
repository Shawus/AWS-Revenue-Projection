# Configuration
REGION="${REGION_NAME:-us-east-1}"

# List all dataset import jobs
echo "Listing all dataset import jobs..."
dataset_import_jobs=$(aws forecast list-dataset-import-jobs --region $REGION --query 'DatasetImportJobs[*].DatasetImportJobArn' --output text)

if [ -z "$dataset_import_jobs" ]; then
  echo "No dataset import jobs found."
else
  echo "Dataset import jobs found:"
  echo "$dataset_import_jobs"
  # Delete all dataset import jobs
  for dataset_import_job_arn in $dataset_import_jobs; do
    echo "Deleting dataset import job: $dataset_import_job_arn"
    aws forecast delete-dataset-import-job --region $REGION --dataset-import-job-arn $dataset_import_job_arn
  done
fi