import os
import numpy as np
import pandas as pd

os.makedirs("data/batches", exist_ok=True)
test = pd.read_parquet("data/reference/test.parquet")

# Lote verde: mismo origen que el baseline
test.sample(500, random_state=1).to_parquet("data/batches/green.parquet")

# Lote rojo: data drift deliberado
rng = np.random.default_rng(2)
red = test.sample(500, random_state=2).copy()
red["tenure"] = (red["tenure"] + 24).clip(upper=72)
red["MonthlyCharges"] = (red["MonthlyCharges"] * 1.30).round(2)
red["TotalCharges"] = (red["MonthlyCharges"] * red["tenure"].clip(lower=1)).round(2)
mask = rng.random(len(red)) < 0.80
red.loc[mask, "Contract"] = "Month-to-month"
red.to_parquet("data/batches/red.parquet")
print("Lotes verde y rojo generados en data/batches/")
