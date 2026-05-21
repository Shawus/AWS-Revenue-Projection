"""
Data Loading Module
===================
Loads sales order and product category data from CSV files.
Provides date-range filtering based on pipeline configuration.
"""

import os
import sys

import pandas as pd
from dateutil.relativedelta import relativedelta
from datetime import datetime
from dotenv import load_dotenv

# Set up project root and load environment
current_directory = os.path.dirname(os.path.abspath(__file__))
base_directory = os.path.abspath(os.path.join(current_directory, '../..'))
sys.path.append(base_directory)

load_dotenv(dotenv_path=os.path.join(base_directory, 'config', '.env'))

from config import config
from config.logging_config import setup_logger

logger = setup_logger(__name__)

# Data file paths
RAW_DATA_DIR = os.path.join(base_directory, config.get('data_processing', {}).get('raw_data_dir', 'data/raw'))
SALES_ORDERS_FILE = os.path.join(RAW_DATA_DIR, 'sales_orders.csv')
PRODUCT_CATEGORIES_FILE = os.path.join(RAW_DATA_DIR, 'product_categories.csv')


def load_sales_orders(years_back=5):
    """
    Load sales order data from CSV and filter to the specified time range.

    Parameters:
        years_back (int): Number of years of historical data to load.

    Returns:
        pd.DataFrame: Sales orders with columns [product_id, order_date, quantity]
    """
    logger.info(f"Loading sales orders from: {SALES_ORDERS_FILE}")

    df = pd.read_csv(SALES_ORDERS_FILE)
    df['order_date'] = pd.to_datetime(df['order_date'])

    # Filter to last N years
    cutoff_date = datetime.today() - relativedelta(years=years_back)
    df = df[df['order_date'] >= cutoff_date]

    logger.info(f"Loaded {len(df)} sales order records "
                f"({df['order_date'].min().strftime('%Y-%m')} to {df['order_date'].max().strftime('%Y-%m')})")
    return df


def load_product_categories():
    """
    Load product category mapping from CSV.

    Returns:
        pd.DataFrame: Product categories with columns
                      [product_id, category, sub_category, product_line, abc_class]
    """
    logger.info(f"Loading product categories from: {PRODUCT_CATEGORIES_FILE}")

    df = pd.read_csv(PRODUCT_CATEGORIES_FILE)
    logger.info(f"Loaded {len(df)} products across {df['category'].nunique()} categories")
    return df
