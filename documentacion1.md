# Documentación 1: preguntas y respuestas para la defensa

Preguntas que el profesor puede hacer, ordenadas según el esquema de la presentación. Las respuestas usan los **datos reales** del proyecto ejecutado en Kubernetes y están escritas para decirlas en voz alta.

Debajo de cada respuesta, la línea **Dónde verlo** indica el archivo y la celda o línea donde está el código o el resultado, para que puedas abrirlo si el profesor lo pide.

## Cómo leer las referencias

- **NB1** = `01_train_y_drift_corregido.ipynb` y **NB2** = `02_deploy_y_demo_corregido.ipynb`.
- Las celdas se indican con el **título de la sección** y con el **número entre corchetes `[n]`** que Jupyter muestra a la izquierda de cada celda de código en tus notebooks guardados. Si vuelves a ejecutar una celda, ese número cambia, pero el título de la sección no.
- Los archivos `.py`, `.yaml` y el `Dockerfile` los generan los notebooks. Las referencias del tipo `src/train.py:45` indican el archivo y la línea; en VS Code puedes ir a una línea con **Ctrl+G**.
- `evidence/` guarda los resultados de la ejecución en Kubernetes.

## Datos clave para tener a mano

| Dato | Valor | Dónde verlo |
|---|---|---|
| Dataset | Telco Customer Churn (IBM), 7043 clientes, 19 variables de entrada | NB1, sección "1. Dataset", celda [4] |
| Modelo en producción | `telco-churn`, **versión 5**, alias `production` | `evidence/registry_info.json` · NB1, celda [10] |
| Run de MLflow | `995afbd52515495bb2615121fae16e4f` | `evidence/registry_info.json` · `ARCHITECTURE.md` |
| Configuración ganadora | RandomForest, 250 árboles, profundidad 8, `class_weight=balanced` | `src/train.py:30` |
| Métricas | F1 en validación cruzada 0,637 · F1 en test 0,631 · recall 0,775 · precisión 0,532 · ROC AUC 0,842 · accuracy 0,759 | `evidence/registry_info.json` |
| Réplicas | 3 (escalado a 5 y de vuelta a 3) | `k8s/deployment.yaml:7` · `evidence/02_replicas_running.txt` |
| Autorreparación | 119 peticiones durante el borrado de un pod, **0 fallidas**, recuperación en 22,4 s | `evidence/04_autorreparacion.txt` |
| Data drift | Falsas alarmas con lotes sanos: 3,7 % · lote verde pasa · lote rojo falla | `evidence/drift_calibracion.json`, `drift_verde.json`, `drift_rojo.json` |
| Concept drift | Cambio en el lote 5, alarma en el lote 7 | `evidence/concept_drift.json` y `concept_drift.png` |

---

## 1. El problema

**¿Qué problema resuelven?**
Predecimos qué clientes de una empresa de telecomunicaciones van a darse de baja (churn). Si la empresa lo sabe a tiempo, puede ofrecerles algo para retenerlos. Es una clasificación binaria: se va o se queda.
> **Dónde verlo:** NB1, primera celda (título) y sección "1. Dataset". La variable objetivo se convierte a 0/1 en `src/features.py:24` (`y = (df[TARGET] == "Yes")`).

**¿Por qué eligieron este dataset? ¿Cumple el enunciado?**
Sí. Tiene 7043 registros (el mínimo es 1000) y 19 variables de entrada, lo que permite un análisis de drift realista. Tiene 3 numéricas continuas (antigüedad `tenure`, cargo mensual `MonthlyCharges` y cargo total `TotalCharges`), una binaria (`SeniorCitizen`) y 15 categóricas, como el tipo de contrato o el método de pago. Al mezclar tipos de variable podemos aplicar una prueba estadística distinta a cada tipo, como pide el enunciado.
> **Dónde verlo:** NB1, sección "1. Dataset": la celda [3] descarga el CSV y la celda [4] imprime `Shape: (7043, 21)`, los tipos y el balance. Las listas de columnas por tipo están en `src/features.py:8-18`, que se escribe en la celda [5].

**¿Qué limpieza hicieron a los datos?**
`TotalCharges` venía como texto y tenía 11 valores en blanco. Lo convertimos a número y los nulos se imputan con la mediana dentro del pipeline. Las categóricas se pasan por One-Hot Encoding y las numéricas se estandarizan. Todo va dentro del pipeline de scikit-learn, así que el mismo preprocesamiento viaja con el modelo hasta producción.
> **Dónde verlo:** la conversión a número está en `src/features.py:23` y los 11 blancos los cuenta NB1, celda [4]. La imputación, el One-Hot y la estandarización están en `src/train.py:34-40` (función `make_preprocessor`).

**¿Por qué usan F1 y no accuracy?**
Porque las clases están desbalanceadas: solo el 26,5 % de los clientes se va. Un modelo que dijera siempre "se queda" tendría un 73 % de accuracy y no serviría para nada. F1 combina precisión y recall de la clase que nos importa, los que se van.
> **Dónde verlo:** el balance (0,735 / 0,265) lo imprime NB1, celda [4]. La justificación está en la celda de texto siguiente ("La inspeccion confirma") y las métricas se calculan en `src/train.py:92-97`.

