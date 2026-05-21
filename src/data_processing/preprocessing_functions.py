"""
Preprocessing Functions
=======================
Core preprocessing, feature engineering, and utility functions for the
AWS Forecast demand pipeline.

Key functions:
- aggregate_monthly(): Aggregate orders to monthly time series
- preprocess_stream(): Full preprocessing for a forecast stream
- feature_engineering(): Generate lag/rolling statistical features
- extract_actual(): Extract actual values for accuracy evaluation
"""

import os
import sys
from datetime import datetime

import numpy as np
import pandas as pd
from dateutil.relativedelta import relativedelta

# Set up project root
current_directory = os.path.dirname(os.path.abspath(__file__))
base_directory = os.path.abspath(os.path.join(current_directory, '../..'))
sys.path.append(base_directory)

from config.logging_config import setup_logger

logger = setup_logger(__name__)


# =============================================================================
# Utility Functions
# =============================================================================

def fill_missing_dates(df, start_date, end_date):
    """
    Ensure continuous monthly time series for each product by filling missing months with 0.

    Parameters:
        df: DataFrame grouped by product (must have 'product_id' column or group name)
        start_date: Start of date range
        end_date: End of date range

    Returns:
        DataFrame with all months filled
    """
    date_range = pd.date_range(start=start_date, end=end_date, freq='MS')

    # Get product_id from column or from groupby name attribute
    if 'product_id' in df.columns:
        product_id = df['product_id'].iloc[0]
    else:
        product_id = df.name  # set by groupby().apply()

    df = df.copy()
    df['order_date'] = pd.to_datetime(df['order_date'])
    df = df.set_index('order_date')

    # Keep only numeric columns for reindex fill
    numeric_cols = df.select_dtypes(include=['number']).columns.tolist()
    df = df[numeric_cols]

    df = df.reindex(date_range, fill_value=0)
    df['product_id'] = product_id

    df = df.reset_index().rename(columns={'index': 'order_date'})
    return df


# =============================================================================
# Preprocessing Functions
# =============================================================================

def aggregate_monthly(sales_df, product_df, category_list):
    """
    Filter sales by product category and aggregate to monthly totals per product.

    Parameters:
        sales_df: Raw sales orders [product_id, order_date, quantity]
        product_df: Product categories [product_id, category, ...]
        category_list: List of category values to include in this stream

    Returns:
        DataFrame with columns [product_id, order_date, monthly_qty]
    """
    # Join with product categories and filter
    df = sales_df.merge(product_df[['product_id', 'category']], on='product_id', how='inner')
    df = df[df['category'].isin(category_list)]

    df['order_date'] = pd.to_datetime(df['order_date'])

    # Aggregate to monthly per product
    monthly = df.groupby([
        'product_id',
        pd.Grouper(key='order_date', freq='MS')
    ])['quantity'].sum().reset_index()

    monthly.rename(columns={'quantity': 'monthly_qty'}, inplace=True)

    return monthly


def preprocess_stream(sales_df, product_df, category_list, version_date, include_forward=False, forward_months=3):
    """
    Full preprocessing for one forecast stream (historical or forward-looking).

    Steps:
    1. Filter by category and aggregate monthly
    2. Define training date range based on version_date
    3. Fill missing months with zeros
    4. Optionally extend forward for pipeline/forward-looking data

    Parameters:
        sales_df: Raw sales orders DataFrame
        product_df: Product category DataFrame
        category_list: Categories for this stream
        version_date: str 'YYYY-MM-DD', the version snapshot date
        include_forward: If True, include forward months (for open/pipeline data)
        forward_months: Number of months to include beyond version_date

    Returns:
        DataFrame [product_id, order_date, monthly_qty] with continuous monthly dates
    """
    version_dt = pd.to_datetime(version_date)

    # Define date range
    train_start = version_dt - relativedelta(years=5)
    train_end = version_dt - relativedelta(months=1)

    if include_forward:
        data_end = version_dt + relativedelta(months=forward_months)
    else:
        data_end = train_end

    # Aggregate monthly
    monthly = aggregate_monthly(sales_df, product_df, category_list)

    # Fill missing dates for each product
    result = monthly.groupby('product_id').apply(
        lambda x: fill_missing_dates(x, train_start, data_end)
    ).reset_index(drop=True)

    return result


