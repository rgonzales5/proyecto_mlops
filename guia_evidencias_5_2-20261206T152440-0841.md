# Guía para las 4 demostraciones del punto 5.2 y sus evidencias

El punto 5.2 del enunciado exige estas cuatro pruebas, **documentadas con evidencia (capturas o registro de terminal)**, y pueden pedirlas en vivo en la defensa:

| # | Demostración que pide el enunciado | Dónde está en el código (lo principal) | Evidencia que vas a generar |
|---|---|---|---|
| 1 | Las 3 o más réplicas están en estado **Running** simultáneamente | `k8s/deployment.yaml:7` (`replicas: 3`) | `1_replicas_running.txt` + captura |
| 2 | **Balanceo:** peticiones sucesivas al Service son atendidas por **pods distintos** (nombre del pod en la respuesta) | `k8s/service.yaml:6-9` (Service) y `serve/app.py:11` (`POD = HOSTNAME`) | `2_balanceo.txt` + captura |
| 3 | **Autorreparación:** al eliminar un pod, Kubernetes crea uno nuevo y **el servicio no deja de responder** | `k8s/deployment.yaml:27-38` (probes y `preStop`) y `serve/app.py:69-74` (`/ready`) | `3_autorreparacion.txt`, `3_trafico_durante_borrado.txt` + 2 capturas |
| 4 | **Escalado:** cambiar el número de réplicas y mostrar el efecto | `k8s/deployment.yaml:7-12` (réplicas, `RollingUpdate`, selector) | `4_escalado.txt` + captura |

Debajo de cada demostración, el apartado **"Dónde está en el código"** detalla cada archivo y línea. Los `.yaml`, `serve/app.py` y `ui/app.py` los genera el notebook 2 (`02_deploy_y_demo_corregido.ipynb`, abreviado **NB2**). Las celdas se indican con su sección y el número `[n]` que muestra Jupyter a la izquierda en tu notebook guardado. Para ir a una línea en VS Code: **Ctrl+G**.

