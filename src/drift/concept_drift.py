"""Simulacion de concept drift, curva de F1 por lote y criterio de reentrenamiento."""
import os, json
import numpy as np, pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import mlflow
from sklearn.metrics import f1_score
from src.drift.data_drift import run_drift

MODEL_URI = "models:/telco-churn@production"
N_BATCHES, BATCH_SIZE, DRIFT_AT = 12, 300, 5
DROP, SUSTAIN = 0.10, 3
SEED = 42


def make_batches(X, y, seed=SEED):
    rng = np.random.default_rng(seed)
    out = []
    for i in range(N_BATCHES):
        idx = rng.choice(len(X), BATCH_SIZE, replace=False)   # sin clientes repetidos en un lote
        Xb = X.iloc[idx].reset_index(drop=True)
        yb = y.iloc[idx].reset_index(drop=True).copy()
        severity = 0.0
        if i >= DRIFT_AT:
            severity = min(0.15 * (i - DRIFT_AT + 1), 0.60)
            grupo = (Xb["Contract"] != "Month-to-month").to_numpy()
            cambia = grupo & (rng.random(len(yb)) < severity)
            yb[cambia] = 1          # nueva regla: estos clientes ahora abandonan
        out.append((i, Xb, yb, severity))
    return out


def first_alarm(f1s, threshold, sustain=SUSTAIN):
    run_len = 0
    for i, f in enumerate(f1s):
        run_len = run_len + 1 if f < threshold else 0
        if run_len >= sustain:
            return i
    return None


def main():
    os.makedirs("evidence", exist_ok=True)
    model = mlflow.pyfunc.load_model(MODEL_URI)
    X = pd.read_parquet("data/reference/test.parquet")
    y = pd.read_parquet("data/reference/test_y.parquet")["y"]
    ref = pd.read_parquet("data/reference/baseline.parquet")

    base = float(f1_score(y, model.predict(X)))
    threshold = base * (1 - DROP)

    # Probabilidad de que un lote SANO caiga bajo el umbral solo por ruido
    rng = np.random.default_rng(123)
    clean = []
    for _ in range(200):
        idx = rng.choice(len(X), BATCH_SIZE, replace=False)
        clean.append(f1_score(y.iloc[idx], model.predict(X.iloc[idx])))
    p_false = float(np.mean(np.array(clean) < threshold))

    rows = []
    for i, Xb, yb, sev in make_batches(X, y):
        pred = np.asarray(model.predict(Xb))
        rows.append({"lote": i, "severidad": sev, "f1": float(f1_score(yb, pred)),
                     "tasa_churn_real": float(yb.mean()),
                     "tasa_churn_predicha": float(pred.mean()),
                     "data_drift": run_drift(ref, Xb)["status"]})
    df = pd.DataFrame(rows)
    alarm = first_alarm(df["f1"].tolist(), threshold)

    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(8, 6.5), sharex=True)
    ax1.plot(df["lote"], df["f1"], marker="o", label="F1 por lote")
    ax1.axhline(base, ls="--", color="green", label=f"baseline F1={base:.3f}")
    ax1.axhline(threshold, ls=":", color="red", label="umbral (-10%)")
    ax1.axvspan(DRIFT_AT - 0.5, N_BATCHES - 0.5, color="orange", alpha=0.12, label="cambio de concepto")
    if alarm is not None:
        ax1.axvline(alarm, color="red", lw=2, label=f"ALARMA reentrenar (lote {alarm})")
    ax1.set_ylabel("F1"); ax1.set_title("Concept drift: F1 por lote (etiquetas reales)")
    ax1.legend(fontsize=8, loc="lower left")
    ax2.plot(df["lote"], df["tasa_churn_predicha"], marker="s", label="churn predicho (sin etiquetas)")
    ax2.plot(df["lote"], df["tasa_churn_real"], marker="^", label="churn real (llega con retraso)")
    ax2.set_xlabel("lote (semana)"); ax2.set_ylabel("tasa de churn")
    ax2.set_title("Proxy sin etiquetas vs realidad"); ax2.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig("evidence/concept_drift.png", dpi=120)

    summary = {"baseline_f1": base, "threshold": threshold, "drop": DROP, "sustain": SUSTAIN,
               "drift_at": DRIFT_AT, "alarm_batch": alarm,
               "p_lote_sano_bajo_umbral": p_false,
               "p_falsa_alarma_3_seguidos": p_false ** SUSTAIN,
               "batches": rows}
    json.dump(summary, open("evidence/concept_drift.json", "w"), indent=2)

    # Trazabilidad: el monitoreo tambien queda en MLflow
    mlflow.set_experiment("telco-churn-monitoring")
    with mlflow.start_run(run_name="concept-drift-simulation"):
        mlflow.log_params({"model_uri": MODEL_URI, "drop": DROP, "sustain": SUSTAIN,
                           "batch_size": BATCH_SIZE, "drift_at": DRIFT_AT})
        mlflow.log_metric("baseline_f1", base)
        for r in rows:
            mlflow.log_metric("f1_lote", r["f1"], step=r["lote"])
        mlflow.log_metric("alarm_batch", -1 if alarm is None else alarm)
        mlflow.log_artifact("evidence/concept_drift.png")
        mlflow.log_artifact("evidence/concept_drift.json")

    print(df.to_string(index=False))
    print(f"\nBaseline F1={base:.4f}  umbral={threshold:.4f}")
    print(f"P(lote sano bajo umbral)={p_false:.3f}  ->  P(falsa alarma con 3 seguidos)={p_false**SUSTAIN:.5f}")
    print("ALERTA DE REENTRENAMIENTO en lote", alarm if alarm is not None else "-> no se disparo")


if __name__ == "__main__":
    main()
