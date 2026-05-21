import os
import pandas as pd
import aws_helper
import logging

logger = logging.getLogger()
logger.setLevel(logging.INFO)

def generate_dataset_groups(start_month_year: str, end_month_year: str) -> list:
    '''
    Generate all dataset group names from start to end month.
    
    Parameters:
        start_month_year: Month & Year (e.g., 'January_2024')
        end_month_year: Month & Year (e.g., 'June_2024')
    
    Returns:
        List of dataset group names for each stream (order, order_open, shipment, shipment_open)
    '''
    months = ['January', 'February', 'March', 'April', 'May', 'June',
              'July', 'August', 'September', 'October', 'November', 'December']
    
    start_month, start_year = start_month_year.split('_')
    end_month, end_year = end_month_year.split('_')
    
    start_year = int(start_year)
    end_year = int(end_year)
    
    # Forecast stream types
    streams = ['order', 'order_open', 'shipment', 'shipment_open']
    
    result = []
    
    start_index = months.index(start_month)
    end_index = months.index(end_month)
    
    for year in range(start_year, end_year + 1):
        current_start_index = start_index if year == start_year else 0
        current_end_index = end_index if year == end_year else 11
        
        for month in months[current_start_index:current_end_index + 1]:
            for stream in streams:
                result.append(f'{month}_{year}_{stream}')
    
    return result

def generate_related_schema(file_path: str) -> dict:
    """
    Generate the schema for related time series by reading the columns from a CSV file.
    Maps internal column names to AWS Forecast expected names.
    """
    try:
        df = pd.read_csv(file_path)
        schema = {
            "Attributes": [
                {"AttributeName": "timestamp", "AttributeType": "timestamp"} if col == 'order_date' else
                {"AttributeName": "item_id", "AttributeType": "string"} if col == 'product_id' else
                {"AttributeName": col, "AttributeType": "integer"} for col in df.columns
            ]
        }
        return schema
    except Exception as e:
        logger.error(f"Error generating related schema: {e}")
        raise e
    
def create_target_time_series(dataset_helper, dataset_group: str):
    """
    Create target time series dataset for a given dataset group.
    """
    target_schema = {
        "Attributes": [
            {"AttributeName": "timestamp", "AttributeType": "timestamp"},
            {"AttributeName": "item_id", "AttributeType": "string"},
            {"AttributeName": "demand", "AttributeType": "float"}
        ]
    }

    try:
        target_dataset_arn = dataset_helper.create_dataset(
            dataset_name=f"{dataset_group}_target",  
            domain="INVENTORY_PLANNING", 
            dataset_type="TARGET_TIME_SERIES",
            data_frequency="M",
            schema=target_schema
        )
        logger.info(f"Created target dataset for {dataset_group}: {target_dataset_arn}")
        return target_dataset_arn
    except Exception as e:
        logger.error(f"Error creating target time series dataset for {dataset_group}: {e}")
        raise e
def create_related_time_series(dataset_helper, dataset_group: str, related_schema_file_path: str):
    """
    Create related time series dataset for a given dataset group.
    """
    try:
        related_schema = generate_related_schema(related_schema_file_path)
        related_dataset_arn = dataset_helper.create_dataset(
            dataset_name=f"{dataset_group}_related", 
            domain="INVENTORY_PLANNING", 
            dataset_type="RELATED_TIME_SERIES",
            data_frequency="M",
            schema=related_schema
        )
        logger.info(f"Created related dataset for {dataset_group}: {related_dataset_arn}")
        return related_dataset_arn
    except Exception as e:
        logger.error(f"Error creating related time series dataset for {dataset_group}: {e}")
        raise e

def create_datasets(dataset_group_list: list, dataset_helper, related_schema_file_path: str):
    """
    Create datasets for each dataset group with target and related time series.
    """
    for dataset_group in dataset_group_list:
        try:
            create_target_time_series(dataset_helper, dataset_group)
            create_related_time_series(dataset_helper, dataset_group, related_schema_file_path)
        except Exception as e:
            logger.error(f"Error creating datasets for {dataset_group}: {e}")
