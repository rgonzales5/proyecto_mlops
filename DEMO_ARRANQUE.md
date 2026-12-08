# Cómo levantar todo para la demo (después de apagar el PC)

## Qué se conserva y qué hay que relanzar

Cuando apagas el PC, **casi todo se conserva**. Kubernetes guarda su estado y lo recrea al arrancar Docker Desktop.

| Componente | Después de reiniciar | Qué hacer |
|---|---|---|
| Imagen `churn-service:local` | Se conserva (está en Docker) | Nada |
| Deployments y Services (`mlflow`, `churn-service`) | Se conservan y Kubernetes vuelve a crear los pods solo | Esperar a que estén Running |
| Experimentos, runs y modelos de MLflow (v1 a v5, alias `production`) | Se conservan en el volumen `mlflow-pvc` | Nada |
| MLflow en `http://localhost:5000` | Vuelve solo (Service LoadBalancer) | Comprobar |
| API en `http://localhost:8000` | Vuelve sola (Service LoadBalancer) | Comprobar |
| **Streamlit** en `http://localhost:8501` | **No vuelve**: era un proceso lanzado desde el notebook | **Relanzarlo** (paso 5) |
| **Jupyter** | **No vuelve** | Abrirlo solo si quieres mostrar los notebooks (paso 6) |
| `port-forward` | Solo se usaba si fallaba el LoadBalancer | Solo si el paso 3 falla |

**No hace falta volver a ejecutar los notebooks.** Ya tienen guardados sus resultados.

---

## Paso 1. Abrir Docker Desktop

1. Abre **Docker Desktop** desde el menú Inicio.
2. Espera a que abajo a la izquierda aparezca **"Engine running"** y también **"Kubernetes running"**. Puede tardar 2-4 minutos.

---

## Paso 2. Comprobar Kubernetes y los pods

Abre **PowerShell** y ejecuta:

```powershell
cd D:\proydennis
```
```powershell
kubectl config use-context docker-desktop
```
```powershell
kubectl get pods
```

**Qué debes ver** (los nombres de los pods cambian):

```
NAME                             READY   STATUS    RESTARTS
mlflow-xxxxxxxxxx-xxxxx          1/1     Running   1
churn-service-xxxxxxxxx-xxxxx    1/1     Running   1
churn-service-xxxxxxxxx-xxxxx    1/1     Running   1
churn-service-xxxxxxxxx-xxxxx    1/1     Running   1
```

- 1 pod `mlflow` y **3 pods** `churn-service`, todos con `READY 1/1` y `Running`.
- Que aparezca `RESTARTS 1` o más es normal después de reiniciar el PC.
- Si los `churn-service` muestran `0/1` durante el primer minuto también es normal: están esperando a que MLflow arranque para descargar el modelo. Para verlos cambiar en vivo (sales con Ctrl+C):
  ```powershell
  kubectl get pods -w
  ```

**Si después de 3 minutos algún `churn-service` sigue en `0/1`**, reinícialos:
```powershell
kubectl rollout restart deployment/churn-service
```
```powershell
kubectl rollout status deployment/churn-service
```

**Si ves 5 pods de `churn-service`** (porque dejaste el escalado en 5), vuelve a 3:
```powershell
kubectl scale deployment churn-service --replicas=3
```

---

## Paso 3. Comprobar MLflow y la API

```powershell
kubectl get svc
```
Deben aparecer `mlflow` (puerto `5000`) y `churn-service` (puerto `8000`), los dos de tipo `LoadBalancer` con `EXTERNAL-IP` igual a `localhost`.

Comprueba que responden:
```powershell
curl.exe http://localhost:5000/health
```
Debe responder `OK`.

```powershell
curl.exe http://localhost:8000/ready
```
Debe responder algo como `{"ready":true,"pod":"churn-service-...","model":"telco-churn","alias":"production","version":"5","run_id":"995afbd5..."}`.

Abre también **http://localhost:5000** en el navegador: deben estar el experimento `telco-churn` con los 5 runs y, en **Models**, `telco-churn` con la v5 marcada como `production`.

**Solo si `localhost:5000` o `localhost:8000` no responden**, usa el plan B. Ábrelo en **otra ventana de PowerShell** y déjala abierta:
```powershell
kubectl port-forward svc/mlflow 5000:5000
```
Para la API no uses `port-forward`, porque se conecta a un solo pod y el balanceo dejaría de verse. Usa el NodePort del Service:
```powershell
kubectl get svc churn-service -o jsonpath="{.spec.ports[0].nodePort}"
```
La API queda en `http://localhost:<ese número>`.

---

## Paso 4. (Opcional) Comprobar el balanceo desde la terminal

Esto envía 10 peticiones y muestra qué pod responde cada una:

