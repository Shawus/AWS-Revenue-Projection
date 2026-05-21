# %%
"""
AWS Data Processing Pipeline
=============================
Step 1 of the AWS Forecast pipeline:
- Loads sales order data and product categories from CSV
- Splits products into two forecast streams (order-based and shipment-based)
- Preprocesses each stream into monthly time series
- Applies feature engineering (lag features, rolling statistics)
- Performs two-stage feature selection (correlation filtering + RFE)
- Outputs target_time_series.csv and related_time_series.csv per version

Usage:
    cd src/data_processing
    python AWS_processing.py
"""

import os
import sys
from datetime import datetime

import numpy as np
import pandas as pd
from sklearn.feature_selection import RFE
from sklearn.ensemble import RandomForestRegressor
from sklearn.preprocessing import StandardScaler
from dotenv import load_dotenv

# Project setup
base_directory = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '../..'))
sys.path.append(base_directory)

dotenv_path = os.path.join(base_directory, 'config', '.env')
load_dotenv(dotenv_path=dotenv_path)

from config import config
from config.logging_config import setup_logger
import data_processing.load_data as load_data
import data_processing.preprocessing_functions as preprocessing_functions

logger = setup_logger(__name__)


# %%
# =============================================================================
# Step 1: Load raw data from CSV
# =============================================================================
sales_df = load_data.load_sales_orders(years_back=5)
product_df = load_data.load_product_categories()

# %%
# =============================================================================
# Step 2: Configure forecast streams and version parameters
# =============================================================================

# Product categories split into two forecast streams
ORDER_BASED_CATEGORIES = config['product_categories']['order_based']
SHIPMENT_BASED_CATEGORIES = config['product_categories']['shipment_based']

# Backtest versions: each represents a monthly snapshot for validation
# Format: 'YY_Mon_version' and corresponding 'YYYY-MM-01' dates
month_version_list = ['24_Jan_version', '24_Feb_version', '24_Mar_version', '24_Apr_version']
version_date_list = ['2024-01-01', '2024-02-01', '2024-03-01', '2024-04-01']


# %%
# =============================================================================
# Step 3: Preprocess each stream for each version
# =============================================================================

# --- Order-based stream (historical + forward-looking) ---
order_historical_versions = {}
order_forward_versions = {}

for i, version_date in enumerate(version_date_list):
    version_key = month_version_list[i]

    # Historical only (for backtesting)
    hist_df = preprocessing_functions.preprocess_stream(
        sales_df, product_df, ORDER_BASED_CATEGORIES,
        version_date, include_forward=False
    )
    order_historical_versions[f'order_{version_key}'] = hist_df

    # Forward-looking (includes pipeline orders N months ahead)
    fwd_df = preprocessing_functions.preprocess_stream(
        sales_df, product_df, ORDER_BASED_CATEGORIES,
        version_date, include_forward=True, forward_months=3
    )
    order_forward_versions[f'order_{version_key}'] = fwd_df

logger.info(f"Preprocessed {len(order_historical_versions)} order-based versions")

# --- Shipment-based stream (historical + forward-looking) ---
shipment_historical_versions = {}
shipment_forward_versions = {}

for i, version_date in enumerate(version_date_list):
    version_key = month_version_list[i]

    # Historical only
    hist_df = preprocessing_functions.preprocess_stream(
        sales_df, product_df, SHIPMENT_BASED_CATEGORIES,
        version_date, include_forward=False
    )
    shipment_historical_versions[f'shipment_{version_key}'] = hist_df

    # Forward-looking
    fwd_df = preprocessing_functions.preprocess_stream(
        sales_df, product_df, SHIPMENT_BASED_CATEGORIES,
        version_date, include_forward=True, forward_months=4
    )
    shipment_forward_versions[f'shipment_{version_key}'] = fwd_df

logger.info(f"Preprocessed {len(shipment_historical_versions)} shipment-based versions")


# %%
# =============================================================================
# Step 4: Feature Engineering
# =============================================================================

def apply_feature_engineering(versions_dict, product_df):
    """Apply feature engineering to all versions in a dictionary."""
    result = {}
    for key, df in versions_dict.items():
        data = preprocessing_functions.feature_engineering(df, product_df)
        result[key] = data
    return result


