# %%
"""
AWS Forecast Accuracy Evaluation
=================================
Step 5 of the pipeline:
- Extracts actual demand values for evaluation periods
- Loads AWS Forecast prediction results
- Computes MAPE and accuracy metrics
- Compares model-only vs post-processed forecasts
- Saves accuracy reports with product category breakdowns

Usage:
    cd src/evaluation
    python aws_accuracy.py
"""

import glob
import os
import re
import sys
from datetime import datetime

import numpy as np
import pandas as pd
from dateutil.relativedelta import relativedelta
from pandas.tseries.offsets import DateOffset
from sklearn.metrics import mean_absolute_percentage_error as mape
from dotenv import load_dotenv

# Project setup
base_directory = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '../..'))
sys.path.append(base_directory)

dotenv_path = os.path.join(base_directory, 'config', '.env')
load_dotenv(dotenv_path=dotenv_path)

from config import config
from config.logging_config import setup_logger
from src.data_processing import load_data, preprocessing_functions

logger = setup_logger(__name__)


# %%
# =============================================================================
# Load raw data for actual value extraction
# =============================================================================
sales_df = load_data.load_sales_orders(years_back=5)
product_df = load_data.load_product_categories()

# Category configuration
ORDER_BASED_CATEGORIES = config['product_categories']['order_based']
SHIPMENT_BASED_CATEGORIES = config['product_categories']['shipment_based']


# %%
# =============================================================================
# Determine month versions from forecast output folders
# =============================================================================
output_base_path = os.path.join(
    base_directory,
    config['data_processing']['output']['base_path_template'].replace("{month_year}", "")
)

# Scan output folders to determine available versions
month_version_list = []
if os.path.exists(output_base_path):
    month_version_list = [
        name for name in sorted(os.listdir(output_base_path))
        if os.path.isdir(os.path.join(output_base_path, name))
    ]

# Fallback: use configured versions if no output folders exist yet
if not month_version_list:
    month_version_list = ['24_Jan_version', '24_Feb_version', '24_Mar_version', '24_Apr_version']

logger.info(f"Evaluating versions: {month_version_list}")


# %%
# =============================================================================
# Compute actual_val_date (N+2 months forward from each version)
# =============================================================================
month_map = {
    'Jan': 1, 'Feb': 2, 'Mar': 3, 'Apr': 4, 'May': 5, 'Jun': 6,
    'Jul': 7, 'Aug': 8, 'Sep': 9, 'Oct': 10, 'Nov': 11, 'Dec': 12
}

actual_val_date = []

for version in month_version_list:
    match = re.match(r'(\d{2})_(\w{3})_version', version)
    if match:
        year_suffix = match.group(1)
        month_abbr = match.group(2)
        year = int('20' + year_suffix)
        month = month_map.get(month_abbr, 1)

        initial_date = datetime(year, month, 1)
        eval_date = initial_date + relativedelta(months=2)
        actual_val_date.append(eval_date.strftime('%Y-%m-%d'))

logger.info(f"Actual evaluation dates: {actual_val_date}")


# %%
# =============================================================================
# Extract actual values for each version
# =============================================================================

# Order-based actuals
order_actual_versions = {}
for i, date in enumerate(actual_val_date):
    actual_df = preprocessing_functions.extract_actual(
        sales_df, product_df, ORDER_BASED_CATEGORIES, date
    )
    order_actual_versions[f'actual_{month_version_list[i]}'] = actual_df

# Shipment-based actuals
shipment_actual_versions = {}
for i, date in enumerate(actual_val_date):
    actual_df = preprocessing_functions.extract_actual(
        sales_df, product_df, SHIPMENT_BASED_CATEGORIES, date
    )
    shipment_actual_versions[f'actual_{month_version_list[i]}'] = actual_df

logger.info(f"Extracted actuals for {len(order_actual_versions)} order-based versions")
logger.info(f"Extracted actuals for {len(shipment_actual_versions)} shipment-based versions")


# %%
# =============================================================================
# Load AWS Forecast results (merged CSV outputs)
# =============================================================================
merged_output_dir = os.path.join(base_directory, config['data_processing']['merged_output']['base_path'])

order_fcst_aws_versions = {}
shipment_fcst_aws_versions = {}

for idx, version in enumerate(month_version_list):
    for stream in ['order_open', 'shipment_open']:
        input_file = os.path.join(merged_output_dir, f'{version}_{stream}_forecast_merged.csv')

        if not os.path.exists(input_file):
            logger.warning(f"Forecast file not found: {input_file}")
            continue

        try:
            df = pd.read_csv(input_file)
            df['date'] = pd.to_datetime(df['date'])
            df = df[['item_id', 'date', 'p50']]
            df.rename(columns={'item_id': 'product_id', 'date': 'order_date', 'p50': 'fcst_qty'}, inplace=True)

            df['fcst_qty'] = df['fcst_qty'].round().astype(int).clip(lower=0)

            # Extract the N+2 month forecast
            min_date = df['order_date'].min()
            target_date = min_date + DateOffset(months=2)
            df = df[df['order_date'] == target_date]

            if stream == 'order_open':
                order_fcst_aws_versions[f'aws_fcst_{version}'] = df
            else:
                shipment_fcst_aws_versions[f'aws_fcst_{version}'] = df

        except Exception as e:
            logger.error(f"Error reading {input_file}: {e}")