def flatten_anomalies(df, anomaly_file=None):
    """
    Smooth demand spikes by spreading anomalous values across neighboring months.

    If an anomaly CSV is provided, identified spikes are averaged over a 5-month window
    centered on the anomaly date.

    Parameters:
        df: Monthly time series DataFrame [product_id, order_date, monthly_qty]
        anomaly_file: Path to CSV with columns [product_id, order_date] identifying anomalies

    Returns:
        DataFrame with smoothed anomalies
    """
    if anomaly_file is None or not os.path.exists(anomaly_file):
        logger.info("No anomaly file provided, skipping flatten adjustment.")
        return df

    anomalies = pd.read_csv(anomaly_file)
    anomalies['order_date'] = pd.to_datetime(anomalies['order_date'])

    adjusted_df = df.copy()

    for _, row in anomalies.iterrows():
        pid = row['product_id']
        anomaly_date = row['order_date']

        mask = (adjusted_df['product_id'] == pid) & (adjusted_df['order_date'] == anomaly_date)
        if not mask.any():
            continue

        qty = adjusted_df.loc[mask, 'monthly_qty'].iloc[0]
        avg_value = int(round(qty / 5, 0))

        # Spread across 5-month window centered on anomaly
        date_range = [anomaly_date + relativedelta(months=i) for i in range(-2, 3)]

        for d in date_range:
            neighbor_mask = (adjusted_df['product_id'] == pid) & (adjusted_df['order_date'] == d)
            if neighbor_mask.any():
                adjusted_df.loc[neighbor_mask, 'monthly_qty'] += avg_value

        # Set the anomaly month to the averaged value
        adjusted_df.loc[mask, 'monthly_qty'] = avg_value

    logger.info(f"Applied flatten adjustment for {len(anomalies)} anomaly records.")
    return adjusted_df


# =============================================================================
# Feature Engineering
# =============================================================================

def lag_feature(df, lags, col, group_col='product_id'):
    """Create lagged features for the specified column."""
    for i in lags:
        df[f'{col}_lag_{i}'] = df.groupby(group_col)[col].transform(lambda x: x.shift(i))
    return df