order_hist_features = apply_feature_engineering(order_historical_versions, product_df)
order_fwd_features = apply_feature_engineering(order_forward_versions, product_df)
shipment_hist_features = apply_feature_engineering(shipment_historical_versions, product_df)
shipment_fwd_features = apply_feature_engineering(shipment_forward_versions, product_df)

logger.info("Feature engineering complete for all versions")


# %%
# =============================================================================
# Step 5: Convert numeric features to integers (AWS Forecast requirement)
# =============================================================================

def numeric_col_to_int(df):
    """Round numeric columns to integers for AWS Forecast compatibility."""
    non_datetime_cols = df.select_dtypes(exclude=[np.datetime64])
    numeric_cols = non_datetime_cols.select_dtypes(exclude=['object']).columns.tolist()
    for col in numeric_cols:
        df[col] = df[col].round().astype('Int64')
    return df


for key in order_hist_features:
    order_hist_features[key] = numeric_col_to_int(order_hist_features[key])
for key in order_fwd_features:
    order_fwd_features[key] = numeric_col_to_int(order_fwd_features[key])
for key in shipment_hist_features:
    shipment_hist_features[key] = numeric_col_to_int(shipment_hist_features[key])
for key in shipment_fwd_features:
    shipment_fwd_features[key] = numeric_col_to_int(shipment_fwd_features[key])


# %%
# =============================================================================
# Step 6: Feature Selection - Round 1: Correlation Filtering
# =============================================================================

def corr_feature_selection(data, exclude_col_list, occur_rate=0.8):
    """
    Remove features that are highly correlated (>0.8) across most products.

    For each product, identify pairs with correlation > 0.8.
    If a feature appears in high-correlation pairs for > occur_rate of products, drop it.
    """
    df = data.copy()
    part_groups = df.groupby('product_id')
    all_features = set()
    part_high_corr_features = {name: set() for name in part_groups.groups.keys()}

    for part_name, part_df in part_groups:
        numeric_features = [
            col for col in part_df.select_dtypes(['number']).columns
            if col not in exclude_col_list
        ]
        numeric_corrmat = part_df[numeric_features].corr().abs()

        for col in numeric_corrmat.columns:
            high_corr = numeric_corrmat.index[numeric_corrmat[col] >= 0.8].tolist()
            high_corr = [f for f in high_corr if f != col]
            part_high_corr_features[part_name].update(high_corr)
            all_features.update(high_corr)

    feature_counts = {
        feature: sum(1 for features in part_high_corr_features.values() if feature in features)
        for feature in all_features
    }
    total_parts = len(part_groups)
    features_to_drop = {f for f, count in feature_counts.items() if count / total_parts > occur_rate}

    df_cleaned = df.drop(columns=features_to_drop)
    return df_cleaned, len(features_to_drop)


# Columns to exclude from correlation analysis
exclude_cols = ['order_date', 'product_id', 'monthly_qty', 'category', 'sub_category', 'product_line', 'abc_class']

order_hist_corr = {}
for key, data in order_hist_features.items():
    cleaned, n_dropped = corr_feature_selection(data, exclude_cols)
    order_hist_corr[key] = cleaned
    logger.info(f"[{key}] Dropped {n_dropped} correlated features")

order_fwd_corr = {}
for key, data in order_fwd_features.items():
    cleaned, n_dropped = corr_feature_selection(data, exclude_cols)
    order_fwd_corr[key] = cleaned

shipment_hist_corr = {}
for key, data in shipment_hist_features.items():
    cleaned, n_dropped = corr_feature_selection(data, exclude_cols)
    shipment_hist_corr[key] = cleaned

shipment_fwd_corr = {}
for key, data in shipment_fwd_features.items():
    cleaned, n_dropped = corr_feature_selection(data, exclude_cols)
    shipment_fwd_corr[key] = cleaned


# %%
# =============================================================================
# Step 7: Feature Selection - Round 2: Recursive Feature Elimination (RFE)
# =============================================================================

