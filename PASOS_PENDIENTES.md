# Paso a paso para completar el proyecto

Sigue los pasos en orden. Cada paso dice **qué hacer** y **qué debes ver** para saber que salió bien. Si algo no sale como se describe, no sigas: revisa la sección "Problemas frecuentes" al final.

Todos los comandos son para **PowerShell** (botón Inicio > escribe "PowerShell").

---

## Paso 1. Instalar WSL2 (lo necesita Docker Desktop)

1. Abre PowerShell **como administrador** (clic derecho > "Ejecutar como administrador").
2. Ejecuta:
   ```powershell
   wsl --install
   ```
3. **Reinicia el PC** cuando termine.

**Qué debes ver:** después de reiniciar, `wsl --status` muestra "Versión predeterminada: 2".

> Si ya tenías WSL2, este paso no hace nada y puedes seguir.

---

## Paso 2. Instalar Docker Desktop

1. En PowerShell (normal) ejecuta:
   ```powershell
   winget install -e --id Docker.DockerDesktop
   ```
   (Alternativa: descargarlo de https://www.docker.com/products/docker-desktop/ e instalarlo.)
2. Abre **Docker Desktop** desde el menú Inicio, acepta los términos y espera a que abajo a la izquierda diga **"Engine running"** (en verde).
3. Ve a **Settings (engranaje) > Resources** y asigna **al menos 6 GB de memoria**. Pulsa "Apply & restart".

**Qué debes ver:** en una PowerShell nueva,
```powershell
docker info
```
responde sin error (muestra "Server Version: ...").

---

## Paso 3. Activar Kubernetes en Docker Desktop

1. Docker Desktop > **Settings > Kubernetes**.
2. Marca **"Enable Kubernetes"**.
3. Si te pregunta el tipo de clúster, elige **"Kubeadm"** (no "kind"). Con kubeadm el clúster ve directamente las imágenes que construyes con `docker build`, que es lo que necesita el notebook 2.
4. Pulsa **"Apply & restart"** y espera (2-5 minutos) a que abajo aparezca **"Kubernetes running"**.
5. En PowerShell:
   ```powershell
   kubectl config use-context docker-desktop
   ```
   ```powershell
   kubectl get nodes
   ```

**Qué debes ver:** un nodo llamado `docker-desktop` con STATUS `Ready`.

> Este era justamente el error de tu notebook original: kubectl no tenía contexto y buscaba un servidor en `localhost:8080`.

---

## Paso 4. Completar el entorno de Python

El entorno `.venv` ya está creado en la carpeta. Solo faltan Jupyter y Streamlit:

```powershell
cd D:\proydennis
```
```powershell
.\.venv\Scripts\python -m pip install jupyterlab streamlit
```

**Qué debes ver:** termina con "Successfully installed ...".

---

## Paso 5. Limpiar los restos de la prueba local

Durante mi verificación se generaron archivos de una ejecución **local** que no sirven para la entrega (el MLflow de prueba y las evidencias locales). Bórralos para que la ejecución en Kubernetes los genere de nuevo:

```powershell
cd D:\proydennis
```
```powershell
Remove-Item -Recurse -Force mlflow_local, evidence, verificacion_local, ARCHITECTURE.md
```

> `data/` puedes dejarla (el dataset ya está descargado y el split es siempre el mismo por la semilla fija).

---

## Paso 6. Abrir Jupyter en modo Kubernetes

El modo Kubernetes es el que viene por defecto. Solo asegúrate de no tener activado el modo local:

```powershell
cd D:\proydennis
```
```powershell
Remove-Item Env:MLOPS_MODO -ErrorAction SilentlyContinue
```
```powershell
.\.venv\Scripts\jupyter lab
```

Se abre el navegador con Jupyter. **No cierres esa ventana de PowerShell** mientras trabajas (si la cierras, Jupyter se apaga).

---

## Paso 7. Ejecutar el notebook 1 (`01_train_y_drift_corregido.ipynb`)

1. Ábrelo en Jupyter.
2. Arriba: **Kernel > Restart Kernel and Run All Cells**.
3. Tarda unos **10-15 minutos** la primera vez (descarga la imagen de MLflow y entrena 5 modelos con validación cruzada).

**Qué debes ver en cada sección:**

| Sección | Resultado esperado |
|---|---|
| 0. Setup | Todas las líneas `OK` (python, mlflow 2.14.3, docker, kubectl) y `Modo: k8s` |
| 2. MLflow | `MLflow OK en http://localhost:5000 (LoadBalancer)` |
| 3. Entrenamiento | 5 líneas `rf1_...` a `rf5_...` con su `cv_f1`, y `Alias production -> vX` |
| Verificación del registro | `Verificacion OK: Registry con multiples versiones, alias activo y modelo descargable por HTTP` |
| 4. Data drift | Calibración: falsas alarmas ≤ 5%. Lote verde `ESTADO: VERDE`, exit 0. Lote rojo `ESTADO: ROJO`, exit 1. pytest: `4 passed` |
| 5. Concept drift | Tabla de 12 lotes, `ALERTA DE REENTRENAMIENTO en lote 7` (aprox.) y la gráfica |
| 6. Resumen | `Contrato hacia el notebook 2: OK` |

4. Comprueba en una PowerShell aparte:
   ```powershell
   kubectl get pods -l app=mlflow
   ```
   Debe salir 1 pod `Running`.
5. Guarda el notebook (**Ctrl + S**) para que se queden los resultados.

---

## Paso 8. Revisar MLflow en el navegador (y hacer capturas)

Abre **http://localhost:5000** y haz estas capturas (las pide el enunciado en la defensa):

1. Experimento **telco-churn** con los 5 runs.
2. Ordena por la columna **cv_f1** (clic en el encabezado) de mayor a menor.
3. Marca los 5 runs > botón **Compare**: captura la tabla de métricas y el gráfico de coordenadas paralelas.
4. Pestaña **Models** > **telco-churn**: captura las versiones con el alias **production**.
5. Experimento **telco-churn-monitoring**: el run de concept drift con la métrica `f1_lote` por paso.

Guárdalas en una carpeta `capturas\` dentro de D:\proydennis.

---

## Paso 9. Ejecutar el notebook 2 (`02_deploy_y_demo_corregido.ipynb`)

1. Ábrelo en Jupyter (el notebook 1 puede seguir abierto).
2. **Kernel > Restart Kernel and Run All Cells**.
3. Tarda unos **5-10 minutos** (construye la imagen Docker y levanta los pods).

**Qué debes ver:**

| Sección | Resultado esperado |
|---|---|
| 0. Contrato | `Contrato OK: alias production -> vX` |
| 1. Prueba local del servicio | `Prueba local del servicio OK` |
| 2. Contenedor | `docker build` termina y se lista la imagen `churn-service:local` |
| 3. Despliegue | `Demo 1 OK: 3 replicas Running y Ready simultaneamente` |
| URL del Service | `LoadBalancer OK: http://localhost:8000` |
| 4. Balanceo | Conteo con 3 pods distintos y `Demo 2 OK` |
| 5. Autorreparación | Pod eliminado, pod nuevo, `fallidas: 0` (o muy pocas) y `Demo 3 OK` |
| 6. Escalado | Reparto con 5 réplicas y luego vuelta a 3: `Demo 4 OK` |
| 7. Streamlit | `Streamlit disponible en http://localhost:8501` |
| 8. Resumen | Todas las líneas con `[OK ]` |

4. Guarda el notebook (**Ctrl + S**).

---

## Paso 10. Probar la UI y hacer capturas de las demos

1. Abre **http://localhost:8501**, cambia algún valor y pulsa **Predecir**. Repite 3-4 veces: verás que cambia el **pod** que responde, y siempre la misma **version** y **run_id**. Haz captura.
2. Capturas de terminal (las 4 pruebas del enunciado). En PowerShell:
   ```powershell
   kubectl get pods -l app=churn-service -o wide
   ```
   ```powershell
   kubectl get deploy,svc
   ```
   Los registros completos de las demos ya quedan guardados automáticamente en `evidence\` (`02_replicas_running.txt`, `03_balanceo.txt`, `04_autorreparacion.txt`, `05_escalado.txt`).
3. Para la defensa en vivo, ten a mano estos comandos:
   ```powershell
   kubectl delete pod <nombre-de-un-pod>
   ```
   ```powershell
   kubectl get pods -l app=churn-service -w
   ```
   ```powershell
   kubectl scale deployment churn-service --replicas=5
   ```

---

## Paso 11. Completar la tabla de reparto en `ARCHITECTURE.md`

El notebook 2 genera `ARCHITECTURE.md` con la versión y el run reales. Ábrelo (con el Bloc de notas o VS Code) y al final reemplaza:

```
| (completar) | |
```

por una fila por integrante, por ejemplo:

```
| Ana Pérez | Dataset, entrenamiento y MLflow (src/train.py, k8s/mlflow-*.yaml) |
| Luis Gómez | Dockerfile, servicio FastAPI y despliegue en Kubernetes (serve/, k8s/deployment.yaml, k8s/service.yaml) |
| Marta Ruiz | Pruebas de data drift y concept drift (src/drift/, tests/), UI Streamlit (ui/) |
```

Si trabajas solo, pon una única fila con tu nombre y "Todos los componentes". Comprueba también que la versión y el `run_id` de la tabla "Modelo desplegado" coinciden con lo que muestra MLflow en Models > telco-churn.

---

## Paso 12. Repositorio Git (obligatorio)

1. Crea un archivo `.gitignore` en D:\proydennis con este contenido:
   ```
   .venv/
   mlflow_local/
   data/
   __pycache__/
   .ipynb_checkpoints/
   ```
2. En PowerShell:
   ```powershell
   cd D:\proydennis
   ```
   ```powershell
   git init
   ```
   ```powershell
   git add .
   ```
   ```powershell
   git commit -m "Proyecto MLOps: notebooks corregidos, servicio, k8s y drift"
   ```
3. Crea un repositorio vacío en GitHub y súbelo (GitHub te muestra los comandos `git remote add origin ...` y `git push -u origin main`).

> Si sois varios, **cada integrante debe hacer commits de su parte** desde su cuenta: el profesor revisa el historial contra la tabla de reparto.

---

## Paso 13. Preparar la entrega

Haz un `.zip` con:

- `01_train_y_drift_corregido.ipynb` y `02_deploy_y_demo_corregido.ipynb` **con los resultados guardados**.
- La carpeta `evidence\` completa.
- La carpeta `capturas\` (MLflow, Streamlit, kubectl).
- `ARCHITECTURE.md` y `RESUMEN_CORRECCIONES.md`.

Entrega el zip junto con el enlace al repositorio.

---

## Problemas frecuentes

| Síntoma | Solución |
|---|---|
| `kubectl ... localhost:8080 ... refused` | Kubernetes no está activo o falta el contexto: Paso 3 y `kubectl config use-context docker-desktop` |
| MLflow no responde en `localhost:5000` | El notebook usa `port-forward` automáticamente. Si reinicias el kernel, vuelve a ejecutar la celda de MLflow. Comprueba que nada más usa el puerto 5000 |
| `ErrImageNeverPull` en los pods | El clúster no ve la imagen local: Kubernetes está en modo "kind". Cámbialo a "Kubeadm" en Settings > Kubernetes (Paso 3) y vuelve a ejecutar el notebook 2 |
| Pods en `CrashLoopBackOff` u `OOMKilled` | `kubectl logs <pod>` para ver el error. Sube la memoria de Docker Desktop (Paso 2) |
| Los pods no pasan a Ready | Normal los primeros 20-40 s (descargan el modelo de MLflow). Si pasa de 3 min: `kubectl logs <pod>` |
| El balanceo muestra solo 2 pods | Vuelve a ejecutar esa celda: el reparto es aleatorio |
| `mlflow 2.x instalado, se requiere 2.14.3` | Estás usando otro Python. Abre Jupyter con `.\.venv\Scripts\jupyter lab` (Paso 6) |
| Quiero reentrenar desde cero | Antes de abrir Jupyter: `$env:MLOPS_FORCE_RETRAIN = "1"` |
