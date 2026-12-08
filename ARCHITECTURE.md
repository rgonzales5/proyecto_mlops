# Arquitectura - Telco Churn MLOps

## Modelo desplegado
| Campo | Valor |
|---|---|
| Modelo registrado | `telco-churn` |
| Alias servido | `production` |
| Version del registro | **v5** |
| Run de MLflow | `995afbd52515495bb2615121fae16e4f` (experimento `telco-churn`) |
| Seleccion | mayor F1 en CV 5-fold sobre train (cv_f1=0.6371); F1 test=0.6311 |

El servicio resuelve el alias al arrancar y expone version y run_id en `/health` y en cada `/predict`.

## Componentes
- **MLflow** (Deployment 1 replica + PVC + Service LoadBalancer :5000): tracking, Model Registry y proxy de artefactos (`--serve-artifacts`). Backend sqlite en el PVC; `strategy: Recreate` por ser RWO.
- **churn-service** (imagen propia `churn-service:local`, FastAPI + uvicorn): 3 replicas, readiness `/ready`, liveness `/health`, preStop 5 s. Carga `models:/telco-churn@production` desde `http://mlflow:5000`.
- **Service churn-service** (LoadBalancer :8000): reparte por conexion entre pods listos.
- **UI Streamlit**: consume el Service de Kubernetes.

## Drift
- Data drift: KS (continuas, alpha 0.05 con Bonferroni = 0.0167) y PSI (categoricas, aviso > 0.1, alarma > 0.2). Calibracion: PSI max p99 en lotes sanos = 0.0242; falsas alarmas = 3.7%.
- Concept drift: alarma si F1 < 90% del baseline (0.6311) durante 3 lotes seguidos. En la simulacion el cambio empieza en el lote 5 y la alarma salta en el lote 7.
- Retraso de etiquetas: monitoreo de data drift y de la distribucion de predicciones, etiquetado de una muestra, evaluacion retrasada y reentrenamiento + cambio de alias.

## Reparto de trabajo
| Integrante | Componentes |
|---|---|
| (completar) | |
