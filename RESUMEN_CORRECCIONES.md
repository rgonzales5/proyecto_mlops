# Resumen de la revisión y corrección de los notebooks

Archivos nuevos (los originales no se tocaron):

- `01_train_y_drift_corregido.ipynb`: entrenamiento, MLflow y drift.
- `02_deploy_y_demo_corregido.ipynb`: contenedor, Kubernetes y demos.
- `verificacion_local/`: copias **ejecutadas** de ambos notebooks en modo local, como prueba de que el código corre.

## Qué se pudo ejecutar y qué no

En esta máquina no están instalados Docker ni kubectl. Se creó un entorno aislado `.venv` (Python 3.12, mlflow 2.14.3) y se ejecutó todo en **modo local** (`MLOPS_MODO=local`). En ese modo MLflow corre en el host con la misma configuración que en el clúster:

| Parte | Estado |
|---|---|
| Notebook 1 completo (dataset, MLflow, 5 runs, registro, alias, data drift, pytest, concept drift) | Ejecutado sin errores |
| Notebook 2: prueba del servicio FastAPI contra el Registry real, requirements, Dockerfile, YAML | Ejecutado sin errores |
| Notebook 2: `docker build`, despliegue en Kubernetes, balanceo, autorreparación, escalado, Streamlit | **No ejecutado** (falta Docker Desktop). Revisado a fondo; los YAML se validaron sintácticamente |

Resultados de la ejecución local: el alias `production` apunta a la v5 (`rf5_n250_d8_cwbalanced`, cv_f1 = 0.637, F1 en test = 0.631). El lote verde da exit 0 y el rojo exit 1. La tasa de falsas alarmas con lotes sanos es del 3.7%. Pasan las 4 pruebas de pytest. En concept drift el cambio empieza en el lote 5 y la alarma salta en el lote 7.

Para la entrega hay que ejecutar los dos notebooks corregidos con Docker Desktop + Kubernetes activos (modo por defecto `k8s`) y entregarlos **con outputs**.

## Errores encontrados y cómo se corrigieron

### Errores que impedían que el proyecto funcionara

1. **El notebook 1 se detenía en la primera celda.** `kubectl cluster-info` fallaba porque kubectl intentaba conectarse a `localhost:8080`, es decir, no había ningún contexto configurado (Kubernetes no estaba activo o no se había seleccionado `docker-desktop`). Corrección: el mensaje de error ahora reconoce este caso y sugiere `kubectl config use-context docker-desktop`.
2. **Los artefactos de MLflow estaban mal configurados (error crítico).** El servidor usaba `--default-artifact-root=/mlflow/mlruns`, así que cada cliente intentaba escribir el modelo en su propio disco. El notebook en Windows lo guardaba en local y los pods nunca podían descargarlo, con lo que fallaban el registro, el concept drift y el servicio. Corrección: `--serve-artifacts --artifacts-destination=/mlflow/mlartifacts --default-artifact-root=mlflow-artifacts:/`, para que el modelo se suba y se descargue por HTTP. Se verificó que el modelo se descarga por alias.
3. **`requirements.txt` era imposible de instalar.** Pedía `pyarrow==17.0.0`, pero `mlflow==2.14.3` exige `pyarrow<16`. Se comprobó con pip (`ResolutionImpossible`), así que `docker build` habría fallado. Corrección: las versiones se fijan con las **exactas del entorno de entrenamiento** (sklearn, numpy, pandas, pyarrow, etc.). Esto también evita errores al deserializar el modelo.
4. **Faltaban `setuptools` y había un problema con SQLAlchemy.** mlflow 2.14 importa `pkg_resources`, que no viene ni en Python 3.12 ni en `python:3.12-slim`. Además, SQLAlchemy 2.1 impide arrancar el servidor de mlflow 2.14. Corrección: se fijan `setuptools` y `sqlalchemy<2.1` en la imagen, y el notebook avisa si faltan en el entorno.
5. **La demo de balanceo fallaba siempre.** En Docker Desktop el LoadBalancer devuelve `hostname: localhost` y no una `ip`, así que el notebook nunca lo detectaba y recurría a `kubectl port-forward`, que se conecta a **un solo pod**. Corrección: ahora se acepta `ip` o `hostname`, el plan B es el NodePort (que sí reparte entre pods), se usa una conexión TCP nueva por petición y se comprueba que todos los pods sirven el `run_id` de `production`.
6. **Los pods podían reiniciarse en bucle.** El modelo se cargaba al importar la app (hasta 150 s de reintentos) mientras la livenessProbe empezaba a los 15 s. Corrección: la carga se hace en segundo plano, `/health` sirve para liveness y `/ready` (que devuelve 503 hasta que el modelo está cargado) sirve para readiness.

### Errores en las demostraciones exigidas

