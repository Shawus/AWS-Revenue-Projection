# AWS Forecast Demand Forecasting Pipeline

An end-to-end monthly demand forecasting pipeline leveraging **AWS Forecast** for multi-category product demand prediction. The system processes historical sales order data, applies feature engineering and selection, trains time-series models on AWS Forecast, and evaluates prediction accuracy.

## Architecture

```
Sales Order Data (CSV)
    │
    ▼
┌─────────────────────────────────┐
│  Step 1: Data Preprocessing     │  src/data_processing/
│  - Load & split by category     │
│  - Aggregate to monthly series  │
│  - Feature Engineering          │
│  - Correlation + RFE Selection  │
└─────────────────────────────────┘
    │
    ▼
┌─────────────────────────────────┐
│  Step 2: Upload to S3           │  utils/upload_data_s3.py
└─────────────────────────────────┘
    │
    ▼
┌─────────────────────────────────┐
│  Step 3: AWS Forecast Training  │  src/Modeling/forecast.py
│  - Create Datasets & Groups     │
│  - Auto Predictor (6-month)     │
│  - Generate Forecasts           │
│  - Export Results to S3         │
└─────────────────────────────────┘
    │
    ▼
┌─────────────────────────────────┐
│  Step 4: Download Results       │  utils/download_data_s3.py
│  - Merge forecast CSVs          │
└─────────────────────────────────┘
    │
    ▼
┌─────────────────────────────────┐
│  Step 5: Evaluation             │  src/evaluation/aws_accuracy.py
│  - MAPE accuracy assessment     │
│  - Category-level breakdown     │
└─────────────────────────────────┘
```

## Key Features

- **Dual-stream forecasting**: Separate pipelines for order-based and shipment-based product categories
- **Feature engineering**: Lag features (1, 3, 6, 12 months), rolling statistics (mean, median, quantiles, std), grouped aggregations by category/sub-category/product line
- **Two-stage feature selection**: Correlation filtering (>80% occurrence threshold) → Recursive Feature Elimination (RFE) with RandomForest
- **Backtest versioning**: Multiple monthly snapshots for walk-forward validation
- **Job orchestration**: Throttled concurrent AWS operations (max 3 per type) to respect API limits

## Project Structure

```
├── config/
│   ├── config.yaml          # Pipeline configuration (paths, categories)
│   ├── .env.example         # Environment variable template
│   ├── __init__.py          # Config loader
│   └── logging_config.py    # Logging setup
├── src/
│   ├── data_processing/
│   │   ├── AWS_processing.py          # Main preprocessing pipeline (Step 1)
│   │   ├── load_data.py               # CSV data loading
│   │   └── preprocessing_functions.py  # Feature engineering & utilities
│   ├── Modeling/
│   │   ├── aws_helper.py     # AWS SDK wrappers (Forecast, S3, IAM)
│   │   ├── forecast.py       # Training & prediction orchestration (Step 3)
│   │   └── utils.py          # Dataset group generation helpers
│   └── evaluation/
│       └── aws_accuracy.py   # Forecast accuracy evaluation (Step 5)
├── utils/
│   ├── upload_data_s3.py     # Upload training data to S3 (Step 2)
│   ├── download_data_s3.py   # Download forecast results from S3 (Step 4)
│   ├── delete_data_s3.py     # Clean S3 data
│   └── *.sh                  # AWS CLI cleanup scripts
├── data/                     # Local data directory (gitignored)
│   └── raw/                  # Input CSV files
│       ├── sales_orders.csv
│       └── product_categories.csv
├── generate_sample_data.py   # Generate sample data for testing
├── requirements.txt          # Python dependencies
└── .gitignore
```

## Data Format

### Input: `data/raw/sales_orders.csv`
| Column | Type | Description |
|--------|------|-------------|
| product_id | string | Unique product identifier |
| order_date | date | Order/demand date (YYYY-MM-DD) |
| quantity | integer | Order quantity |

### Input: `data/raw/product_categories.csv`
| Column | Type | Description |
|--------|------|-------------|
| product_id | string | Unique product identifier |
| category | string | Main category (determines forecast stream) |
| sub_category | string | Sub-category for feature grouping |
| product_line | string | Product line for feature grouping |
| abc_class | string | ABC classification (A/B/C) |

## Setup

### Prerequisites
- Python 3.10+
- AWS Account with Forecast service access

### Installation

```bash
# Clone the repository
git clone https://github.com/your-username/aws-forecast-demand-pipeline.git
cd aws-forecast-demand-pipeline

# Install dependencies
pip install -r requirements.txt

# Generate sample data for testing
python generate_sample_data.py

# Configure environment
cp config/.env.example config/.env
# Edit config/.env with your AWS credentials
```

### Configuration

1. Copy `config/.env.example` to `config/.env` and fill in:
   - AWS credentials (access key, secret, region)
   - S3 bucket name

2. Update `config/config.yaml` to configure:
   - Product category assignments for each forecast stream
   - File paths (defaults work with the sample data)

## Usage

Execute the pipeline steps sequentially:

```bash
# Step 1: Data preprocessing (loads CSV, engineers features, selects features)
cd src/data_processing
python AWS_processing.py

# Step 2: Upload training data to S3
cd ../../utils
python upload_data_s3.py

# Step 3: Run AWS Forecast training & prediction
cd ../src/Modeling
python forecast.py

# Step 4: Download results
cd ../../utils
python download_data_s3.py

# Step 5: Evaluate accuracy
cd ../src/evaluation
python aws_accuracy.py
```

## Technical Details

### AWS Forecast Configuration
- **Domain**: INVENTORY_PLANNING
- **Frequency**: Monthly (M)
- **Horizon**: 6 months
- **Predictor**: AutoPredictor
- **Quantile**: P50

### Feature Engineering Pipeline
1. **Lag features**: 1, 3, 6, 12 month lags of demand
2. **Rolling statistics**: Mean, median, Q25, Q75, std over windows [2, 3, 6, 12]
3. **Grouped aggregations**: By product, category, sub_category, product_line
4. **Correlation filter**: Remove features with >80% occurrence of high correlation across products
5. **RFE selection**: Select top 22 features using RandomForest estimator

### Evaluation
- **Metric**: MAPE (Mean Absolute Percentage Error), capped at 100%
- **Method**: Walk-forward validation with monthly backtest versions
- **Comparison**: N+2 month ahead forecasts vs actual demand

## Tech Stack

- **Cloud**: AWS Forecast, S3, IAM (boto3)
- **Data**: pandas, numpy
- **ML**: scikit-learn (RFE, RandomForest, StandardScaler)
- **Config**: python-dotenv, PyYAML