**Un F1 de 0,63, ¿no es bajo?**
Para este dataset es un valor razonable: los trabajos publicados suelen estar entre 0,60 y 0,65. Además, el enunciado dice que se evalúa la ingeniería alrededor del modelo, no su exactitud. Lo importante para el negocio es el recall de 0,78: detectamos casi 8 de cada 10 clientes que se van, a cambio de algunas falsas alarmas (precisión 0,53). Para una campaña de retención eso es aceptable, porque llamar a un cliente que no se iba a ir cuesta poco.
> **Dónde verlo:** `evidence/registry_info.json` (métricas `f1`, `recall`, `precision`) y en la interfaz de MLflow, en el run de la v5. El enunciado lo dice en el apartado "1. Objetivo del proyecto".

---

## 2. Arquitectura

**Explique la arquitectura del sistema.**
Todo corre en Kubernetes dentro de Docker Desktop, en Windows. Hay dos piezas principales:
- **MLflow**: un Deployment con 1 réplica, un volumen persistente (PVC) donde guarda la base de datos y los modelos, y un Service en el puerto 5000.
- **El servicio de inferencia**: nuestra imagen Docker con FastAPI, desplegada con 3 réplicas detrás de un Service LoadBalancer en el puerto 8000.

Los pods del servicio piden el modelo a MLflow por el DNS interno del clúster (`http://mlflow:5000`). La interfaz de Streamlit llama al Service de Kubernetes, no a un proceso local.
> **Dónde verlo:** el resumen está en `ARCHITECTURE.md`, sección "Componentes". MLflow está en `k8s/mlflow-pvc.yaml`, `k8s/mlflow-deployment.yaml` y `k8s/mlflow-service.yaml`, que escribe NB1, celda [6]. El servicio está en `k8s/deployment.yaml` y `k8s/service.yaml`, que escribe NB2, celda [23]. La dirección interna de MLflow está en `k8s/deployment.yaml:24` y la URL que usa la UI en `ui/app.py:5`.

**¿Por qué pusieron MLflow dentro del clúster y no en su computadora?**
Porque el Model Registry es la fuente de verdad del modelo que está en producción. Si viviera en la laptop, los pods dependerían de un proceso fuera del clúster que se cae al cerrar Jupyter. Dentro del clúster, los pods lo encuentran por DNS, los datos persisten en el PVC y la trazabilidad es real: el mismo `run_id` aparece en MLflow y en la respuesta de la API.
> **Dónde verlo:** NB1, sección "2. MLflow dentro del cluster", celda de texto "Decision de arquitectura". El despliegue y la comprobación de que MLflow responde están en la celda [7], y el pod en `evidence/00_mlflow_cluster.txt`.

**¿Cómo llegan los modelos de MLflow a los pods?**
MLflow funciona como proxy de artefactos (`--serve-artifacts`): todos los clientes suben y descargan los modelos por HTTP y el servidor los guarda en el PVC. Este fue uno de los errores que corregimos. Al principio MLflow devolvía una ruta local del disco, así que el notebook guardaba el modelo en Windows y los pods nunca podían descargarlo.
> **Dónde verlo:** `k8s/mlflow-deployment.yaml:20-23` (los argumentos `--serve-artifacts`, `--artifacts-destination` y `--default-artifact-root=mlflow-artifacts:/`). NB1, celda [10], imprime `Origen de artefactos: mlflow-artifacts:/...`, lo que confirma que el modelo se guarda por HTTP. La explicación del error está en `RESUMEN_CORRECCIONES.md`, punto 2.

**¿Por qué MLflow tiene una sola réplica si piden alta disponibilidad?**
La alta disponibilidad que exige el enunciado es la del servicio de inferencia, que tiene 3 réplicas. MLflow usa SQLite en un volumen `ReadWriteOnce`, que solo admite un escritor. Por eso usamos `strategy: Recreate`, para que nunca haya dos servidores escribiendo a la vez. Además, el servicio solo consulta MLflow al arrancar: si MLflow se cae, los pods que ya están corriendo siguen respondiendo. En producción real usaríamos PostgreSQL y un almacenamiento de objetos tipo S3 para poder replicarlo.
> **Dónde verlo:** la réplica única y la estrategia Recreate están en `k8s/mlflow-deployment.yaml:7-8`, SQLite en la línea 20 y `ReadWriteOnce` en `k8s/mlflow-pvc.yaml:6`. Que el modelo solo se carga al arrancar se ve en `serve/app.py:16-28` (función `load_model`).

---

## 3. Entrenamiento y MLflow

