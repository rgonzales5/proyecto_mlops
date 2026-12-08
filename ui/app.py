import os
import requests
import streamlit as st

SERVICE_URL = os.getenv("SERVICE_URL", "http://localhost:8000")
st.set_page_config(page_title="Telco Churn", layout="centered")
st.title("Telco Churn Predictor")
st.caption(f"API: {SERVICE_URL} (Service de Kubernetes)")

tenure = st.slider("Tenure (meses)", 0, 72, 12)
monthly = st.number_input("MonthlyCharges", 0.0, 200.0, 70.0)
contract = st.selectbox("Contract", ["Month-to-month", "One year", "Two year"])
internet = st.selectbox("InternetService", ["DSL", "Fiber optic", "No"])
payment = st.selectbox("PaymentMethod", ["Electronic check", "Mailed check",
                       "Bank transfer (automatic)", "Credit card (automatic)"])

if st.button("Predecir"):
    payload = [{
        "gender": "Male", "SeniorCitizen": 0, "Partner": "No", "Dependents": "No",
        "tenure": tenure, "PhoneService": "Yes", "MultipleLines": "No",
        "InternetService": internet, "OnlineSecurity": "No", "OnlineBackup": "No",
        "DeviceProtection": "No", "TechSupport": "No", "StreamingTV": "No",
        "StreamingMovies": "No", "Contract": contract, "PaperlessBilling": "Yes",
        "PaymentMethod": payment, "MonthlyCharges": monthly,
        "TotalCharges": monthly * max(tenure, 1),
    }]
    try:
        r = requests.post(SERVICE_URL + "/predict", json=payload, timeout=10)
        r.raise_for_status()
        j = r.json()
        st.metric("Prediccion", "Abandona (churn)" if j["predictions"][0] == 1 else "Se queda")
        st.subheader("Trazabilidad de la respuesta")
        st.json({k: j[k] for k in ("pod", "model", "alias", "version", "run_id")})
    except Exception as e:
        st.error(f"No se pudo consultar la API: {e}")
