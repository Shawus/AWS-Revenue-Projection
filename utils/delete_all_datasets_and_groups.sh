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

# List all datasets
echo "Listing all datasets..."
datasets=$(aws forecast list-datasets --region $REGION --query 'Datasets[*].DatasetArn' --output text)

if [ -z "$datasets" ]; then
  echo "No datasets found."
else
  echo "Datasets found:"
  echo "$datasets"
  # Delete all datasets
  for dataset_arn in $datasets; do
    echo "Deleting dataset: $dataset_arn"
    aws forecast delete-dataset --region $REGION --dataset-arn $dataset_arn
  done
fi

# List all dataset groups
echo "Listing all dataset groups..."
dataset_groups=$(aws forecast list-dataset-groups --region $REGION --query 'DatasetGroups[*].DatasetGroupArn' --output text)

if [ -z "$dataset_groups" ]; then
  echo "No dataset groups found."
else
  echo "Dataset groups found:"
  echo "$dataset_groups"
  # Delete all dataset groups
  for dataset_group_arn in $dataset_groups; do
    echo "Deleting dataset group: $dataset_group_arn"
    aws forecast delete-dataset-group --region $REGION --dataset-group-arn $dataset_group_arn
  done
fi

echo "All dataset groups, datasets, and dataset import jobs have been deleted."