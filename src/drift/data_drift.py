"""Prueba de data drift: lote nuevo vs baseline de entrenamiento.
Salida: JSON por variable + estado VERDE / AMARILLO / ROJO. Exit code 1 si ROJO."""
import argparse, json, sys
import pandas as pd
from src.drift.stats import ks_test, psi_categorical, psi_numeric
from src.features import NUM_CONT, DRIFT_CAT, FEATURES

ALPHA = 0.05      # nivel de significacion global
PSI_WARN = 0.10   # aviso
PSI_ALERT = 0.20  # drift


def run_drift(ref, cur, alpha=ALPHA, psi_warn=PSI_WARN, psi_alert=PSI_ALERT):
    missing = [c for c in FEATURES if c not in cur.columns]
    if missing:
        raise ValueError(f"Al lote le faltan columnas: {missing}")
    alpha_bonf = alpha / len(NUM_CONT)
    cols = {}
    for c in NUM_CONT:
        r = ks_test(ref[c], cur[c], alpha_bonf)
        cols[c] = {"test": "KS", "stat": r["stat"], "p": r["p"], "threshold_p": alpha_bonf,
                   "psi_info": psi_numeric(ref[c], cur[c]), "drift": r["drift"], "warn": False}
    for c in DRIFT_CAT:
        v = psi_categorical(ref[c], cur[c])
        cols[c] = {"test": "PSI", "value": v, "threshold": psi_alert,
                   "drift": bool(v > psi_alert), "warn": bool(psi_warn < v <= psi_alert)}
    drifted = [c for c, v in cols.items() if v["drift"]]
    warned = [c for c, v in cols.items() if v["warn"]]
    status = "ROJO" if drifted else ("AMARILLO" if warned else "VERDE")
    return {"status": status, "any_drift": bool(drifted), "drifted": drifted,
            "warned": warned, "n_rows": int(len(cur)), "columns": cols}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--batch", required=True)
    ap.add_argument("--ref", default="data/reference/baseline.parquet")
    ap.add_argument("--out", default=None, help="guardar el informe JSON")
    a = ap.parse_args()
    res = run_drift(pd.read_parquet(a.ref), pd.read_parquet(a.batch))
    txt = json.dumps(res, indent=2)
    if a.out:
        open(a.out, "w").write(txt)
    print(txt)
    print(f"\nESTADO: {res['status']}  variables con drift: {res['drifted'] or 'ninguna'}")
    sys.exit(1 if res["any_drift"] else 0)


if __name__ == "__main__":
    main()