Todo se guarda en una carpeta nueva: **`D:\proydennis\evidencias_5_2\`**.

> El notebook 2 ya generó estas pruebas de forma automática en `evidence\` (`02_replicas_running.txt`, `03_balanceo.txt`, `04_autorreparacion.txt`, `05_escalado.txt`). Esta guía sirve para **repetirlas a mano desde la terminal**, como te las pueden pedir en la defensa, y para tener capturas. Entrega ambas.

Todos los comandos se probaron contra tu clúster y son para **PowerShell**.

---

## Paso 0. Preparación (una sola vez)

1. Abre **Docker Desktop** y espera a **"Engine running"** y **"Kubernetes running"**.
2. Abre **PowerShell** y ejecuta:
   ```powershell
   cd D:\proydennis
   ```
   ```powershell
   New-Item -ItemType Directory -Force evidencias_5_2
   ```
   ```powershell
   kubectl config use-context docker-desktop
   ```
3. Comprueba que la API responde:
   ```powershell
   curl.exe http://localhost:8000/ready
   ```
   **Qué debes ver:** `"ready":true` y `"version":"5"`. Si no, sigue los pasos 2 y 3 de `DEMO_ARRANQUE.md`.

### Cómo se guarda el registro de terminal

Cada demostración empieza con `Start-Transcript` y termina con `Stop-Transcript`. Todo lo que escribas y lo que responda la terminal entre ambos comandos queda guardado en un `.txt`, con fecha y hora. Ese archivo es tu **registro de terminal** como evidencia.

### Cómo hacer las capturas

Pulsa **Windows + Shift + S**, selecciona la ventana de PowerShell y guarda la imagen (en Recortes: **Ctrl+S**) dentro de `D:\proydennis\evidencias_5_2\` con el nombre que indica cada paso. Antes de capturar, haz la ventana grande para que se lean bien los nombres de los pods.

---

## Demostración 1. Tres réplicas Running a la vez

```powershell
Start-Transcript -Path evidencias_5_2\1_replicas_running.txt
```
```powershell
kubectl get deployment churn-service
```
```powershell
kubectl get pods -l app=churn-service -o wide
```
```powershell
kubectl get svc churn-service
```
```powershell
Stop-Transcript
```

**Qué debes ver:**
- En el Deployment: `READY 3/3`, `AVAILABLE 3`.
- **3 pods** `churn-service-...` con `READY 1/1` y `STATUS Running`, todos en el nodo `docker-desktop`. La columna `AGE` muestra que conviven a la vez.
- El Service `churn-service` de tipo `LoadBalancer`, `EXTERNAL-IP localhost`, puerto `8000`.

**Captura:** la ventana con los tres comandos → `1_replicas_running.png`.

**Qué decir:** "El Deployment pide 3 réplicas (`k8s/deployment.yaml`, `replicas: 3`) y las 3 están Running y listas al mismo tiempo."

### Dónde está en el código

| Qué | Archivo y parte |
|---|---|
| Número de réplicas deseado | `k8s/deployment.yaml:7` → `replicas: 3` |
| Etiqueta que agrupa los pods (`-l app=churn-service`) | `k8s/deployment.yaml:11-12` (`selector.matchLabels`) y `:15` (`labels` de la plantilla del pod) |
| Imagen que ejecuta cada réplica | `k8s/deployment.yaml:20` → `image: churn-service:local` · se construye con `serve/Dockerfile` |
| Cuándo un pod cuenta como listo (`READY 1/1`) | `k8s/deployment.yaml:27-30` → `readinessProbe` en `/ready` · endpoint en `serve/app.py:69-74` |
| Service con `EXTERNAL-IP localhost` y puerto 8000 | `k8s/service.yaml:6-9` (`type: LoadBalancer`, `port: 8000`) |
| Dónde se aplica y se espera a las 3 réplicas | NB2, sección **"3. Despliegue en Kubernetes"**, celda [24]: `kubectl apply`, `rollout status` y la función `wait_pods(3)` |
| Evidencia automática ya generada | `evidence/02_replicas_running.txt` |

---

## Demostración 2. Balanceo de carga entre pods

Cada respuesta de la API incluye el nombre del pod que la atendió. Se envían 30 peticiones de predicción al Service, cada una por una conexión nueva (`-DisableKeepAlive`), porque Kubernetes reparte **conexiones**.

```powershell
Start-Transcript -Path evidencias_5_2\2_balanceo.txt
```

Prepara un cliente de ejemplo:
```powershell
$body = '[{"gender":"Male","SeniorCitizen":0,"Partner":"No","Dependents":"No","tenure":2,"PhoneService":"Yes","MultipleLines":"No","InternetService":"Fiber optic","OnlineSecurity":"No","OnlineBackup":"No","DeviceProtection":"No","TechSupport":"No","StreamingTV":"No","StreamingMovies":"No","Contract":"Month-to-month","PaperlessBilling":"Yes","PaymentMethod":"Electronic check","MonthlyCharges":95,"TotalCharges":190}]'
```

Envía 30 peticiones y muestra qué pod respondió cada una:
```powershell
$pods = 1..30 | ForEach-Object { $j = Invoke-RestMethod http://localhost:8000/predict -Method Post -Body $body -ContentType "application/json" -DisableKeepAlive; "peticion {0}: pod={1} prediccion={2} version={3}" -f $_, $j.pod, ($j.predictions -join ','), $j.version | Write-Host; $j.pod }
```

Resumen de cuántas atendió cada pod:
```powershell
$pods | Group-Object | Select-Object Count, Name | Format-Table -AutoSize
```
```powershell
Stop-Transcript
```

**Qué debes ver:**
- 30 líneas `peticion N: pod=churn-service-... prediccion=1 version=5`, con **nombres de pod que van cambiando**.
- En el resumen, **3 pods distintos** con su número de peticiones (por ejemplo 13 / 9 / 8). No sale exactamente 10 cada uno porque el reparto es aleatorio por conexión. Si solo salen 2 pods, repite el comando de las 30 peticiones.
- La `version` es siempre `5`: todos los pods sirven el mismo modelo.

**Captura:** el final de la lista y la tabla resumen → `2_balanceo.png`.

**Captura opcional (UI):** abre **http://localhost:8501** (Streamlit; si no está corriendo, mira el paso 5 de `DEMO_ARRANQUE.md`), pulsa **Predecir** varias veces y captura dos respuestas con `pod` distinto → `2_balanceo_streamlit_1.png` y `2_balanceo_streamlit_2.png`.

**Qué decir:** "Las peticiones entran por un único Service y Kubernetes las reparte entre las 3 réplicas; lo demuestra el nombre del pod que devuelve cada respuesta."

### Dónde está en el código

| Qué | Archivo y parte |
|---|---|
| Punto de entrada único que reparte el tráfico | `k8s/service.yaml:6-9` → `type: LoadBalancer`, `port: 8000` · `:7` → `selector: {app: churn-service}` (envía a todos los pods con esa etiqueta) |
| El pod que atiende pone su nombre en la respuesta | `serve/app.py:11` → `POD = os.getenv("HOSTNAME")` (Kubernetes pone el nombre del pod en `HOSTNAME`) |
| Campos `pod`, `version` y `run_id` de cada respuesta | `serve/app.py:40-43` → función `info()` |
| Endpoint de predicción que usas en la demo | `serve/app.py:77-86` → `@app.post("/predict")` |
| Endpoint `/health` (también devuelve el pod) | `serve/app.py:62-66` |
| Prueba automática con 30 peticiones y conexión nueva por petición | NB2, sección **"4. Demo 2: balanceo de carga"**, celda [26] (`headers={"Connection": "close"}` y `assert len(counter) >= 2`) |
| Detección de la URL del Service sin `port-forward` | NB2, sección **"URL del Service"**, celda [25] |
| La UI muestra el pod que respondió | `ui/app.py:28` (llama al Service) y `ui/app.py:33` (muestra `pod`, `version`, `run_id`) |
| Evidencia automática ya generada | `evidence/03_balanceo.txt` |

---

## Demostración 3. Autorreparación sin que el servicio deje de responder

Necesitas **dos ventanas de PowerShell**: la **A** envía tráfico sin parar y la **B** borra un pod.

### Ventana A: tráfico continuo (abrirla primero)

Abre una PowerShell nueva:
```powershell
cd D:\proydennis
```
```powershell
Start-Transcript -Path evidencias_5_2\3_trafico_durante_borrado.txt
```
```powershell
while ($true) { try { $j = Invoke-RestMethod http://localhost:8000/health -DisableKeepAlive -TimeoutSec 3; "{0}  OK     {1}" -f (Get-Date -Format HH:mm:ss.fff), $j.pod } catch { "{0}  ERROR  {1}" -f (Get-Date -Format HH:mm:ss.fff), $_.Exception.Message }; Start-Sleep -Milliseconds 300 }
```

Verás una línea cada 0,3 segundos con la hora, `OK` y el pod que respondió. **Déjala corriendo.**

### Ventana B: borrar un pod

En la PowerShell original:
```powershell
Start-Transcript -Path evidencias_5_2\3_autorreparacion.txt
```
```powershell
kubectl get pods -l app=churn-service
```

Copia el nombre de **uno** de los pods (por ejemplo `churn-service-68db694bf5-bg9jz`) y bórralo:
```powershell
kubectl delete pod churn-service-68db694bf5-bg9jz
```

Inmediatamente, observa cómo Kubernetes lo reemplaza:
```powershell
kubectl get pods -l app=churn-service -w
```

**Qué debes ver en la ventana B:**
- El pod borrado pasa a `Terminating` y desaparece.
- Aparece un pod **nuevo** (con otro nombre y `AGE` de pocos segundos) que pasa por `ContainerCreating` → `Running 0/1` → `Running 1/1`. Tarda unos 20-30 segundos, porque descarga el modelo de MLflow.

Cuando el pod nuevo esté en `1/1 Running`, pulsa **Ctrl+C** para salir de la observación y ejecuta:
```powershell
kubectl get pods -l app=churn-service
```
```powershell
kubectl get replicaset -l app=churn-service
```
```powershell
Stop-Transcript
```

**Qué debes ver:** de nuevo **3 pods Running**, uno de ellos recién creado. El ReplicaSet muestra `DESIRED 3`, `CURRENT 3`, `READY 3`.

### Volver a la ventana A

Pulsa **Ctrl+C** para detener el tráfico y luego:
```powershell
Stop-Transcript
```

**Qué debes ver en la ventana A:** todas las líneas en `OK` (o, como mucho, alguna `ERROR` aislada), sin cortes en la hora. El pod borrado deja de aparecer y aparece el nuevo. Para contarlo:
```powershell
$t = Get-Content evidencias_5_2\3_trafico_durante_borrado.txt
```
```powershell
"OK: {0}   ERROR: {1}" -f ($t | Select-String "  OK  ").Count, ($t | Select-String "  ERROR  ").Count
```

**Capturas:**
- Ventana B con `Terminating` y el pod nuevo en `ContainerCreating`/`Running` → `3_autorreparacion_pods.png`.
- Ventana A durante el borrado, mostrando que sigue respondiendo `OK` → `3_autorreparacion_trafico.png`.

**Qué decir:** "Al borrar un pod, el ReplicaSet detecta que hay 2 en lugar de 3 y crea uno nuevo. Mientras tanto el Service solo envía tráfico a los pods listos, por eso el servicio no deja de responder. Lo ayuda el `preStop` de 5 segundos y la readiness probe en `/ready`, que no deja entrar tráfico al pod nuevo hasta que tiene el modelo cargado."

### Dónde está en el código

| Qué | Archivo y parte |
|---|---|
| Estado deseado que el ReplicaSet restaura | `k8s/deployment.yaml:7` → `replicas: 3` (el Deployment crea el ReplicaSet que repone el pod) |
| El pod nuevo no recibe tráfico hasta tener el modelo | `k8s/deployment.yaml:27-30` → `readinessProbe` en `/ready` · `serve/app.py:69-74` devuelve 503 mientras `state["model"]` está vacío |
| Carga del modelo en segundo plano al arrancar el pod nuevo | `serve/app.py:31-34` (`lifespan` lanza un hilo) y `serve/app.py:16-28` (función `load_model`, descarga `models:/telco-churn` por el alias `production`) |
| Kubernetes no reinicia el pod mientras carga | `k8s/deployment.yaml:31-35` → `livenessProbe` en `/health` · `serve/app.py:62-66` responde siempre que el proceso está vivo |
| El pod que se borra deja de recibir tráfico antes de apagarse | `k8s/deployment.yaml:36-38` → `preStop: sleep 5` · `:17` → `terminationGracePeriodSeconds: 20` |
| Prueba automática con tráfico continuo (hilo cada 0,2 s) | NB2, sección **"5. Demo 3: autorreparacion"**, celda [27] (función `trafico()`, `kubectl delete pod` y `assert ok / len(results) >= 0.95`) |
| Explicación ReplicaSet frente a Service | NB2, celda de texto **"Interpretacion"** después de la celda [27] |
| Evidencia automática ya generada | `evidence/04_autorreparacion.txt` (119 peticiones, 0 fallidas, 22,4 s) |

---

## Demostración 4. Escalado

```powershell
Start-Transcript -Path evidencias_5_2\4_escalado.txt
```

Estado inicial:
```powershell
kubectl get deployment churn-service
```

Escala a 5 réplicas y mira cómo aparecen:
```powershell
kubectl scale deployment churn-service --replicas=5
```
```powershell
kubectl get pods -l app=churn-service -w
```

Cuando los 5 estén en `1/1 Running` (unos 30 segundos), pulsa **Ctrl+C** y comprueba:
```powershell
kubectl get deployment churn-service
```
```powershell
kubectl get pods -l app=churn-service -o wide
```

Demuestra que los pods nuevos también atienden tráfico (50 peticiones):
```powershell
1..50 | ForEach-Object { (Invoke-RestMethod http://localhost:8000/health -DisableKeepAlive).pod } | Group-Object | Select-Object Count, Name | Format-Table -AutoSize
```

Vuelve a 3 réplicas:
```powershell
kubectl scale deployment churn-service --replicas=3
```
```powershell
kubectl get pods -l app=churn-service -w
```

Cuando queden 3 (los otros 2 pasan a `Terminating` y desaparecen), pulsa **Ctrl+C** y:
```powershell
kubectl get deployment churn-service
```
```powershell
Stop-Transcript
```

**Qué debes ver:**
- Deployment: `READY 3/3` → `READY 5/5` → `READY 3/3`.
- Con 5 réplicas, la tabla de 50 peticiones muestra **5 pods distintos** (o 4-5, el reparto es aleatorio).
- Al bajar a 3, dos pods pasan a `Terminating` y desaparecen.

**Captura:** la tabla con 5 pods distintos y el `READY 5/5` → `4_escalado.png`.

**Qué decir:** "Escalar es cambiar el número de réplicas deseado; Kubernetes crea o elimina pods y el Service los incluye en el reparto automáticamente, sin reiniciar nada."

### Dónde está en el código

| Qué | Archivo y parte |
|---|---|
| Número de réplicas que cambia `kubectl scale` | `k8s/deployment.yaml:7` → `replicas: 3` (es el valor de partida) |
| Cómo se crean y retiran pods sin cortar el servicio | `k8s/deployment.yaml:8-10` → `strategy: RollingUpdate` con `maxUnavailable: 0`, `maxSurge: 1` |
| Los pods nuevos entran al reparto solos | `k8s/service.yaml:7` → `selector: {app: churn-service}` (todo pod con esa etiqueta, `k8s/deployment.yaml:15`, entra al Service) · solo cuando están listos: `k8s/deployment.yaml:27-30` |
| Recursos que reserva cada réplica nueva | `k8s/deployment.yaml:39-41` (`requests` y `limits` de CPU y memoria) |
| Prueba automática 3 → 5 → 3 con 50 peticiones | NB2, sección **"6. Demo 4: escalado"**, celda [28] |
| Espera a exactamente N pods (sin contar los que terminan) | NB2, celda [24], función `wait_pods(n)` (`len(ready) == n and len(names) == n`) |
| Evidencia automática ya generada | `evidence/05_escalado.txt` |

---

## Paso final. Revisar la carpeta de evidencias

```powershell
Get-ChildItem evidencias_5_2
```

Deberías tener:

| Archivo | Demostración |
|---|---|
| `1_replicas_running.txt` y `.png` | 1. Réplicas Running |
| `2_balanceo.txt` y `.png` (+ capturas de Streamlit opcionales) | 2. Balanceo |
| `3_autorreparacion.txt`, `3_trafico_durante_borrado.txt`, `3_autorreparacion_pods.png`, `3_autorreparacion_trafico.png` | 3. Autorreparación |
| `4_escalado.txt` y `.png` | 4. Escalado |

Incluye la carpeta `evidencias_5_2\` **y** la carpeta `evidence\` (la del notebook 2) en el zip de entrega.

---

## Si algo falla

| Síntoma | Solución |
|---|---|
| `Invoke-RestMethod : No es posible conectar con el servidor remoto` | La API no responde. Mira `kubectl get pods` y los pasos 2 y 3 de `DEMO_ARRANQUE.md` |
| El balanceo muestra un solo pod | Asegúrate de usar `-DisableKeepAlive`. Si hay pods en `0/1`, espera a que estén listos |
| El pod nuevo se queda en `0/1` más de 3 minutos | MLflow no responde: `kubectl get pods -l app=mlflow`. Luego `kubectl rollout restart deployment/churn-service` |
| Pod en `ErrImageNeverPull` | El clúster no ve la imagen: Kubernetes debe estar en modo Kubeadm y la imagen `churn-service:local` construida (notebook 2) |
| Olvidaste el `Stop-Transcript` | El `.txt` se cierra al cerrar la ventana; puedes ejecutarlo después igualmente |
| `Start-Transcript` dice que ya hay una transcripción en curso | Ejecuta `Stop-Transcript` y vuelve a empezar la demostración |