def feature_engineering(data, product_df, fix_col=None):
    """
    Generate time-series features: lags, rolling statistics, and grouped aggregations.

    Features created:
    - Lag features: 1, 3, 6, 12 month lags of monthly_qty
    - Grouped mean features: by date, product, product_line, category, sub_category
    - Rolling window statistics: mean, median, Q75, Q25, std over windows [2, 3, 6, 12]

    Parameters:
        data: DataFrame with [product_id, order_date, monthly_qty] + category columns
        product_df: Product category DataFrame (joined if category cols not present)
        fix_col: List of fixed columns to keep (default: ['order_date', 'product_id'])

    Returns:
        DataFrame with engineered features
    """
    if fix_col is None:
        fix_col = ['order_date', 'product_id']

    df = data.copy()

    # Ensure category columns are present
    if product_df is not None and 'category' not in df.columns:
        df = df.merge(
            product_df[['product_id', 'category', 'sub_category', 'product_line', 'abc_class']],
            on='product_id', how='left'
        )

    # --- Lag features ---
    df = lag_feature(df, [1, 3, 6, 12], 'monthly_qty')
    df = df.fillna(0)

    # --- Grouped mean features ---

    # Overall monthly average
    group = df.groupby('order_date').agg({'monthly_qty': 'mean'}).rename(
        columns={'monthly_qty': 'month_avg_qty'}).reset_index()
    df = df.merge(group, on='order_date', how='left')
    df['month_avg_qty'] = df['month_avg_qty'].astype(np.float32)
    df = lag_feature(df, [1], 'month_avg_qty')

    # Monthly average per product
    group = df.groupby(['order_date', 'product_id']).agg({'monthly_qty': 'mean'}).rename(
        columns={'monthly_qty': 'month_product_avg_qty'}).reset_index()
    df = df.merge(group, on=['order_date', 'product_id'], how='left')
    df['month_product_avg_qty'] = df['month_product_avg_qty'].astype(np.float32)
    df = lag_feature(df, [1, 3, 6, 12], 'month_product_avg_qty')

    # Monthly average per product_line
    if 'product_line' in df.columns:
        group = df.groupby(['order_date', 'product_line']).agg({'monthly_qty': 'mean'}).rename(
            columns={'monthly_qty': 'month_line_avg_qty'}).reset_index()
        df = df.merge(group, on=['order_date', 'product_line'], how='left')
        df['month_line_avg_qty'] = df['month_line_avg_qty'].astype(np.float32)
        df = lag_feature(df, [1, 3], 'month_line_avg_qty')

    # Monthly average per category
    if 'category' in df.columns:
        group = df.groupby(['order_date', 'category']).agg({'monthly_qty': 'mean'}).rename(
            columns={'monthly_qty': 'month_category_avg_qty'}).reset_index()
        df = df.merge(group, on=['order_date', 'category'], how='left')
        df['month_category_avg_qty'] = df['month_category_avg_qty'].astype(np.float32)
        df = lag_feature(df, [1, 3], 'month_category_avg_qty')

    # Monthly average per sub_category
    if 'sub_category' in df.columns:
        group = df.groupby(['order_date', 'sub_category']).agg({'monthly_qty': 'mean'}).rename(
            columns={'monthly_qty': 'month_subcat_avg_qty'}).reset_index()
        df = df.merge(group, on=['order_date', 'sub_category'], how='left')
        df['month_subcat_avg_qty'] = df['month_subcat_avg_qty'].astype(np.float32)
        df = lag_feature(df, [1, 3], 'month_subcat_avg_qty')

    # --- Rolling window statistics ---
    feature_to_roll = [f'monthly_qty_lag_{j}' for j in [1, 3, 6, 12]]
    windows = [2, 3, 6, 12]

    for feature in feature_to_roll:
        for w in windows:
            # Mean
            col_name = f"{feature}_mean_W{w}"
            df[col_name] = df[feature].rolling(window=w).mean()
            df = lag_feature(df, [1, 3, 6], col_name)

            # Median
            col_name = f"{feature}_median_W{w}"
            df[col_name] = df[feature].rolling(window=w).median()
            df = lag_feature(df, [1, 3, 6], col_name)

            # Quantile 75
            col_name = f"{feature}_q75_W{w}"
            df[col_name] = df[feature].rolling(window=w).quantile(0.75)
            df = lag_feature(df, [1, 3, 6], col_name)

            # Quantile 25
            col_name = f"{feature}_q25_W{w}"
            df[col_name] = df[feature].rolling(window=w).quantile(0.25)
            df = lag_feature(df, [1, 3, 6], col_name)

            # Standard deviation
            col_name = f"{feature}_std_W{w}"
            df[col_name] = df[feature].rolling(window=w).std()
            df = lag_feature(df, [1, 3, 6], col_name)

    df = df.fillna(0)
    return df


# =============================================================================
# Accuracy Evaluation Helpers
# =============================================================================

def extract_actual(sales_df, product_df, category_list, actual_date):
    """
    Extract actual demand for a specific month, filtered by product categories.
    Used for accuracy evaluation (comparing forecast vs. actual).

    Parameters:
        sales_df: Raw sales orders DataFrame
        product_df: Product category DataFrame
        category_list: Categories to filter
        actual_date: str 'YYYY-MM-DD' - the month to extract actuals for

    Returns:
        DataFrame [product_id, order_date, monthly_qty] for the target month
    """
    actual_dt = pd.to_datetime(actual_date)

    # Aggregate monthly by category
    monthly = aggregate_monthly(sales_df, product_df, category_list)

    # Filter to target month
    monthly['order_date'] = pd.to_datetime(monthly['order_date'])
    result = monthly[monthly['order_date'] == actual_dt].copy()

    result = result[['product_id', 'order_date', 'monthly_qty']]
    return result