logger.info(f"Loaded {len(order_fcst_aws_versions)} order forecast versions")
logger.info(f"Loaded {len(shipment_fcst_aws_versions)} shipment forecast versions")


# %%
# =============================================================================
# Calculate accuracy metrics
# =============================================================================

def calculate_accuracy(actual_df, forecast_df, merge_col='product_id'):
    """
    Merge actual and forecast, compute MAPE and accuracy per product.

    Returns DataFrame with columns: [product_id, fcst_qty, actual_qty, mape, accuracy]
    """
    merged = pd.merge(forecast_df, actual_df, on=merge_col, how='inner')

    if merged.empty:
        return merged

    # Compute MAPE per row (clip at 100% to avoid extreme outliers)
    merged['mape'] = merged.apply(
        lambda row: mape([row['monthly_qty']], [row['fcst_qty']]) * 100
        if row['monthly_qty'] > 0 else None,
        axis=1
    )
    merged['mape'] = merged['mape'].clip(lower=0, upper=100)
    merged['accuracy'] = (100 - merged['mape']).round(1)

    merged.rename(columns={'monthly_qty': 'actual_qty'}, inplace=True)

    return merged


# --- AWS Forecast accuracy (forward-looking model) ---
order_aws_results = {}
shipment_aws_results = {}

for i, version in enumerate(month_version_list):
    # Order-based
    if f'aws_fcst_{version}' in order_fcst_aws_versions:
        actual = order_actual_versions[f'actual_{version}']
        forecast = order_fcst_aws_versions[f'aws_fcst_{version}']
        result = calculate_accuracy(actual, forecast)
        if not result.empty:
            order_aws_results[f'result_{version}'] = result

    # Shipment-based
    if f'aws_fcst_{version}' in shipment_fcst_aws_versions:
        actual = shipment_actual_versions[f'actual_{version}']
        forecast = shipment_fcst_aws_versions[f'aws_fcst_{version}']
        result = calculate_accuracy(actual, forecast)
        if not result.empty:
            shipment_aws_results[f'result_{version}'] = result

logger.info(f"Computed accuracy for {len(order_aws_results)} order versions, "
            f"{len(shipment_aws_results)} shipment versions")


# %%
# =============================================================================
# Save accuracy reports
# =============================================================================
accuracy_output_dir = os.path.join(base_directory, config['data_processing']['accuracy']['base_path_template'])
os.makedirs(accuracy_output_dir, exist_ok=True)

for key, result_df in order_aws_results.items():
    version = key.replace('result_', '')

    # Enrich with product categories
    enriched = result_df.merge(
        product_df[['product_id', 'category', 'sub_category', 'product_line', 'abc_class']],
        on='product_id', how='left'
    )

    file_path = os.path.join(accuracy_output_dir, f"order_{version}_accuracy.csv")
    enriched.to_csv(file_path, index=False)
    logger.info(f"Saved: {file_path}")

for key, result_df in shipment_aws_results.items():
    version = key.replace('result_', '')

    enriched = result_df.merge(
        product_df[['product_id', 'category', 'sub_category', 'product_line', 'abc_class']],
        on='product_id', how='left'
    )

    file_path = os.path.join(accuracy_output_dir, f"shipment_{version}_accuracy.csv")
    enriched.to_csv(file_path, index=False)
    logger.info(f"Saved: {file_path}")


# %%
# =============================================================================
# Summary statistics
# =============================================================================
def print_accuracy_summary(results_dict, stream_name):
    """Print mean accuracy across all versions for a stream."""
    if not results_dict:
        logger.info(f"  {stream_name}: No results available")
        return

    for key, df in results_dict.items():
        mean_acc = df['accuracy'].mean()
        median_acc = df['accuracy'].median()
        n_products = len(df)
        logger.info(f"  {key}: Mean={mean_acc:.1f}%, Median={median_acc:.1f}%, N={n_products}")


logger.info("=" * 60)
logger.info("ACCURACY SUMMARY")
logger.info("=" * 60)
logger.info("Order-based stream:")
print_accuracy_summary(order_aws_results, "Order")
logger.info("Shipment-based stream:")
print_accuracy_summary(shipment_aws_results, "Shipment")


# %%
# =============================================================================
# Merge all forecast output CSVs (utility step)
# =============================================================================
def merge_csv_files(input_directory, output_file):
    """Merge all CSV files in a directory into a single file."""
    csv_files = glob.glob(os.path.join(input_directory, "*.csv"))
    if not csv_files:
        return

    dataframes = []
    for f in csv_files:
        try:
            dataframes.append(pd.read_csv(f))
        except Exception as e:
            logger.error(f"Error reading {f}: {e}")

    if dataframes:
        merged = pd.concat(dataframes, ignore_index=True)
        merged.to_csv(output_file, index=False)
        logger.info(f"Merged {len(csv_files)} files -> {output_file}")


# Merge output files if output directory exists
output_root = os.path.join(base_directory, "data/output")
merged_dir = os.path.join(base_directory, "data/merged_output")

if os.path.exists(output_root):
    os.makedirs(merged_dir, exist_ok=True)
    for version_folder in os.listdir(output_root):
        input_dir = os.path.join(output_root, version_folder)
        if os.path.isdir(input_dir):
            output_file = os.path.join(merged_dir, f"{version_folder}_merged.csv")
            merge_csv_files(input_dir, output_file)
