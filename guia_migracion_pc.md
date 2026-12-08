# Guía para llevar el proyecto a otra PC

Esta guía explica, paso a paso, cómo hacer correr el mismo proyecto en otra computadora con Windows. Cada paso dice **qué hacer** y **qué debes ver**. Los comandos son para **PowerShell**.

> **Nota sobre `.venv`:** en la carpeta no hay ningún archivo `.env`; lo que no se debe copiar es la carpeta **`.venv`** (el entorno de Python). Tiene rutas fijas de esta PC y no funciona en otra. En la PC nueva se vuelve a crear en el paso 5.

---

## Antes de empezar: qué se lleva y qué no

| Se copia (está en la carpeta) | No se copia (vive fuera de la carpeta o no sirve en otra PC) |
|---|---|
| Notebooks, `src/`, `serve/`, `k8s/`, `ui/`, `tests/` | **`.venv/`**: se recrea en la PC nueva |
| `data/` (dataset y lotes de drift) | **La imagen Docker** `churn-service:local`: está dentro de Docker, se reconstruye |
| `evidence/`, `ARCHITECTURE.md`, documentos `.md` y `.pptx` | **MLflow con sus runs y modelos**: están en el volumen del clúster de esta PC, se vuelven a entrenar |
| `requirements-notebook.txt` (versiones exactas) | `.ipynb_checkpoints/`, `.pytest_cache/`: no hacen falta |

**Importante:** en la PC nueva se vuelven a entrenar los 5 modelos. Como la semilla es fija (42), salen **las mismas métricas** (F1 0,63, versión 5 como `production`), pero el **`run_id` será distinto**. El notebook 2 regenera `ARCHITECTURE.md` con el nuevo `run_id`; usa ese en la defensa.

---

## Paso 1. Copiar la carpeta

1. Copia `D:\proydennis` a la PC nueva **excepto** `.venv`, `.ipynb_checkpoints` y `.pytest_cache` (por USB, un zip o Git).
2. Puedes ponerla en cualquier ruta. En esta guía se usa `D:\proydennis`; si usas otra, cámbiala en los comandos.

> Con Git: el `.gitignore` del paso 12 de `PASOS_PENDIENTES.md` ya excluye `.venv/` y `data/`. Si clonas desde Git, el notebook 1 vuelve a descargar el dataset solo.

**Qué debes ver:** en la PC nueva, la carpeta con los notebooks, `src`, `serve`, `k8s`, `ui`, `tests`, `data` y `requirements-notebook.txt`, y **sin** `.venv`.

---

## Paso 2. Instalar Python 3.12

Tiene que ser **Python 3.12**: es la versión con la que se entrenó el modelo y la que usa la imagen Docker (`python:3.12-slim`).

```powershell
winget install -e --id Python.Python.3.12
```

Cierra y abre PowerShell, y comprueba:
```powershell
py -3.12 --version
```

**Qué debes ver:** `Python 3.12.x`.

---

## Paso 3. Instalar WSL2 y Docker Desktop

1. PowerShell **como administrador**:
   ```powershell
   wsl --install
   ```
   Reinicia el PC.
2. Instala Docker Desktop:
   ```powershell
   winget install -e --id Docker.DockerDesktop
   ```
3. Abre **Docker Desktop**, acepta los términos y espera a **"Engine running"**.
4. **Settings > Resources**: asigna **al menos 6 GB** de memoria. "Apply & restart".

**Qué debes ver:**
```powershell
docker info
```
responde sin errores.

---

## Paso 4. Activar Kubernetes

1. Docker Desktop > **Settings > Kubernetes** > marca **Enable Kubernetes**.
2. Tipo de clúster: **Kubeadm** (no "kind"; con kind el clúster no ve la imagen que construyes).
3. "Apply & restart" y espera a **"Kubernetes running"** (2-5 min).
4. En PowerShell:
   ```powershell
   kubectl config use-context docker-desktop
   ```
   ```powershell
   kubectl get nodes
   ```

**Qué debes ver:** el nodo `docker-desktop` con `STATUS Ready`.

---

## Paso 5. Recrear el entorno `.venv`

```powershell
cd D:\proydennis
```
```powershell
py -3.12 -m venv .venv
```
```powershell
.\.venv\Scripts\python -m pip install --upgrade pip
```
```powershell
.\.venv\Scripts\python -m pip install -r requirements-notebook.txt
```

Tarda unos minutos (descarga ~1 GB).

**Qué debes ver:**
```powershell
.\.venv\Scripts\python -c "import mlflow, sklearn; print(mlflow.__version__, sklearn.__version__)"
```
responde `2.14.3 1.5.2`.

> Estas versiones exactas importan: `mlflow 2.14.3` necesita `setuptools` y `sqlalchemy<2.1`, y el modelo se debe entrenar con las mismas versiones que luego se instalan en la imagen Docker (el notebook 2 las copia en `serve/requirements.txt`).

---

