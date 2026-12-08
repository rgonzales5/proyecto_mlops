import numpy as np
import pandas as pd
import pytest
from src.drift.data_drift import run_drift

REF = "data/reference/baseline.parquet"


@pytest.fixture(scope="module")
def baseline():
    return pd.read_parquet(REF)


def test_lote_verde_pasa(baseline):
    res = run_drift(baseline, pd.read_parquet("data/batches/green.parquet"))
    assert res["status"] in ("VERDE", "AMARILLO"), res["drifted"]


def test_lote_rojo_falla(baseline):
    res = run_drift(baseline, pd.read_parquet("data/batches/red.parquet"))
    assert res["status"] == "ROJO"
    assert {"tenure", "Contract"} <= set(res["drifted"])


def test_falsas_alarmas_bajas(baseline):
    test = pd.read_parquet("data/reference/test.parquet")
    alarms = sum(run_drift(baseline, test.sample(500, replace=False, random_state=s))["any_drift"]
                 for s in range(50))
    assert alarms / 50 <= 0.10


def test_columnas_faltantes(baseline):
    with pytest.raises(ValueError):
        run_drift(baseline, baseline.drop(columns=["tenure"]))
