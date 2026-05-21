# List all autopredictors
REGION="${REGION_NAME:-us-east-1}"

echo "Listing all autopredictors..."
autopredictors=$(aws forecast list-predictors --region $REGION --query 'Predictors[*].PredictorArn' --output text)

if [ -z "$autopredictors" ]; then
  echo "No autopredictors found."
else
  echo "Autopredictors found:"
  echo "$autopredictors"
  # Delete all autopredictors
  for autopredictor_arn in $autopredictors; do
    echo "Deleting autopredictor: $autopredictor_arn"
    aws forecast delete-predictor --region $REGION --predictor-arn $autopredictor_arn
  done
fi