def rfe_feature_selection(data, n_features=22):
    """
    Apply RFE with RandomForest to select top N features.
    Uses all numeric features except the target variable.
    """
    df = data.copy()
    df_x = df.select_dtypes(include=['int', 'float', 'Int64']).drop('monthly_qty', axis=1, errors='ignore')
    df_y = df['monthly_qty']

    # Skip if not enough features
    if df_x.shape[1] <= n_features:
        return df_x.columns.tolist()

    scaler = StandardScaler()
    df_x_scaled = pd.DataFrame(scaler.fit_transform(df_x), columns=df_x.columns)

    estimator = RandomForestRegressor(n_estimators=100, random_state=0)
    selector = RFE(estimator, n_features_to_select=n_features, step=0.3)
    selector.fit(df_x_scaled, df_y)

    return selector.get_feature_names_out().tolist()


def apply_rfe(versions_dict):
    """Apply RFE feature selection to all versions."""
    result = {}
    for key, data in versions_dict.items():
        selected_features = rfe_feature_selection(data)
        final_cols = ['order_date', 'product_id', 'monthly_qty'] + selected_features
        # Keep only columns that exist in the data
        final_cols = [c for c in final_cols if c in data.columns]
        result[key] = data[final_cols]
    return result


order_hist_result = apply_rfe(order_hist_corr)
order_fwd_result = apply_rfe(order_fwd_corr)
shipment_hist_result = apply_rfe(shipment_hist_corr)
shipment_fwd_result = apply_rfe(shipment_fwd_corr)

logger.info("Feature selection (correlation + RFE) complete")


# %%
# =============================================================================
# Step 8: Save training data as CSVs for AWS Forecast
# =============================================================================

training_base_path = config['data_processing']['training_data']['base_path']


def save_time_series(data_frame, target_folder, version_date_str):
    """
    Split data into target and related time series, save to CSV.

    target_time_series.csv: [order_date, product_id, monthly_qty] (history only)
    related_time_series.csv: [order_date, product_id, features...] (full range)
    """
    df = data_frame.copy()
    df['order_date'] = pd.to_datetime(df['order_date'])

    # Target time series: only historical data (before version date)
    cutoff = pd.to_datetime(version_date_str)
    target_df = df[df['order_date'] < cutoff][['order_date', 'product_id', 'monthly_qty']]

    # Related time series: all features (full date range)
    related_df = df.drop('monthly_qty', axis=1)

    os.makedirs(target_folder, exist_ok=True)
    target_df.to_csv(os.path.join(target_folder, "target_time_series.csv"), index=False)
    related_df.to_csv(os.path.join(target_folder, "related_time_series.csv"), index=False)

    logger.info(f"Saved time series to: {target_folder}")


# Save all versions
for i, version_date in enumerate(version_date_list):
    version_key = month_version_list[i]
    folder_base = os.path.join(base_directory, training_base_path.format(month_year=version_key))

    # Order-based: historical
    if version_key in [k.replace('order_', '') for k in order_hist_result]:
        order_hist_folder = os.path.join(folder_base, "order")
        os.makedirs(order_hist_folder, exist_ok=True)
        data = order_hist_result.get(f'order_{version_key}')
        if data is not None:
            save_time_series(data, order_hist_folder, version_date)

    # Order-based: forward-looking
    if version_key in [k.replace('order_', '') for k in order_fwd_result]:
        order_fwd_folder = os.path.join(folder_base, "order_open")
        os.makedirs(order_fwd_folder, exist_ok=True)
        data = order_fwd_result.get(f'order_{version_key}')
        if data is not None:
            save_time_series(data, order_fwd_folder, version_date)

    # Shipment-based: historical
    if version_key in [k.replace('shipment_', '') for k in shipment_hist_result]:
        ship_hist_folder = os.path.join(folder_base, "shipment")
        os.makedirs(ship_hist_folder, exist_ok=True)
        data = shipment_hist_result.get(f'shipment_{version_key}')
        if data is not None:
            save_time_series(data, ship_hist_folder, version_date)

    # Shipment-based: forward-looking
    if version_key in [k.replace('shipment_', '') for k in shipment_fwd_result]:
        ship_fwd_folder = os.path.join(folder_base, "shipment_open")
        os.makedirs(ship_fwd_folder, exist_ok=True)
        data = shipment_fwd_result.get(f'shipment_{version_key}')
        if data is not None:
            save_time_series(data, ship_fwd_folder, version_date)

logger.info("All training data saved successfully")