## Paso 6. (Opcional) Limpiar los resultados de la PC anterior

Para que las evidencias y la documentación sean las de la PC nueva:

```powershell
Remove-Item -Recurse -Force evidence, ARCHITECTURE.md -ErrorAction SilentlyContinue
```

Los notebooks los vuelven a crear.

---

## Paso 7. Abrir Jupyter

```powershell
cd D:\proydennis
```
```powershell
Remove-Item Env:MLOPS_MODO -ErrorAction SilentlyContinue
```
```powershell
.\.venv\Scripts\jupyter lab
```

Deja esa ventana de PowerShell abierta.

---

## Paso 8. Ejecutar el notebook 1 (MLflow y entrenamiento)

Abre `01_train_y_drift_corregido.ipynb` > **Kernel > Restart Kernel and Run All Cells**. Tarda 10-15 minutos la primera vez (descarga la imagen de MLflow y entrena).

Esto **despliega MLflow en el clúster nuevo** (`k8s/mlflow-pvc.yaml`, `k8s/mlflow-deployment.yaml`, `k8s/mlflow-service.yaml`), **vuelve a entrenar y registrar** los 5 modelos y asigna el alias `production`.

**Qué debes ver:**
- Setup: todas las líneas `OK` y `Modo: k8s`.
- `MLflow OK en http://localhost:5000 (LoadBalancer)`.
- 5 versiones registradas y `Alias production -> v5`.
- Lote verde `VERDE` (exit 0), lote rojo `ROJO` (exit 1), pytest `4 passed`.
- `ALERTA DE REENTRENAMIENTO en lote 7` y `Contrato hacia el notebook 2: OK`.

Guarda con **Ctrl+S**.

---

## Paso 9. Ejecutar el notebook 2 (imagen Docker y Kubernetes)

Abre `02_deploy_y_demo_corregido.ipynb` > **Kernel > Restart Kernel and Run All Cells**. Tarda 5-10 minutos.

Esto **reconstruye la imagen** `churn-service:local` en la PC nueva, **despliega las 3 réplicas** (`k8s/deployment.yaml`, `k8s/service.yaml`), hace las demos y **regenera `ARCHITECTURE.md`** con el nuevo `run_id`.

**Qué debes ver:** `Demo 1 OK` a `Demo 4 OK`, `Streamlit disponible en http://localhost:8501` y en el resumen final todo con `[OK ]`.

Guarda con **Ctrl+S**.

---

## Paso 10. Verificar que todo funciona

```powershell
kubectl get pods
```
1 pod `mlflow` y 3 `churn-service`, todos `1/1 Running`.

```powershell
curl.exe http://localhost:8000/ready
```
Debe responder `"ready":true` con `"version":"5"` y el nuevo `run_id`.

En el navegador:
- **http://localhost:5000**: experimento `telco-churn` con 5 runs y, en **Models**, la v5 como `production`.
- **http://localhost:8501**: prueba los dos clientes de ejemplo (el que se va y el que se queda, en `DEMO_ARRANQUE.md`).

Revisa también que el `run_id` de `ARCHITECTURE.md` coincida con el de MLflow, y completa otra vez la tabla de reparto si se regeneró el archivo.

---

## Paso 11. Días siguientes

Al apagar y encender la PC nueva no hay que repetir nada de esto: sigue `DEMO_ARRANQUE.md` (abrir Docker Desktop, comprobar pods y relanzar Streamlit).

---

## Problemas frecuentes en la PC nueva

| Síntoma | Solución |
|---|---|
| `py -3.12` no existe | Instala Python 3.12 (paso 2). Con otra versión, las versiones fijadas pueden no instalarse |
| `kubectl ... localhost:8080 ... refused` | Kubernetes no está activo o falta `kubectl config use-context docker-desktop` (paso 4) |
| `mlflow X instalado, se requiere 2.14.3` | Abriste Jupyter con otro Python. Usa `.\.venv\Scripts\jupyter lab` (paso 7) |
| `ModuleNotFoundError: pkg_resources` o el servidor de MLflow no arranca | Reinstala con `requirements-notebook.txt` (incluye `setuptools` y `sqlalchemy` correctos) |
| Pods en `ErrImageNeverPull` | Kubernetes está en modo "kind": cámbialo a "Kubeadm" (paso 4) y vuelve a ejecutar el notebook 2 |
| El puerto 5000 o 8000 está ocupado | Cierra el programa que lo usa o reinicia la PC. El notebook 1 recurre a `port-forward` para MLflow si hace falta |
| El notebook 1 dice "Registro ya poblado" y no entrena | Ya había un MLflow con modelos en ese clúster; es correcto. Para reentrenar: `$env:MLOPS_FORCE_RETRAIN = "1"` antes de abrir Jupyter |
| `UnicodeDecodeError` en la celda del `docker build` | Ya está corregido en los notebooks; si aparece, la imagen igual se construye. Comprueba con `docker image ls churn-service:local` |
