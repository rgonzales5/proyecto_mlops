import os, time, threading, logging
from contextlib import asynccontextmanager
import mlflow
import pandas as pd
from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse
from mlflow.tracking import MlflowClient

MODEL_NAME = os.getenv("MODEL_NAME", "telco-churn")
ALIAS = os.getenv("MODEL_ALIAS", "production")
POD = os.getenv("HOSTNAME", "local")
log = logging.getLogger("uvicorn.error")
state = {"model": None, "mv": None, "error": None, "loaded_at": None}


def load_model():
    for attempt in range(1, 121):
        try:
            client = MlflowClient()
            mv = client.get_model_version_by_alias(MODEL_NAME, ALIAS)
            model = mlflow.pyfunc.load_model(f"models:/{MODEL_NAME}/{mv.version}")
            state.update(model=model, mv=mv, error=None, loaded_at=time.time())
            log.info(f"Modelo cargado: {MODEL_NAME}@{ALIAS} -> v{mv.version} run={mv.run_id}")
            return
        except Exception as e:
            state["error"] = repr(e)[:300]
            log.warning(f"Intento {attempt}: no se pudo cargar el modelo: {state['error']}")
            time.sleep(5)


@asynccontextmanager
async def lifespan(app):
    threading.Thread(target=load_model, daemon=True).start()
    yield


app = FastAPI(title="telco-churn inference", lifespan=lifespan)


def info():
    mv = state["mv"]
    return {"pod": POD, "model": MODEL_NAME, "alias": ALIAS,
            "version": mv.version if mv else None, "run_id": mv.run_id if mv else None}


def coerce(df, model):
    schema = model.metadata.get_input_schema()
    if schema is None:
        return df
    missing = [s.name for s in schema.inputs if s.name not in df.columns]
    if missing:
        raise HTTPException(status_code=422, detail=f"Faltan columnas: {missing}")
    for s in schema.inputs:
        t = str(s.type).lower()
        if "double" in t or "float" in t:
            df[s.name] = pd.to_numeric(df[s.name], errors="coerce").astype("float64")
        elif "long" in t or "integer" in t:
            df[s.name] = pd.to_numeric(df[s.name]).astype("int64")
    return df[[s.name for s in schema.inputs]]


@app.get("/health")
def health():
    """Liveness: el proceso esta vivo (aunque el modelo aun cargue)."""
    return {"status": "ok", "model_loaded": state["model"] is not None,
            "error": state["error"], **info()}


@app.get("/ready")
def ready():
    """Readiness: solo 200 cuando el modelo esta cargado."""
    if state["model"] is None:
        return JSONResponse(status_code=503, content={"ready": False, "error": state["error"], **info()})
    return {"ready": True, **info()}


@app.post("/predict")
def predict(rows: list[dict]):
    model = state["model"]
    if model is None:
        raise HTTPException(status_code=503, detail="Modelo aun no cargado")
    if not rows:
        raise HTTPException(status_code=422, detail="Lista de filas vacia")
    df = coerce(pd.DataFrame(rows), model)
    preds = model.predict(df)
    return {"predictions": [int(p) for p in preds], **info()}


@app.get("/")
def root():
    return {"msg": "telco churn inference", **info()}
