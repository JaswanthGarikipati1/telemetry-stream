from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse
from sklearn.linear_model import LinearRegression
import pandas as pd
import json

app = FastAPI()

# --- 1. THE MACHINE LEARNING BRAIN ---
# Train a quick model on startup. In the real world, you would load a .pkl file here.
print("Training ML Model...")
training_data = pd.DataFrame({
    'RPM': [800, 1500, 2500, 3500, 5000],
    'Throttle': [0, 15, 30, 50, 80],
    'Expected_Load': [20.0, 35.5, 50.2, 75.0, 95.5] # Target variable
})
X_train = training_data[['RPM', 'Throttle']]
y_train = training_data['Expected_Load']

model = LinearRegression()
model.fit(X_train, y_train)
print("ML Model Ready!")
# -------------------------------------

html = """
<!DOCTYPE html>
<html>
    <head>
        <title>Nissan Altima Digital Twin</title>
        <style>
            body { background-color: #0d1117; color: #58a6ff; font-family: 'Courier New', monospace; padding: 40px; }
            .grid { display: grid; grid-template-columns: 1fr 1fr; gap: 20px; max-width: 800px; }
            .card { background-color: #161b22; padding: 20px; border-radius: 8px; border: 1px solid #30363d; }
            .metric-title { font-size: 14px; color: #8b949e; text-transform: uppercase; margin-bottom: 5px; }
            .metric-value { font-size: 32px; font-weight: bold; color: #7ee787; }
            .ml-value { color: #ff7b72; } /* Make ML predictions pop with a different color */
        </style>
    </head>
    <body>
        <h2>Live Telemetry & Intelligence Dashboard</h2>
        <div class="grid">
            <div class="card"><div class="metric-title">Engine RPM</div><div class="metric-value" id="rpm">--</div></div>
            <div class="card"><div class="metric-title">Speed (MPH)</div><div class="metric-value" id="speed">--</div></div>
            <div class="card"><div class="metric-title">Throttle Position</div><div class="metric-value" id="throttle">--</div></div>
            <div class="card"><div class="metric-title">Live Fuel Economy</div><div class="metric-value" id="mpg">--</div></div>
            <div class="card"><div class="metric-title">Predicted Engine Load (ML)</div><div class="metric-value ml-value" id="ml-load">--</div></div>
        </div>
        
        <script>
            function connect() {
                var ws = new WebSocket("ws://localhost:8000/ws");
                ws.onmessage = function(event) {
                    var data = JSON.parse(event.data);
                    document.getElementById('rpm').innerText = data.rpm.toFixed(0);
                    document.getElementById('speed').innerText = data.speed.toFixed(1);
                    document.getElementById('throttle').innerText = data.throttle.toFixed(1) + "%";
                    document.getElementById('mpg').innerText = data.calculated_mpg.toFixed(2) + " MPG";
                    document.getElementById('ml-load').innerText = data.predicted_load.toFixed(1) + "%";
                };
                ws.onclose = function(e) {
                    setTimeout(function() { connect(); }, 1000);
                };
            }
            connect();
        </script>
    </body>
</html>
"""

connected_clients = []

@app.get("/")
async def get():
    return HTMLResponse(html)

@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await websocket.accept()
    connected_clients.append(websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        connected_clients.remove(websocket)

@app.post("/ingest")
async def ingest_data(payload: dict):
    
    # 1. THE PHYSICS MATH: Calculate MPG from Speed and Mass Air Flow
    # Standard formula: MPG = (Speed * 7.107) / MAF
    if payload.get("maf", 0) > 0:
        calculated_mpg = (payload.get("speed", 0) * 7.107) / payload["maf"]
    else:
        calculated_mpg = 0.0
    payload["calculated_mpg"] = calculated_mpg

    # 2. THE ML PREDICTION: Predict load based on RPM and Throttle
    # We must format the data as a 2D array for scikit-learn
    current_features = pd.DataFrame({'RPM': [payload.get("rpm", 0)], 'Throttle': [payload.get("throttle", 0)]})
    predicted_load = model.predict(current_features)[0]
    payload["predicted_load"] = predicted_load

    # Broadcast enriched data to the dashboard
    dead_clients = []
    for client in connected_clients:
        try:
            await client.send_text(json.dumps(payload))
        except Exception:
            dead_clients.append(client)
            
    for dead in dead_clients:
        if dead in connected_clients:
            connected_clients.remove(dead)
            
    return {"status": "success"}