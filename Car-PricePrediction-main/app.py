from pywebio.platform.flask import webio_view
from pywebio import STATIC_PATH
from pywebio.input import input, select, NUMBER, FLOAT
from pywebio.output import put_text, put_error
from flask import Flask, redirect, jsonify
import pickle
import numpy as np
from datetime import datetime
import os, sys, requests, json

# -------------------------------
# App / model setup
# -------------------------------
APP_PORT = int(os.environ.get("PORT", 8081))

BASE_DIR = os.path.dirname(os.path.abspath(__file__)) if '__file__' in globals() else os.getcwd()
MODEL_PATH = os.path.join(BASE_DIR, 'regression_rf.pkl')

# Load model
model = None
try:
    with open(MODEL_PATH, 'rb') as f:
        model = pickle.load(f)
except Exception as e:
    print(f"[ERROR] Failed to load model at {MODEL_PATH}: {e}", file=sys.stderr)

app = Flask(__name__, static_folder=STATIC_PATH if hasattr(__import__('pywebio'), 'STATIC_PATH') else None)

# -------------------------------
# Splunk HEC Configuration
# -------------------------------
SPLUNK_HEC_URL = os.environ.get("SPLUNK_HEC_URL", "http://splunk-service.default.svc.cluster.local:8088/services/collector")
SPLUNK_HEC_TOKEN = os.environ.get("SPLUNK_HEC_TOKEN", "d1eeb379-3e61-4859-aa95-2a0e8a7b3ca8")   # <-- UPDATE TOKEN HERE
SPLUNK_INDEX = os.environ.get("SPLUNK_INDEX", "main")

def send_to_splunk(event_data):
    """Send structured data to Splunk via HEC with debug & retry."""
    url = SPLUNK_HEC_URL
    token = SPLUNK_HEC_TOKEN

    headers = {
        "Authorization": f"Splunk {token}",
        "Content-Type": "application/json"
    }
    payload = {
        "event": event_data,
        "sourcetype": "_json",
        "index": SPLUNK_INDEX
    }

    for attempt in (1, 2):
        try:
            resp = requests.post(url, headers=headers, data=json.dumps(payload), timeout=5)
            print(f"[Splunk] attempt={attempt} status={resp.status_code}", file=sys.stderr)

            if resp.status_code != 200:
                print(f"[Splunk] body={resp.text}", file=sys.stderr)
            else:
                print(f"[Splunk] success: {resp.text}", file=sys.stderr)
                return True
        except Exception as e:
            print(f"[Splunk] attempt={attempt} exception={e}", file=sys.stderr)

    print("[Splunk] all attempts failed", file=sys.stderr)
    return False


# -------------------------------
# Routes
# -------------------------------
@app.route('/')
def index():
    return redirect('/tool')

@app.route('/health')
def health():
    return jsonify(status='ok', model_loaded=bool(model)), 200


# -------------------------------
# Prediction Logic
# -------------------------------
def predict():
    if model is None:
        put_error("Model not loaded. Check server logs for details.")
        return

    Year_input = input("Enter the Model Year (e.g. 2015):", type=NUMBER)
    try:
        Year_input = int(Year_input)
    except:
        put_error("Year must be an integer.")
        return

    current_year = datetime.now().year
    Year = current_year - Year_input
    if Year < 0:
        put_error("Model year cannot be in future.")
        return

    Present_Price = input("Enter Present Price (in LAKHS):", type=FLOAT)
    try:
        Present_Price = float(Present_Price)
        if Present_Price < 0: raise ValueError
    except:
        put_error("Present Price must be non-negative.")
        return

    Kms_Driven = input("Enter KMS Driven:", type=FLOAT)
    try:
        Kms_Driven = float(Kms_Driven)
        if Kms_Driven < 0: raise ValueError
    except:
        put_error("Kms Driven must be non-negative.")
        return

    Kms_Driven2 = 0.0 if Kms_Driven <= 0 else float(np.log(Kms_Driven))

    Owner = input("Enter number of previous owners:", type=NUMBER)
    try:
        Owner = int(Owner)
        if Owner < 0: raise ValueError
    except:
        put_error("Owner must be a non-negative integer.")
        return

    Fuel_Type = select('Fuel Type', ['Petrol', 'Diesel', 'CNG'])
    Fuel_Type_val = 239 if Fuel_Type == 'Petrol' else (60 if Fuel_Type == 'Diesel' else 2)

    Seller_Type = select('Seller Type', ['Dealer', 'Individual'])
    Seller_Type_val = 106 if Seller_Type == 'Individual' else 195

    Transmission = select('Transmission Type', ['Manual Car', 'Automatic Car'])
    Transmission_val = 261 if Transmission == 'Manual Car' else 40

    features = [[Present_Price, Kms_Driven2, Fuel_Type_val, Seller_Type_val, Transmission_val, Owner, Year]]

    try:
        prediction = model.predict(features)
        output = round(float(prediction[0]), 2)
    except Exception as e:
        put_error(f"Prediction failed: {e}")
        return

    result_msg = (
        "Sorry, the model predicts a negative price."
        if output < 0 else
        f"Estimated selling price: {output} Lakhs"
    )

    put_text(result_msg)

    # -------------------------------
    # Send log to Splunk
    # -------------------------------
    event = {
        "timestamp": datetime.now().isoformat(),
        "inputs": {
            "Year": Year_input,
            "Present_Price": Present_Price,
            "Kms_Driven": Kms_Driven,
            "Owner": Owner,
            "Fuel_Type": Fuel_Type,
            "Seller_Type": Seller_Type,
            "Transmission": Transmission
        },
        "prediction": output,
        "message": result_msg
    }

    send_to_splunk(event)


# Register PyWebIO view
app.add_url_rule('/tool', 'webio_view', webio_view(predict),
                 methods=['GET', 'POST', 'OPTIONS'])

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=APP_PORT)
