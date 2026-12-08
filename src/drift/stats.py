import numpy as np
import pandas as pd
from scipy.stats import ks_2samp

EPS = 1e-4   # evita log(0) cuando una categoria no aparece en uno de los lotes


def ks_test(ref, cur, alpha=0.05):
    stat, p = ks_2samp(ref.dropna(), cur.dropna())
    return {"stat": float(stat), "p": float(p), "drift": bool(p < alpha)}


def psi_categorical(ref, cur):
    ref = ref.dropna().astype(str)
    cur = cur.dropna().astype(str)
    cats = sorted(set(ref.unique()) | set(cur.unique()))
    r = ref.value_counts(normalize=True).reindex(cats, fill_value=0).clip(lower=EPS)
    c = cur.value_counts(normalize=True).reindex(cats, fill_value=0).clip(lower=EPS)
    return float(((c - r) * np.log(c / r)).sum())


def psi_numeric(ref, cur, bins=10):
    """PSI con cortes por cuantiles del baseline (informativo para numericas)."""
    ref, cur = ref.dropna(), cur.dropna()
    edges = np.unique(np.quantile(ref, np.linspace(0, 1, bins + 1)))
    edges[0], edges[-1] = -np.inf, np.inf
    r, _ = np.histogram(ref, bins=edges)
    c, _ = np.histogram(cur, bins=edges)
    r = np.clip(r / max(r.sum(), 1), EPS, None)
    c = np.clip(c / max(c.sum(), 1), EPS, None)
    return float(((c - r) * np.log(c / r)).sum())
