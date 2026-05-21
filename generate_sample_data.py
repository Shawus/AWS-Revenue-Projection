"""
Generate Sample Data for AWS Forecast Pipeline Demo
====================================================
Creates simulated sales order and product category CSV files
for testing the end-to-end forecasting pipeline.

Generates:
- data/raw/sales_orders.csv: Monthly sales order records
- data/raw/product_categories.csv: Product category mapping

Usage:
    python generate_sample_data.py
"""

import os
import numpy as np
import pandas as pd

np.random.seed(42)

# Configuration
NUM_PRODUCTS = 30
DATE_START = "2019-01-01"
DATE_END = "2024-06-01"
OUTPUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "raw")

# Product category definitions
CATEGORIES = {
    "Electronics": {
        "sub_categories": ["Sensors", "Controllers", "Modules"],
        "product_lines": ["Pro", "Standard", "Lite"],
    },
    "Industrial": {
        "sub_categories": ["Motors", "Valves", "Pumps"],
        "product_lines": ["Heavy", "Medium", "Light"],
    },
}

ABC_CLASSES = ["A", "B", "C"]


def generate_product_catalog():
    """Generate product category mapping."""
    products = []
    product_id = 1

    for category, meta in CATEGORIES.items():
        for i in range(NUM_PRODUCTS // 2):
            sub_cat = meta["sub_categories"][i % len(meta["sub_categories"])]
            prod_line = meta["product_lines"][i % len(meta["product_lines"])]
            abc = ABC_CLASSES[i % len(ABC_CLASSES)]

            products.append({
                "product_id": f"PROD-{product_id:04d}",
                "category": category,
                "sub_category": sub_cat,
                "product_line": prod_line,
                "abc_class": abc,
            })
            product_id += 1

    return pd.DataFrame(products)


def generate_sales_orders(product_df):
    """Generate monthly sales order data with realistic demand patterns."""
    date_range = pd.date_range(start=DATE_START, end=DATE_END, freq="MS")
    records = []

    for _, product in product_df.iterrows():
        pid = product["product_id"]
        abc = product["abc_class"]

        # Base demand level varies by ABC class
        if abc == "A":
            base_demand = np.random.randint(80, 200)
        elif abc == "B":
            base_demand = np.random.randint(30, 80)
        else:
            base_demand = np.random.randint(5, 30)

        # Generate demand with trend + seasonality + noise
        trend_slope = np.random.uniform(-0.5, 1.5)
        seasonal_amplitude = base_demand * np.random.uniform(0.1, 0.3)
        seasonal_phase = np.random.uniform(0, 2 * np.pi)

        for t, date in enumerate(date_range):
            # Trend component
            trend = trend_slope * t

            # Seasonal component (12-month cycle)
            seasonal = seasonal_amplitude * np.sin(2 * np.pi * t / 12 + seasonal_phase)

            # Noise component
            noise = np.random.normal(0, base_demand * 0.15)

            # Final quantity (ensure non-negative)
            qty = max(0, int(round(base_demand + trend + seasonal + noise)))

            records.append({
                "product_id": pid,
                "order_date": date.strftime("%Y-%m-%d"),
                "quantity": qty,
            })

    return pd.DataFrame(records)


def main():
    os.makedirs(OUTPUT_DIR, exist_ok=True)

    # Generate product categories
    product_df = generate_product_catalog()
    product_path = os.path.join(OUTPUT_DIR, "product_categories.csv")
    product_df.to_csv(product_path, index=False)
    print(f"Created: {product_path} ({len(product_df)} products)")

    # Generate sales orders
    sales_df = generate_sales_orders(product_df)
    sales_path = os.path.join(OUTPUT_DIR, "sales_orders.csv")
    sales_df.to_csv(sales_path, index=False)
    print(f"Created: {sales_path} ({len(sales_df)} records)")

    # Summary
    print(f"\nData Summary:")
    print(f"  Products: {len(product_df)}")
    print(f"  Categories: {product_df['category'].nunique()}")
    print(f"  Date range: {sales_df['order_date'].min()} to {sales_df['order_date'].max()}")
    print(f"  Total records: {len(sales_df)}")


if __name__ == "__main__":
    main()