7. **La autorreparación no demostraba que el servicio "no deja de responder".** Solo se hacía una petición después del borrado y la comprobación `new_pod != victim` siempre era cierta. Corrección: un hilo envía tráfico continuo durante el borrado y la recuperación, se cuentan los éxitos y los fallos (se exige al menos un 95% de éxito) y se identifica el pod nuevo. Además se añadió un `preStop` para no perder peticiones.
8. **Al bajar a 3 réplicas el notebook no esperaba nada.** `pods_running(3)` comprobaba `>= 3`, algo que ya se cumplía con 5 pods. Corrección: ahora se esperan exactamente n pods listos y ninguno en estado de terminación.
9. **El resumen final siempre decía "[OK]"** aunque alguna prueba hubiera fallado. Corrección: el resumen muestra los resultados reales de cada prueba.
10. **Volver a ejecutar el notebook no actualizaba los pods.** Si se reconstruía la imagen con el mismo tag, `kubectl apply` no los reiniciaba. Corrección: se añade `kubectl rollout restart`.
11. **Faltaba la evidencia de las 4 pruebas**, que el enunciado exige. Corrección: cada demo guarda su registro de terminal en `evidence/`.
12. **Faltaba el documento de arquitectura** con la versión y el run desplegados, que el enunciado exige. Corrección: se genera `ARCHITECTURE.md` con los datos reales del Registry. La tabla de reparto de trabajo debe completarla el equipo.

### Errores de metodología (MLflow y drift)

13. **El modelo se elegía con el F1 del conjunto de test**, lo que sobreestima su rendimiento. Ahora se elige por F1 en validación cruzada de 5 folds sobre train (`cv_f1`) y el test solo se usa para reportar.
14. **Se reutilizaba el mismo `ColumnTransformer` en los 5 pipelines.** Ahora se crea uno nuevo en cada run. También se registran la firma del modelo, un ejemplo de entrada, nombres de run descriptivos y los parámetros del split, y se añade un alias `challenger`.
15. **El notebook decía ser idempotente pero no lo era**: cada ejecución registraba 5 versiones nuevas. Ahora no se reentrena si ya existe el alias (para forzarlo se usa `MLOPS_FORCE_RETRAIN=1`).
16. **Se usaba `python` en lugar de `sys.executable`**, que puede ser otro intérprete. Pasaba lo mismo con `mlflow` y `streamlit` como ejecutables de PATH.
17. **Se aplicaba KS a `SeniorCitizen`**, que es una variable binaria y discreta. Ahora las columnas están fijadas en `src/features.py`: KS solo para las variables continuas y PSI para las categóricas y binarias.
18. **Faltaba corrección por comparaciones múltiples.** Se aplicaban 3 pruebas KS con p < 0.05 cada una. Ahora se usa Bonferroni (0.05/3).
19. **El umbral se justificaba solo con bibliografía.** Ahora también se calibra empíricamente con 300 lotes sanos: el PSI p99 es 0.024, muy por debajo del umbral de 0.2, y la tasa de falsas alarmas es del 3.7%. Se añadió el estado AMARILLO (0.1 < PSI ≤ 0.2) y `tests/test_drift.py` (pytest).
20. **El concept drift tenía varios problemas.** El texto decía que se invertían etiquetas en los lotes 0-2, pero el código lo hacía del lote 2 en adelante. El baseline era el F1 de un solo lote (muy ruidoso) y solo había 6 lotes con ruido aleatorio. Ahora hay 12 lotes con un cambio real y gradual de `P(y|X)` en un subgrupo (clientes con contrato anual o bianual que empiezan a abandonar). El baseline es el F1 en todo el test, se calcula la probabilidad de falsa alarma, se comprueba que el data drift sigue en VERDE (las X no cambian) y se registra en MLflow (experimento `telco-churn-monitoring`).
21. **Retraso de etiquetas.** Antes solo se mencionaba. Ahora la gráfica muestra que la tasa de churn predicha (sin etiquetas) no se mueve mientras la real sube, y se describe una estrategia concreta en 4 pasos.

### Menores

- Las instrucciones decían `jupytext --to ipynb 01_train_y_drift.py`, pero ese `.py` no existe.
- El Service usaba el puerto 80 (en Windows suele estar ocupado). Ahora usa el 8000.
- El límite de memoria era de 512 MiB y había riesgo de OOM. Ahora es de 1 GiB.
- Se añadieron `imagePullPolicy: Never` (para que el error sea claro si la imagen no está en el clúster), `strategy: Recreate` para MLflow (PVC RWO con sqlite), `.dockerignore` y un usuario no root.
- Al servicio se le añadió la conversión de tipos según la firma, el error 422 si faltan columnas y la carga de exactamente la versión que resuelve el alias.
- La UI de Streamlit ahora maneja errores y muestra pod, versión y run_id.

## Cómo ejecutar para la entrega

```powershell
.\.venv\Scripts\python -m pip install streamlit
.\.venv\Scripts\python -m pip install jupyterlab
kubectl config use-context docker-desktop
.\.venv\Scripts\jupyter lab
```

Después hay que abrir y ejecutar `01_train_y_drift_corregido.ipynb` y luego `02_deploy_y_demo_corregido.ipynb`.

Archivos generados durante la verificación local, que se pueden borrar antes de entregar: `mlflow_local/` (MLflow local de prueba) y `.venv/` (entorno). En modo `k8s` el notebook 1 vuelve a entrenar y a registrar en el MLflow del clúster.
