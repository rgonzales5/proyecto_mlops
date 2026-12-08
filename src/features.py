"""Definicion unica de columnas, compartida por entrenamiento, drift y servicio."""
import pandas as pd

TARGET = "Churn"
ID_COL = "customerID"

# Numericas continuas -> prueba KS en drift
NUM_CONT = ["tenure", "MonthlyCharges", "TotalCharges"]
# Binaria codificada 0/1: numerica para el modelo, categorica para el drift (PSI)
BINARY_NUM = ["SeniorCitizen"]
CAT = ["gender", "Partner", "Dependents", "PhoneService", "MultipleLines",
       "InternetService", "OnlineSecurity", "OnlineBackup", "DeviceProtection",
       "TechSupport", "StreamingTV", "StreamingMovies", "Contract",
       "PaperlessBilling", "PaymentMethod"]

MODEL_NUM = BINARY_NUM + NUM_CONT
FEATURES = MODEL_NUM + CAT
DRIFT_CAT = BINARY_NUM + CAT


def load_raw(path="data/raw/telco.csv"):
    df = pd.read_csv(path)
    df["TotalCharges"] = pd.to_numeric(df["TotalCharges"], errors="coerce")
    y = (df[TARGET] == "Yes").astype(int)
    X = df[FEATURES].copy()
    return X, y
