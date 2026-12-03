"""Step 2: build one clean row per review and load it into review_docs."""
from pathlib import Path
import pandas as pd
from sqlalchemy import create_engine, text
from src.config import settings

DATA = Path("data")
read = lambda name: pd.read_csv(DATA / name, encoding="utf-8-sig")

# 1. Reviews: join title + message into one text, clean spaces
reviews = read("olist_order_reviews_dataset.csv")
title = reviews["review_comment_title"].fillna("").str.strip()
message = reviews["review_comment_message"].fillna("").str.strip()
reviews["review_text"] = (
    (title + ". " + message)
    .str.replace(r"\s+", " ", regex=True)
    .str.strip(" .")
)
print("All reviews:", len(reviews))

# 2. Keep only reviews with real text, and each review_id once
reviews = reviews[reviews["review_text"].str.len() >= 3]
reviews = reviews.drop_duplicates(subset="review_id", keep="first")
print("With text, no duplicates:", len(reviews))

# 3. Orders: was the delivery late? (unknown if never delivered)
orders = read("olist_orders_dataset.csv")
delivered = pd.to_datetime(orders["order_delivered_customer_date"])
estimated = pd.to_datetime(orders["order_estimated_delivery_date"])
orders["is_late"] = (delivered > estimated).astype("boolean").mask(delivered.isna())

# 4. Customer state, and the category of each order's FIRST item
customers = read("olist_customers_dataset.csv")
items = read("olist_order_items_dataset.csv")
first_items = items.sort_values(["order_id", "order_item_id"]).drop_duplicates("order_id")
products = read("olist_products_dataset.csv")
translation = read("product_category_name_translation.csv")

# 5. Join everything into one flat table
df = (
    reviews
    .merge(orders[["order_id", "customer_id", "is_late"]], on="order_id", how="left")
    .merge(customers[["customer_id", "customer_state"]], on="customer_id", how="left")
    .merge(first_items[["order_id", "product_id"]], on="order_id", how="left")
    .merge(products[["product_id", "product_category_name"]], on="product_id", how="left")
    .merge(translation, on="product_category_name", how="left")
)
df["product_category"] = df["product_category_name_english"].fillna(df["product_category_name"])
df["review_date"] = pd.to_datetime(df["review_creation_date"]).dt.date

cols = ["review_id", "order_id", "review_score", "review_text",
        "customer_state", "product_category", "is_late", "review_date"]
out = df[cols]

# 6. Empty the table, then load, in ONE transaction (all or nothing)
engine = create_engine(settings.DATABASE_URL)
with engine.begin() as conn:
    conn.execute(text("TRUNCATE review_docs"))
    out.to_sql("review_docs", conn, if_exists="append", index=False,
               chunksize=5000, method="multi")
print("Loaded into review_docs:", len(out))