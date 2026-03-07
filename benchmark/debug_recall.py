#!/usr/bin/env python3
"""Debug recall: compare GT neighbor IDs with train data IDs."""
import pandas as pd
import numpy as np

# Check GT neighbor IDs
gt = pd.read_parquet("data/cohere_large_10m/neighbors.parquet")
print("GT columns:", gt.columns.tolist())
print("GT shape:", gt.shape)
neighbors = gt.iloc[0]["neighbors_id"]
print("First query, first 10 neighbor IDs:", neighbors[:10])
print("Min neighbor ID:", min(neighbors), "Max:", max(neighbors))

# Check train IDs  
train = pd.read_parquet("data/cohere_large_10m/shuffle_train-00-of-10.parquet", columns=["id"])
print()
print("Train ID range: min=", train["id"].min(), "max=", train["id"].max())
print("Train first 5 IDs:", train["id"].values[:5])

# Check if GT IDs are in train ID set
train_ids = set(train["id"].values)
overlap = sum(1 for n in neighbors[:100] if n in train_ids)
print(f"\nGT overlap with shard0 IDs: {overlap}/100")

# Check if GT IDs look like 0-based indices
print(f"\nAre GT IDs 0-based indices? first 10:", neighbors[:10])
print(f"Are they in range [0, 10M)?", all(0 <= n < 10_000_000 for n in neighbors[:100]))
