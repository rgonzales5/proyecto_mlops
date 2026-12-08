"""Entrena 5 runs en MLflow, registra 5 versiones y asigna alias production/challenger."""
import os, json
import mlflow, mlflow.sklearn
from mlflow.tracking import MlflowClient
from mlflow.models import infer_signature
from mlflow.exceptions import MlflowException
import pandas as pd
from sklearn.base import clone
from sklearn.model_selection import train_test_split, cross_val_score, StratifiedKFold
from sklearn.compose import ColumnTransformer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.impute import SimpleImputer
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import f1_score, accuracy_score, roc_auc_score, precision_score, recall_score

from src.features import load_raw, MODEL_NUM, CAT

SEED = 42
TEST_SIZE = 0.2
EXPERIMENT = "telco-churn"
MODEL_NAME = "telco-churn"
REF = "data/reference"

GRID = [
    {"n_estimators": 100, "max_depth": None, "min_samples_leaf": 1, "class_weight": None},
    {"n_estimators": 200, "max_depth": 10,   "min_samples_leaf": 2, "class_weight": None},
    {"n_estimators": 300, "max_depth": 5,    "min_samples_leaf": 1, "class_weight": "balanced"},
    {"n_estimators": 150, "max_depth": 20,   "min_samples_leaf": 5, "class_weight": None},
    {"n_estimators": 250, "max_depth": 8,    "min_samples_leaf": 3, "class_weight": "balanced"},
]


def make_preprocessor():
    return ColumnTransformer([
        ("num", Pipeline([("imp", SimpleImputer(strategy="median")),
                          ("sc", StandardScaler())]), MODEL_NUM),
        ("cat", Pipeline([("imp", SimpleImputer(strategy="most_frequent")),
                          ("oh", OneHotEncoder(handle_unknown="ignore"))]), CAT),
    ])


def split_and_save():
    X, y = load_raw()
    X_tr, X_te, y_tr, y_te = train_test_split(
        X, y, test_size=TEST_SIZE, random_state=SEED, stratify=y)
    os.makedirs(REF, exist_ok=True)
    X_tr.to_parquet(f"{REF}/baseline.parquet")
    X_te.to_parquet(f"{REF}/test.parquet")
    y_tr.to_frame("y").to_parquet(f"{REF}/train_y.parquet")
    y_te.to_frame("y").to_parquet(f"{REF}/test_y.parquet")
    return X_tr, X_te, y_tr, y_te


def already_trained(client):
    try:
        versions = client.search_model_versions(f"name='{MODEL_NAME}'")
        mv = client.get_model_version_by_alias(MODEL_NAME, "production")
        return len(versions) >= 2, mv
    except MlflowException:
        return False, None


def main():
    client = MlflowClient()
    force = os.getenv("MLOPS_FORCE_RETRAIN", "0") == "1"
    X_tr, X_te, y_tr, y_te = split_and_save()   # determinista: siempre el mismo split

    ok, mv = already_trained(client)
    if ok and not force:
        print(f"Registro ya poblado (alias production -> v{mv.version}). "
              "No se reentrena. Usa MLOPS_FORCE_RETRAIN=1 para forzarlo.")
        return

    mlflow.set_experiment(EXPERIMENT)
    cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=SEED)
    runs = []
    for i, params in enumerate(GRID, 1):
        name = f"rf{i}_n{params['n_estimators']}_d{params['max_depth']}_cw{params['class_weight']}"
        with mlflow.start_run(run_name=name) as run:
            mlflow.log_params({**params, "seed": SEED, "test_size": TEST_SIZE,
                               "n_train": len(X_tr), "n_test": len(X_te),
                               "selection_metric": "cv_f1"})
            mlflow.set_tags({"dataset": "telco-customer-churn (IBM)",
                             "model_family": "RandomForest"})
            pipe = Pipeline([("prep", make_preprocessor()),
                             ("clf", RandomForestClassifier(random_state=SEED, n_jobs=-1, **params))])
            cv_scores = cross_val_score(clone(pipe), X_tr, y_tr, cv=cv, scoring="f1", n_jobs=1)
            pipe.fit(X_tr, y_tr)
            pred = pipe.predict(X_te)
            proba = pipe.predict_proba(X_te)[:, 1]
            m = {"cv_f1": float(cv_scores.mean()), "cv_f1_std": float(cv_scores.std()),
                 "f1": float(f1_score(y_te, pred)),
                 "precision": float(precision_score(y_te, pred)),
                 "recall": float(recall_score(y_te, pred)),
                 "accuracy": float(accuracy_score(y_te, pred)),
                 "roc_auc": float(roc_auc_score(y_te, proba))}
            mlflow.log_metrics(m)
            signature = infer_signature(X_tr, pipe.predict(X_tr))
            mlflow.sklearn.log_model(pipe, "model", signature=signature,
                                     input_example=X_tr.head(3))
            mv = mlflow.register_model(f"runs:/{run.info.run_id}/model", MODEL_NAME)
            client.set_model_version_tag(MODEL_NAME, mv.version, "cv_f1", f"{m['cv_f1']:.4f}")
            runs.append({"run_id": run.info.run_id, "run_name": name, "version": mv.version, **m})
            print(f"{name}: cv_f1={m['cv_f1']:.4f} test_f1={m['f1']:.4f} -> version {mv.version}")

    ranked = sorted(runs, key=lambda r: r["cv_f1"], reverse=True)
    best, second = ranked[0], ranked[1]
    client.set_registered_model_alias(MODEL_NAME, "production", best["version"])
    client.set_registered_model_alias(MODEL_NAME, "challenger", second["version"])
    client.update_model_version(MODEL_NAME, best["version"],
        description=f"Elegida por mayor F1 en CV 5-fold ({best['cv_f1']:.4f}). Run {best['run_id']}.")
    print(f"\nAlias production -> v{best['version']} (run {best['run_id']})")
    print(f"Alias challenger -> v{second['version']} (run {second['run_id']})")
    with open(f"{REF}/best_run.json", "w") as f:
        json.dump(best, f, indent=2)


if __name__ == "__main__":
    main()