```powershell
1..10 | ForEach-Object { (Invoke-RestMethod http://localhost:8000/health -DisableKeepAlive).pod }
```
Deben aparecer nombres de pods distintos.

---

## Paso 5. Relanzar Streamlit

En una **ventana nueva de PowerShell**, que debe quedarse abierta durante toda la demo:

```powershell
cd D:\proydennis
```
```powershell
$env:SERVICE_URL = "http://localhost:8000"
```
```powershell
.\.venv\Scripts\python -m streamlit run ui/app.py --server.port=8501 --server.headless=true
```

**Qué debes ver:** `You can now view your Streamlit app in your browser` y `URL: http://localhost:8501`. Abre **http://localhost:8501** en el navegador. Debajo del título debe decir `API: http://localhost:8000 (Service de Kubernetes)`.

> Si en el paso 3 tuviste que usar el NodePort, cambia `http://localhost:8000` por `http://localhost:<NodePort>` en el segundo comando.

---

## Paso 6. (Opcional) Abrir Jupyter para mostrar los notebooks

Solo si el profesor quiere ver el código o los resultados. En otra ventana de PowerShell:

```powershell
cd D:\proydennis
```
```powershell
.\.venv\Scripts\jupyter lab
```

Abre los notebooks y **muéstralos sin volver a ejecutarlos**, porque los resultados ya están guardados. Si te piden ejecutar algo en vivo, el notebook 1 no vuelve a entrenar (detecta que el modelo ya existe), pero el notebook 2 tarda 5-10 minutos. Para la demo en vivo es mejor usar la terminal.

---

## Guion de la demo en vivo (unos 3 minutos)

Ten abiertas tres cosas: el navegador con Streamlit (`localhost:8501`), el navegador con MLflow (`localhost:5000`) y una PowerShell en `D:\proydennis`.

**1. Mostrar el clúster (20 s)**
```powershell
kubectl get pods -o wide
```
Qué decir: "Hay 3 réplicas del servicio de inferencia y 1 de MLflow, todas Running dentro de Kubernetes."

**2. Predicción del cliente que se va (30 s)**
En Streamlit introduce: Tenure **2**, MonthlyCharges **95**, Contract **Month-to-month**, InternetService **Fiber optic**, PaymentMethod **Electronic check**, y pulsa **Predecir**.
Resultado: **"Abandona (churn)"**.

**3. Predicción del cliente que se queda (30 s)**
Introduce: Tenure **60**, MonthlyCharges **25**, Contract **Two year**, InternetService **No**, PaymentMethod **Credit card (automatic)**, y pulsa **Predecir**.
Resultado: **"Se queda"**.

**4. Cambio de pod y trazabilidad (30 s)**
Pulsa **Predecir** 3 o 4 veces seguidas y señala el bloque "Trazabilidad de la respuesta".
Qué decir: "El `pod` cambia en cada petición porque el Service reparte la carga entre las 3 réplicas. La `version` 5 y el `run_id` no cambian, y coinciden con el modelo `production` de MLflow." Muéstralo en la pestaña de MLflow: **Models > telco-churn > Version 5**.

**5. Autorreparación (60 s)**
```powershell
kubectl get pods -l app=churn-service
```
Copia el nombre de uno de los pods y bórralo:
```powershell
kubectl delete pod <nombre-del-pod>
```
Enseguida:
```powershell
kubectl get pods -l app=churn-service -w
```
Mientras se ve un pod en `Terminating` y otro nuevo en `ContainerCreating` y luego `Running`, pulsa **Predecir** en Streamlit: sigue respondiendo. Sal del modo de observación con **Ctrl+C**.
Qué decir: "El ReplicaSet mantiene 3 réplicas y crea un pod nuevo. El Service solo envía tráfico a los pods listos, por eso el servicio no se interrumpe. En nuestra prueba automática, de 119 peticiones no falló ninguna."

**6. Escalado (opcional, 40 s)**
```powershell
kubectl scale deployment churn-service --replicas=5
```
```powershell
kubectl get pods -l app=churn-service
```
Pulsa Predecir varias veces: aparecen pods nuevos. Luego vuelve a 3:
```powershell
kubectl scale deployment churn-service --replicas=3
```

### Respaldo si algo falla en vivo
- Ten abiertas tus capturas de la carpeta `capturas\`.
- Los registros de las 4 pruebas están en `evidence\` (`02_replicas_running.txt`, `03_balanceo.txt`, `04_autorreparacion.txt`, `05_escalado.txt`).
- La gráfica de concept drift está en `evidence\concept_drift.png`.

---

## Al terminar

- Para Streamlit: **Ctrl+C** en su ventana de PowerShell.
- Puedes cerrar Docker Desktop. Todo queda guardado para la próxima vez.
- **No ejecutes** `kubectl delete` sobre los deployments ni sobre el PVC `mlflow-pvc`: borrarías MLflow y sus modelos.
