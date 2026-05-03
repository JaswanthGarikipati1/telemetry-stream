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
            .grid { display: grid; grid-template-columns: 1fr 1fr; gap: 20px; max-width: 800px; margin-bottom: 40px; }
            .card { background-color: #161b22; padding: 20px; border-radius: 8px; border: 1px solid #30363d; }
            .metric-title { font-size: 14px; color: #8b949e; text-transform: uppercase; margin-bottom: 5px; }
            .metric-value { font-size: 32px; font-weight: bold; color: #7ee787; }
            .ml-value { color: #ff7b72; }
            
            /* Styles for the dynamic list */
            .dynamic-section { border-top: 1px solid #30363d; padding-top: 20px; }
            .dynamic-item { margin-bottom: 8px; font-size: 14px; color: #c9d1d9; }
            .dynamic-key { color: #d2a8ff; font-weight: bold; }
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

        <div class="dynamic-section">
            <h3 style="color: #8b949e;">ALL DETECTED SENSORS</h3>
            <div id="dynamic-data-container">Waiting for CSV stream...</div>
        </div>
        
        <script>
            function connect() {
                var ws = new WebSocket("ws://localhost:8000/ws");
                ws.onmessage = function(event) {
                    var payload = JSON.parse(event.data);
                    var core = payload._core_metrics;
                    
                    // 1. Update the required ML dashboard cards
                    document.getElementById('rpm').innerText = core.rpm.toFixed(0);
                    document.getElementById('speed').innerText = core.speed.toFixed(1);
                    document.getElementById('throttle').innerText = core.throttle.toFixed(1) + "%";
                    document.getElementById('mpg').innerText = core.mpg.toFixed(2) + " MPG";
                    document.getElementById('ml-load').innerText = core.predicted_load.toFixed(1) + "%";

                    // 2. Dynamically render every other column from the CSV
                    var dynamicHtml = "";
                    for (var key in payload) {
                        // Skip our special core metrics package
                        if (key !== "_core_metrics") {
                            var value = payload[key];
                            // Format numbers nicely, leave text alone
                            if (typeof value === 'number') value = value.toFixed(2); 
                            dynamicHtml += "<div class='dynamic-item'><span class='dynamic-key'>" + key + ":</span> " + value + "</div>";
                        }
                    }
                    document.getElementById('dynamic-data-container').innerHTML = dynamicHtml;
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
    
    # 1. FUZZY SEARCH FOR CORE METRICS
    # We hunt through the dynamic dictionary looking for keywords, no matter what the CSV named them
    rpm = next((v for k, v in payload.items() if 'RPM' in k), 0.0)
    speed = next((v for k, v in payload.items() if 'SPEED' in k), 0.0)
    throttle = next((v for k, v in payload.items() if 'THROTTLE' in k), 0.0)
    maf = next((v for k, v in payload.items() if 'MAF' in k or 'MASS' in k), 0.0)

    # 2. PHYSICS & ML
    calculated_mpg = (speed * 7.107) / maf if maf > 0 else 0.0
    
    current_features = pd.DataFrame({'RPM': [rpm], 'Throttle': [throttle]})
    predicted_load = model.predict(current_features)[0]

    # 3. PACKAGE THE ENRICHED PAYLOAD
    # We add our standardized metrics to the payload, keeping all the raw dynamic data intact
    payload["_core_metrics"] = {
        "rpm": rpm,
        "speed": speed,
        "throttle": throttle,
        "mpg": calculated_mpg,
        "predicted_load": predicted_load
    }

    # Broadcast to the dashboard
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