**¿Cómo garantizan que el entrenamiento es reproducible?**
Fijamos la semilla 42 en el split y en el modelo, y la división es 80/20 estratificada para conservar la proporción de churn. La semilla, el tamaño del test y el número de filas de train y de test quedan registrados como parámetros en cada run de MLflow. Las listas de columnas están fijadas en `src/features.py`.
> **Dónde verlo:** la semilla y el tamaño del test están en `src/train.py:19-20`, el split estratificado en las líneas 45-46 y el registro de parámetros en la línea 81 (`mlflow.log_params`). En la interfaz de MLflow aparecen en la pestaña Parameters de cada run. NB1, celda [8], escribe `src/train.py`.

**¿Qué representan los 5 runs?**
Son 5 configuraciones de RandomForest con distintos hiperparámetros: número de árboles, profundidad máxima, mínimo de muestras por hoja y si se balancean las clases. Todos usan los mismos datos y el mismo preprocesamiento, así que son comparables entre sí.
> **Dónde verlo:** la lista `GRID` en `src/train.py:25-31` y el bucle que crea un run por configuración en las líneas 78-105. NB1, celda [9], ejecuta el entrenamiento y la celda [10] lista las 5 versiones con su `cv_f1`.

**¿Cómo eligieron el modelo? ¿Por qué ese?**
Por el mayor F1 en validación cruzada de 5 folds sobre el conjunto de entrenamiento (`cv_f1`). Ganó la versión 5: 250 árboles, profundidad 8 y `class_weight=balanced`, con un cv_f1 de 0,637. Las dos configuraciones con clases balanceadas fueron las mejores, porque balancear sube el recall de la clase minoritaria. La profundidad 8 limita el sobreajuste: el modelo sin límite de profundidad (run 1) fue el peor, con cv_f1 de 0,54.
> **Dónde verlo:** la validación cruzada está en `src/train.py:76` y `:88` (`cross_val_score`), y la elección del mejor en las líneas 107-110 (`ranked = sorted(...)` y la asignación de alias). La comparación de los 5 runs la muestra NB1, celda [10].

**¿Por qué no eligieron con el F1 del test?**
Si eliges con el test, el test deja de ser una medición independiente y sobreestimas el rendimiento. Con validación cruzada el test queda limpio para reportar. Y de hecho coinciden bastante: 0,637 en CV frente a 0,631 en test, señal de que el modelo generaliza.
> **Dónde verlo:** la validación cruzada solo usa `X_tr, y_tr` en `src/train.py:88`, y el test solo se usa para calcular las métricas reportadas en las líneas 90-97. La explicación está en NB1, celda de texto de "3. Entrenamiento y Model Registry", y los valores (`cv_f1` y `f1`) en `evidence/registry_info.json`.

**¿Qué es el Model Registry y cómo usaron el versionado?**
Es el catálogo de modelos de MLflow. Cada uno de los 5 runs se registró como una versión del modelo `telco-churn`, de la v1 a la v5. Con alias marcamos explícitamente cuál se despliega: `production` apunta a la v5 y `challenger` a la segunda mejor.
> **Dónde verlo:** el registro de cada versión está en `src/train.py:102` (`mlflow.register_model`), los alias en las líneas 109-110 y la descripción de la versión elegida en la línea 111. NB1, celda [10], muestra las versiones con `<- production`. En la interfaz de MLflow, pestaña **Models** > `telco-churn`.

**¿Por qué el servicio carga el modelo por alias y no por una ruta?**
Porque así cambiar el modelo en producción no requiere reconstruir la imagen ni tocar la configuración. Basta con mover el alias `production` a otra versión y reiniciar los pods con `kubectl rollout restart`. El enunciado lo exige: el servicio consume el modelo por esa referencia, no por un archivo suelto.
> **Dónde verlo:** el alias se configura con una variable de entorno en `k8s/deployment.yaml:26` (`MODEL_ALIAS: production`) y se lee en `serve/app.py:10`. El alias se resuelve en `serve/app.py:20` y se carga esa versión exacta en la línea 21. La decisión está explicada en NB2, sección "1. Servicio de inferencia".

**¿Cómo demuestran la trazabilidad entre el modelo que sirve y el experimento?**
Cada respuesta de la API incluye `version` y `run_id`. En la demo, el `run_id` que devuelve la API (`995afbd5...`) coincide con el de la versión `production` en el Model Registry y con el run del experimento. El notebook 2 lo verifica automáticamente en todos los pods.
> **Dónde verlo:** la API añade `version` y `run_id` a cada respuesta en `serve/app.py:40-43` (función `info`). La comprobación automática en todos los pods es NB2, sección "4. Demo 2: balanceo de carga", celda [26] (`assert run_ids == {mv.run_id}`). Las respuestas reales están en `evidence/03_balanceo.txt` y la comparación con el registro en `ARCHITECTURE.md`.

**Muéstrenme en la interfaz de MLflow cómo compararían los runs.**
Abro el experimento `telco-churn`, ordeno por `cv_f1` de mayor a menor, selecciono los 5 runs y pulso **Compare**. Ahí se ven los parámetros frente a las métricas y el gráfico de coordenadas paralelas, donde se nota que `class_weight=balanced` y una profundidad media dan el mejor F1. Luego voy a **Models**, abro `telco-churn` y muestro la v5 con el alias `production`.
> **Dónde verlo:** en `http://localhost:5000`. Los pasos están en NB1, celda de texto "Lo que se demuestra en la UI de MLflow", al final de la sección 3. Tus capturas, en la carpeta `capturas\`.

---

## 4. Calidad y drift

**¿Qué diferencia hay entre data drift y concept drift?**
En el data drift cambian los datos de entrada, la distribución de X: por ejemplo, llegan clientes más antiguos o con tarifas más altas. En el concept drift cambia la relación entre las entradas y la salida, P(y|X): los clientes se ven iguales, pero ahora se comportan distinto. Por ejemplo, aparece un competidor y empiezan a irse clientes que antes se quedaban.
> **Dónde verlo:** NB1, primera celda de texto de la sección "5. Concept drift" (`Data drift: cambia P(X). Concept drift: cambia P(y|X)`).

**¿Qué prueba usaron para cada tipo de variable y por qué?**
- **Numéricas continuas: Kolmogorov-Smirnov de dos muestras.** No asume ninguna distribución (la antigüedad, por ejemplo, es bimodal) y compara la distribución completa, no solo la media.
- **Categóricas y la binaria: PSI (Population Stability Index).** Mide cuánto se redistribuyó el peso entre categorías y es fácil de interpretar. KS no sirve para variables discretas.
> **Dónde verlo:** la justificación está en NB1, sección "4. Data drift", celda de texto "Pruebas elegidas y por que". Las funciones están en `src/drift/stats.py:8` (`ks_test`) y `:13` (`psi_categorical`). Qué prueba se aplica a cada variable lo decide `src/drift/data_drift.py:19` (KS para `NUM_CONT`) y `:23` (PSI para `DRIFT_CAT`). Las listas están en `src/features.py:8` y `:18`.

**¿De dónde salen los umbrales?**
- **KS:** significancia de 0,05 con corrección de Bonferroni. Como hacemos 3 pruebas, cada una usa 0,05/3 ≈ 0,017. Sin corrección, la probabilidad de una falsa alarma en un lote sano subiría a cerca del 14 %.
- **PSI:** más de 0,2 es drift y entre 0,1 y 0,2 es aviso. Es la convención de la industria del scoring crediticio (Siddiqi, 2006).
- Además lo **calibramos con datos**: tomamos 300 lotes sanos de 500 clientes. El PSI máximo en el peor 1 % de esos lotes fue 0,024, muy por debajo de 0,2, y la tasa de falsas alarmas fue del 3,7 %, dentro del 5 % esperado.
> **Dónde verlo:** los umbrales están en `src/drift/data_drift.py:8-10` (`ALPHA`, `PSI_WARN`, `PSI_ALERT`) y la corrección de Bonferroni en la línea 17. La calibración es NB1, sección "Calibracion empirica de los umbrales", celda [13]. Los resultados están en `evidence/drift_calibracion.json`.

**¿Cómo demuestran que la prueba funciona?**
Con dos lotes. El **verde** son 500 clientes del mismo origen que el entrenamiento: la prueba pasa (estado VERDE, exit code 0). El **rojo** tiene drift inyectado a propósito: +24 meses de antigüedad, tarifas un 30 % más caras y el 80 % de los clientes pasados a contrato mensual. La prueba falla (estado ROJO, exit code 1) y señala las variables `tenure`, `MonthlyCharges`, `TotalCharges` y `Contract`. Además está automatizada con pytest: 4 pruebas que pasan.
> **Dónde verlo:** los lotes se crean en `src/drift/make_batches.py`: el verde en la línea 9 y el rojo en las líneas 13-19. NB1, celda [12], los genera. El lote verde es la celda [14], el rojo la celda [15] y la tabla comparativa la celda [16]. Los informes están en `evidence/drift_verde.json` y `drift_rojo.json`. Las pruebas de pytest están en `tests/test_drift.py:14-34` y se ejecutan en NB1, celda [17] (`4 passed`).

**¿Por qué devuelve un exit code?**
Para poder integrarla en un pipeline de CI/CD o en un job programado sin tener que leer logs: si devuelve 1, el pipeline se detiene y avisa.
> **Dónde verlo:** `src/drift/data_drift.py:46` (`sys.exit(1 if res["any_drift"] else 0)`). NB1, celdas [14] y [15], imprimen `Exit code: 0` y `Exit code: 1`.

**¿Cómo simularon el concept drift?**
Hicimos 12 lotes semanales de 300 clientes. Las entradas tienen siempre la misma distribución, pero desde el lote 5 cambia la regla: una fracción creciente de los clientes con contrato anual o bianual, que antes casi nunca se iban, ahora se van (15 %, 30 %, 45 % y luego 60 %). Es un cambio real de la relación entrada-salida en un subgrupo, no ruido aleatorio.
> **Dónde verlo:** la configuración está en `src/drift/concept_drift.py:12` (`N_BATCHES, BATCH_SIZE, DRIFT_AT = 12, 300, 5`) y la simulación en la función `make_batches`, líneas 17-31. El cambio de regla está en las líneas 25-29. NB1, celda [18], escribe el script y la celda [19] lo ejecuta.

**¿Cuál es el criterio de reentrenamiento?**
Se dispara la alarma cuando el F1 de un lote cae más de un 10 % respecto al baseline durante 3 lotes seguidos. El baseline es el F1 en todo el test, 0,631, así que el umbral es 0,568. En la simulación el cambio empezó en el lote 5 y la alarma saltó en el lote 7: los lotes 5, 6 y 7 tuvieron F1 de 0,566, 0,546 y 0,493.
> **Dónde verlo:** `src/drift/concept_drift.py:13` (`DROP, SUSTAIN = 0.10, 3`). El baseline y el umbral se calculan en las líneas 50-51 y la regla de 3 lotes seguidos está en la función `first_alarm`, líneas 34-40. La tabla por lote la imprime NB1, celda [19], y está guardada en `evidence/concept_drift.json`.

**¿Por qué 10 % y 3 lotes?**
Medimos que, por puro ruido de muestreo, un lote sano cae bajo el umbral un 3,5 % de las veces. Exigir 3 lotes seguidos baja la probabilidad de falsa alarma a 0,035³, unas 4 de cada 100.000. El precio es detectar el problema 2 lotes más tarde. Ojo: en el lote 2 el F1 bajó a 0,567 sin que hubiera drift, y el criterio de 3 lotes evitó una falsa alarma.
> **Dónde verlo:** el cálculo con 200 lotes sanos está en `src/drift/concept_drift.py:53-59`. Los valores son `p_lote_sano_bajo_umbral` y `p_falsa_alarma_3_seguidos` en `evidence/concept_drift.json`, y NB1, celda [19], los imprime. El lote 2 aparece en la misma tabla.

**En el concept drift, ¿la prueba de data drift lo detectó?**
No, y es justamente lo que queríamos mostrar: en los 12 lotes el data drift salió VERDE, porque las entradas no cambiaron. Por eso hacen falta las dos pruebas.
> **Dónde verlo:** cada lote pasa por la prueba de data drift en `src/drift/concept_drift.py:67`. La columna `data_drift` de la tabla de NB1, celda [19], sale en VERDE en los 12 lotes, y también aparece en `evidence/concept_drift.json`.

**En producción las etiquetas llegan tarde. ¿Qué harían mientras tanto?**
Es la limitación principal. La gráfica lo muestra: la tasa de churn predicha (que se puede calcular al instante) se queda en torno al 39 %, mientras la real sube del 26 % al 52 %. Sin etiquetas, un concept drift puro no se ve. Nuestra estrategia tiene 4 partes:
1. Mientras no hay etiquetas, vigilar el data drift y la distribución de las predicciones. Detectan cambios en los datos o en el comportamiento del modelo, aunque no un cambio de concepto puro.
2. Conseguir etiquetas tempranas: etiquetar a mano una muestra pequeña cada semana o usar señales adelantadas, como las solicitudes de portabilidad o las llamadas para dar de baja.
3. Cuando llegan las etiquetas reales, calcular el F1 de cada lote con su fecha original y aplicar el criterio de 3 lotes.
4. Si salta la alarma, reentrenar con los datos recientes, registrar una nueva versión en MLflow y mover el alias `production` después de compararla con la actual.
> **Dónde verlo:** el panel inferior de `evidence/concept_drift.png`, que NB1 muestra en la celda [20] y que se dibuja en `src/drift/concept_drift.py:80-81`. La estrategia está en NB1, celda de texto "El problema del retraso de etiquetas", al final de la sección 5. El monitoreo también queda registrado en MLflow, experimento `telco-churn-monitoring` (`src/drift/concept_drift.py:95-104`).

---

## 5. Despliegue (Docker y Kubernetes)

**¿Qué contiene su Dockerfile?**
Parte de `python:3.12-slim`, la misma versión de Python con la que entrenamos. Instala las dependencias de `requirements.txt`, copia la app de FastAPI, crea un usuario sin privilegios de root y arranca con uvicorn en el puerto 8000. La imagen no incluye el modelo: lo descarga de MLflow al arrancar.
> **Dónde verlo:** `serve/Dockerfile`, líneas 1-10: la imagen base en la línea 1, la instalación en la 5, el usuario sin root en las 7-8 y el arranque en la 10. Lo genera NB2, sección "2. Contenedor", celda [21]. La construcción de la imagen es la celda [22] y su resultado está en `evidence/01_imagen.txt`.

**¿Por qué fijaron las versiones de las dependencias?**
Por reproducibilidad, y porque el modelo es un objeto serializado de scikit-learn: si en el contenedor hay otra versión de scikit-learn o de numpy distinta a la del entrenamiento, el modelo puede no cargar o comportarse distinto. Por eso fijamos exactamente las mismas versiones del entorno de entrenamiento, incluida `mlflow==2.14.3`. En el original había `pyarrow==17`, que es incompatible con esa versión de mlflow, y la imagen no se podía construir.
> **Dónde verlo:** `serve/requirements.txt`, líneas 1-12 (`mlflow==2.14.3` en la línea 1). En NB2, celda [21], la función `pin()` toma las versiones del entorno de entrenamiento. La explicación del error de `pyarrow` está en `RESUMEN_CORRECCIONES.md`, punto 3.

**¿Por qué 3 réplicas?**
Es el mínimo del enunciado y permite demostrar balanceo y autorreparación sin quedarnos sin servicio: si se cae una, quedan dos atendiendo.
> **Dónde verlo:** `k8s/deployment.yaml:7` (`replicas: 3`). Los 3 pods en estado Running están en `evidence/02_replicas_running.txt`, que genera NB2, celda [24].

**¿Qué son la readiness probe y la liveness probe?**
- La **liveness** (`/health`) le dice a Kubernetes si el proceso está vivo. Si falla varias veces, Kubernetes reinicia el contenedor.
- La **readiness** (`/ready`) dice si el pod está listo para recibir tráfico. La nuestra responde 503 hasta que el modelo termina de descargarse, así el Service nunca envía peticiones a un pod sin modelo.
> **Dónde verlo:** las probes están en `k8s/deployment.yaml:27-35`. Los endpoints están en `serve/app.py:63` (`/health`) y `:70` (`/ready`, que devuelve 503 si no hay modelo).

**¿Cómo demuestran el balanceo de carga?**
Cada respuesta de la API incluye el nombre del pod que la atendió. Enviamos 30 peticiones, cada una con una conexión nueva, y las atendieron los 3 pods (16, 10 y 4 peticiones). El reparto no es exactamente igual porque Kubernetes reparte conexiones de forma aleatoria. Con 5 réplicas, 50 peticiones se repartieron entre los 5 pods.
> **Dónde verlo:** NB2, sección "4. Demo 2: balanceo de carga", celda [26]. El detalle de cada petición y el conteo por pod están en `evidence/03_balanceo.txt`, y el reparto con 5 réplicas en `evidence/05_escalado.txt`. El nombre del pod lo añade `serve/app.py:11` (variable `HOSTNAME`).

**¿Por qué cada petición abre una conexión nueva?**
Porque Kubernetes (kube-proxy) reparte conexiones, no peticiones. Si el cliente reutiliza la misma conexión (keep-alive), todas las peticiones van al mismo pod. También por eso `kubectl port-forward` no sirve para demostrar balanceo: se conecta a un único pod. Ese era uno de los errores del notebook original.
> **Dónde verlo:** NB2, celda [26], cabecera `headers={"Connection": "close"}`. La detección del LoadBalancer sin `port-forward` está en NB2, sección "URL del Service", celda [25]. El error original está en `RESUMEN_CORRECCIONES.md`, punto 5.

**¿Cómo funciona la autorreparación? ¿Quién la hace?**
La hace el **ReplicaSet**, que mantiene el estado deseado de 3 réplicas: si borro un pod, crea otro. El **Service** solo envía tráfico a los pods listos. En nuestra prueba borramos el pod `...8c68t` mientras un hilo enviaba una petición cada 0,2 segundos. Kubernetes creó el pod `...jmm47` y volvió a tener 3 pods listos en 22,4 segundos. De 119 peticiones no falló ninguna.
> **Dónde verlo:** NB2, sección "5. Demo 3: autorreparacion", celda [27]: el hilo `trafico()` y el `kubectl delete pod`. El resultado real está en `evidence/04_autorreparacion.txt`. La interpretación (ReplicaSet frente a Service) está en la celda de texto siguiente.

**¿Cómo lograron que no se perdiera ninguna petición?**
Con dos cosas. El `preStop` hace que el pod que se borra espere 5 segundos antes de apagarse, tiempo en el que el Service ya lo ha sacado de su lista y deja de enviarle tráfico. Y la readiness probe hace que el pod nuevo no reciba tráfico hasta tener el modelo cargado.
> **Dónde verlo:** `k8s/deployment.yaml:36-38` (`preStop` con `sleep 5`) y `:27-30` (readiness probe). La justificación está en NB2, sección "3. Despliegue en Kubernetes", celda de texto "Decisiones".

**¿Cómo funciona el escalado?**
Con `kubectl scale deployment churn-service --replicas=5`. Los 2 pods nuevos descargan el modelo y, cuando la readiness probe los da por listos, empiezan a recibir tráfico. Luego volvimos a 3 y Kubernetes terminó los 2 pods sobrantes. El notebook espera exactamente el número pedido de pods.
> **Dónde verlo:** NB2, sección "6. Demo 4: escalado", celda [28], y `evidence/05_escalado.txt`. La espera exacta es la función `wait_pods` de NB2, celda [24] (`len(ready) == n and len(names) == n`).

**¿Podrían hacer el escalado automático?**
Sí, con un HorizontalPodAutoscaler que escale según el uso de CPU. Necesita el metrics-server en el clúster. No lo exige el enunciado, por eso lo hicimos manual.
> **Dónde verlo:** no está implementado (es una mejora futura). Los `requests` de CPU que necesitaría un autoescalado ya están definidos en `k8s/deployment.yaml:40`.

**¿Cómo actualizarían el modelo sin cortar el servicio?**
Movemos el alias `production` a la nueva versión en MLflow y ejecutamos `kubectl rollout restart deployment/churn-service`. Como el Deployment tiene `maxUnavailable: 0`, Kubernetes crea un pod nuevo, espera a que esté listo y solo entonces quita uno viejo. Nunca baja de 3 pods disponibles.
> **Dónde verlo:** `k8s/deployment.yaml:8-10` (`RollingUpdate` con `maxUnavailable: 0`). El `rollout restart` está en NB2, celda [24]. El cambio de alias se hace como en `src/train.py:109`.

---

## 6. Demo en vivo

**Hagan una predicción desde la interfaz.**
- Cliente que **se va**: antigüedad 2 meses, cargo mensual 95, contrato mes a mes, fibra óptica y pago con cheque electrónico.
- Cliente que **se queda**: antigüedad 60 meses, cargo mensual 25, contrato de 2 años, sin internet y pago automático con tarjeta.

Al pulsar varias veces "Predecir", cambia el `pod` que responde, pero la `version` (5) y el `run_id` siguen iguales. Eso demuestra que la UI consume el servicio de Kubernetes.
> **Dónde verlo:** la interfaz está en `ui/app.py`: el formulario en las líneas 10-15, la llamada a la API en la línea 28 y los datos de trazabilidad que muestra en la línea 33. NB2, sección "7. Streamlit (extra)": la celda [29] escribe la app y la celda [30] la arranca.

**¿Cómo sé que la UI no llama a un proceso local?**
Porque la respuesta trae el nombre del pod de Kubernetes, y ese nombre cambia entre peticiones. Un proceso local siempre devolvería el mismo nombre. Además, la URL de la API es la del Service de Kubernetes (`localhost:8000`).
> **Dónde verlo:** `ui/app.py:5` (URL del Service) y `:8` (se muestra en pantalla). NB2, celda [30], le pasa `SERVICE_URL` del clúster. El Service está en `k8s/service.yaml:6-9`.

**Borre un pod ahora.**
```powershell
kubectl get pods -l app=churn-service
```
```powershell
kubectl delete pod <nombre-de-un-pod>
```
```powershell
kubectl get pods -l app=churn-service -w
```
Se ve cómo un pod pasa a Terminating y aparece otro nuevo en ContainerCreating y luego Running. Mientras tanto, la UI sigue respondiendo.
> **Dónde verlo:** es la misma prueba que NB2, celda [27], hace de forma automática. Los comandos también están en `PASOS_PENDIENTES.md`, paso 10.

**Escálelo a 5.**
```powershell
kubectl scale deployment churn-service --replicas=5
```
```powershell
kubectl get pods -l app=churn-service
```
> **Dónde verlo:** NB2, celda [28], y `evidence/05_escalado.txt`.

---

## 7. Errores corregidos y lecciones

**¿Qué problemas tuvieron y cómo los resolvieron?**
Los tres más importantes:
1. **El modelo se guardaba en una ruta local.** MLflow devolvía a cada cliente una ruta de su propio disco, así que los pods no podían descargar el modelo. Lo resolvimos con el proxy de artefactos de MLflow, que sube y descarga los modelos por HTTP.
2. **Las dependencias eran incompatibles.** `pyarrow 17` choca con `mlflow 2.14.3` y la imagen no se podía construir. Ahora fijamos exactamente las versiones del entorno de entrenamiento. También tuvimos que fijar `setuptools` y `SQLAlchemy`, porque Python 3.12 ya no trae `setuptools` y SQLAlchemy 2.1 rompe esta versión de MLflow.
3. **El balanceo estaba mal probado.** El notebook usaba `port-forward`, que se conecta a un solo pod, y por eso parecía que el balanceo no funcionaba. Ahora usamos el LoadBalancer con una conexión nueva por petición.

También mejoramos la prueba de autorreparación, para que mida si el servicio deja de responder, y la selección del modelo, que pasó a hacerse con validación cruzada en lugar del test.
> **Dónde verlo:** `RESUMEN_CORRECCIONES.md` tiene la lista completa con los 21 puntos. El código original está en `01_train_y_drift.ipynb` (celda que escribe `k8s/mlflow-deployment.yaml` con `--default-artifact-root=/mlflow/mlruns`) y en `02_deploy_y_demo.ipynb` (celda de `requirements.txt` con `pyarrow==17.0.0` y celda que obtiene la URL del LoadBalancer). Las correcciones están en `k8s/mlflow-deployment.yaml:20-23`, `serve/requirements.txt` y NB2, celdas [25] y [26].

**¿Qué aprendieron?**
Que lo difícil no es entrenar el modelo, sino todo lo que lo rodea: que las versiones coincidan entre el entrenamiento y la producción, que el modelo sea accesible desde el clúster y que las pruebas midan de verdad lo que dicen medir. También que el data drift y el concept drift necesitan pruebas distintas, y que el retraso de etiquetas es el problema práctico más importante del monitoreo.
> **Dónde verlo:** es una reflexión. Los ejemplos concretos están en `RESUMEN_CORRECCIONES.md`.

**¿Qué mejorarían con más tiempo?**
- Usar PostgreSQL y un almacenamiento tipo S3 para MLflow, para que tenga alta disponibilidad.
- Un autoescalado con HorizontalPodAutoscaler.
- Un pipeline de CI/CD que ejecute las pruebas de drift y reconstruya la imagen en cada commit.
- Un job programado (CronJob de Kubernetes) que ejecute el monitoreo de drift cada semana.
- Probar otros modelos, como gradient boosting, para mejorar el F1.
> **Dónde verlo:** no está implementado (son mejoras futuras). Como punto de partida, las pruebas para CI/CD ya existen en `tests/test_drift.py` y en el exit code de `src/drift/data_drift.py:46`.

---

## Preguntas generales (defensa individual)

**¿Qué pasa si MLflow se cae mientras el servicio está funcionando?**
Los pods que ya están corriendo siguen respondiendo, porque el modelo está cargado en memoria. Lo que fallaría es arrancar pods nuevos: se quedarían en "no listos", reintentando, y no recibirían tráfico hasta que MLflow vuelva.
> **Dónde verlo:** el modelo queda guardado en memoria en `serve/app.py:13` (`state`) y `:22`. Los reintentos cada 5 segundos están en `serve/app.py:17` y `:24-28`, y el estado "no listo" en `/ready` (`serve/app.py:70-74`).

**¿Qué pasa si el modelo tarda en cargar al arrancar un pod?**
La carga se hace en segundo plano. Mientras tanto, `/health` responde que el proceso está vivo (así Kubernetes no lo reinicia) y `/ready` responde 503 (así no recibe tráfico). En el código original el modelo se cargaba antes de arrancar el servidor y Kubernetes podía matar el pod en bucle.
> **Dónde verlo:** el hilo de carga en segundo plano está en `serve/app.py:31-34` (`lifespan` y `threading.Thread`), y los endpoints en `serve/app.py:63` y `:70`. El error original está en `RESUMEN_CORRECCIONES.md`, punto 6.

**¿Qué pasa si envío datos con una columna que falta?**
La API responde con un error 422 que dice exactamente qué columnas faltan. También convierte los tipos según la firma del modelo registrada en MLflow: por ejemplo, si mandas un cargo mensual como número entero, lo convierte a decimal.
> **Dónde verlo:** la función `coerce` está en `serve/app.py:46-60` y el error 422 en la línea 52. La prueba con una fila incompleta es NB2, sección "Prueba local del servicio", celda [20], que imprime `fila incompleta -> 422`. La firma del modelo se registra en `src/train.py:99-101`.

**¿Para qué sirve el PVC?**
Es un volumen persistente. Si el pod de MLflow se reinicia, la base de datos de experimentos y los modelos no se pierden, porque están en el volumen y no dentro del contenedor.
> **Dónde verlo:** `k8s/mlflow-pvc.yaml` (2 Gi, `ReadWriteOnce`). Se monta en `k8s/mlflow-deployment.yaml:28` (`mountPath: /mlflow`) y `:42` (`claimName: mlflow-pvc`).

**¿Qué diferencia hay entre un Deployment, un ReplicaSet, un Pod y un Service?**
- El **Pod** es la unidad que ejecuta el contenedor.
- El **ReplicaSet** mantiene el número de pods deseado.
- El **Deployment** gestiona los ReplicaSets y permite actualizaciones graduales.
- El **Service** da una dirección estable y reparte el tráfico entre los pods listos.
> **Dónde verlo:** el Deployment está en `k8s/deployment.yaml` y el Service en `k8s/service.yaml`. Con `kubectl get deploy,rs,pods,svc` se ven los cuatro a la vez. Los nombres de los pods (`churn-service-68db694bf5-xxxxx`) incluyen el identificador de su ReplicaSet; se ve en `evidence/02_replicas_running.txt`.

**¿Por qué el Service es de tipo LoadBalancer?**
En Docker Desktop, un Service de tipo LoadBalancer se publica directamente en `localhost` (en el puerto 8000 para nuestro servicio y en el 5000 para MLflow). Así lo podemos usar desde el navegador y desde la UI sin `port-forward`, que además rompería el balanceo.
> **Dónde verlo:** `k8s/service.yaml:6-9` y `k8s/mlflow-service.yaml:6-9`. La detección de la URL es NB2, celda [25].

**¿Qué hace el `.dockerignore`?**
Evita que se envíen a Docker los datos, el entorno virtual y los notebooks al construir la imagen. La imagen queda más pequeña y no lleva datos que no necesita.
> **Dónde verlo:** el archivo `.dockerignore` en la raíz del proyecto, que genera NB2, celda [21].
