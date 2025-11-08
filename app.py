from flask import Flask, render_template, jsonify, request
from flask_cors import CORS
import serial
import serial.tools.list_ports
import joblib
import pandas as pd
import numpy as np
import sqlite3
import threading
import time
from datetime import datetime
import os

app = Flask(__name__)
CORS(app)

# ============ CONFIGURATION ============
SERIAL_PORT = 'COM6'  # Auto-detect
BAUD_RATE = 9600
DB_NAME = 'dairy_farm.db'

# ============ GLOBAL VARIABLES ============
arduino = None
control_mode = 'auto'  # 'auto' or 'manual'
current_data = {
    'temperature': 25.0,
    'humidity': 60.0,
    'thi': 72.0,
    'comfort': 'Comfortable',
    'mist': 0,
    'fan': 0,
    'heater': 0,
    'pred_temp': 25.0,
    'pred_hum': 60.0
}

manual_relay_states = {
    'mist': 0,
    'fan': 0,
    'heater': 0
}

# Breed-specific settings
selected_breed = None
breed_settings = {
    'temp_threshold_high': 34.0,  # Turn ON mist if temp > this
    'temp_threshold_low': 30.0,   # Turn ON heater if temp < this, Turn OFF fan if temp < this
    'humidity_threshold': 80.0,   # Turn ON fan if humidity > this
    'ideal_temp_min': 18.0,
    'ideal_temp_max': 38.0
}

connection_status = {
    'arduino': False,
    'models': False,
    'database': False
}

# Reading counter for predictions
reading_counter = 0
temp_history = []
hum_history = []

# ============ LOAD ML MODELS ============
temp_model = None
hum_model = None

try:
    if os.path.exists('rf_temp_model.pkl') and os.path.exists('rf_hum_model.pkl'):
        temp_model = joblib.load('rf_temp_model.pkl')
        hum_model = joblib.load('rf_hum_model.pkl')
        connection_status['models'] = True
        print("✓ ML Models loaded successfully")
    else:
        print("⚠ ML model files not found. Using fallback predictions.")
except Exception as e:
    print(f"⚠ Error loading models: {e}")

# ============ DATABASE SETUP ============
def init_db():
    try:
        conn = sqlite3.connect(DB_NAME)
        c = conn.cursor()
        
        c.execute('''CREATE TABLE IF NOT EXISTS sensor_readings
                     (id INTEGER PRIMARY KEY AUTOINCREMENT,
                      timestamp TEXT,
                      temperature REAL,
                      humidity REAL,
                      thi REAL,
                      comfort_status TEXT,
                      mist_state INTEGER,
                      fan_state INTEGER,
                      heater_state INTEGER)''')
        
        c.execute('''CREATE TABLE IF NOT EXISTS predictions
                     (id INTEGER PRIMARY KEY AUTOINCREMENT,
                      timestamp TEXT,
                      predicted_temp REAL,
                      predicted_humidity REAL)''')
        
        c.execute('''CREATE TABLE IF NOT EXISTS breed_compatibility
                     (id INTEGER PRIMARY KEY AUTOINCREMENT,
                      breed TEXT,
                      country_region TEXT,
                      ideal_temp_min REAL,
                      ideal_temp_max REAL,
                      avg_milk_production REAL,
                      climate_type TEXT,
                      animal_type TEXT)''')
        
        c.execute("SELECT COUNT(*) FROM breed_compatibility")
        if c.fetchone()[0] == 0:
            insert_default_breed_data(c)
        
        conn.commit()
        conn.close()
        connection_status['database'] = True
        print("✓ Database initialized")
    except Exception as e:
        print(f"✗ Database error: {e}")

def insert_default_breed_data(cursor):
    """Insert breed data from CSV file"""
    csv_file = 'indian_buffalo_breeds.csv'
    
    try:
        if os.path.exists(csv_file):
            import csv
            breeds_data = []
            
            print(f"📄 Loading breeds from {csv_file}...")
            
            with open(csv_file, 'r', encoding='utf-8-sig') as f:
                reader = csv.DictReader(f)
                columns = reader.fieldnames
                print(f"   Detected columns: {columns}")
                
                row_count = 0
                for row in reader:
                    try:
                        row_count += 1
                        temp_range = row['Ideal Temp Range'].replace('°C', '').strip()
                        temp_range = temp_range.replace('–', '-').replace('—', '-')
                        temp_parts = temp_range.split('-')
                        temp_min = float(temp_parts[0].strip())
                        temp_max = float(temp_parts[1].strip())
                        
                        prod_str = row['Avg Production (L/day)'].replace('L/day', '').strip()
                        prod_str = prod_str.replace('–', '-').replace('—', '-')
                        
                        if '-' in prod_str:
                            prod_parts = prod_str.split('-')
                            prod_min = float(prod_parts[0].strip())
                            prod_max = float(prod_parts[1].strip())
                            avg_prod = (prod_min + prod_max) / 2
                        else:
                            avg_prod = float(prod_str)
                        
                        breeds_data.append((
                            row['Breed'].strip(),
                            row['Country/Region'].strip(),
                            temp_min,
                            temp_max,
                            avg_prod,
                            row['Climate Type'].strip(),
                            row['Animal Type'].strip()
                        ))
                        
                        print(f"   ✓ Row {row_count}: {row['Breed']} ({temp_min}-{temp_max}°C, {avg_prod}L)")
                        
                    except Exception as e:
                        print(f"   ✗ Error parsing row {row_count}: {e}")
                        continue
            
            if breeds_data:
                cursor.executemany(
                    "INSERT INTO breed_compatibility (breed, country_region, ideal_temp_min, ideal_temp_max, avg_milk_production, climate_type, animal_type) VALUES (?, ?, ?, ?, ?, ?, ?)",
                    breeds_data
                )
                print(f"✓ Successfully loaded {len(breeds_data)} buffalo breeds from CSV file")
            else:
                raise ValueError("Empty CSV data")
        
        else:
            print(f"⚠ CSV file '{csv_file}' not found, using defaults")
            default_breeds = [
                ('Murrah', 'Haryana, Punjab', 18, 38, 12, 'Tropical', 'Buffalo'),
                ('Jaffarabadi', 'Gujarat', 20, 40, 12.5, 'Tropical', 'Buffalo'),
                ('Surti', 'Gujarat', 20, 38, 6.5, 'Tropical', 'Buffalo'),
                ('Mehsana', 'Gujarat', 18, 37, 10, 'Tropical', 'Buffalo'),
                ('Nagpuri', 'Maharashtra', 18, 40, 5, 'Semi-Arid', 'Buffalo'),
            ]
            cursor.executemany(
                "INSERT INTO breed_compatibility (breed, country_region, ideal_temp_min, ideal_temp_max, avg_milk_production, climate_type, animal_type) VALUES (?, ?, ?, ?, ?, ?, ?)",
                default_breeds
            )
            print("✓ Fallback breed data inserted")
    
    except Exception as e:
        print(f"✗ Error loading breed data: {e}")

# ============ ML PREDICTION ============
def predict_next_hour(temp_history, hum_history):
    """Predict next hour temperature and humidity"""
    if temp_model is None or hum_model is None:
        if len(temp_history) >= 3:
            return round(np.mean(temp_history[-3:]), 2), round(np.mean(hum_history[-3:]), 2)
        return temp_history[-1] if temp_history else 25.0, hum_history[-1] if hum_history else 60.0
    
    try:
        features = []
        for i in range(min(5, len(temp_history))):
            features.append(temp_history[-(i+1)])
            features.append(hum_history[-(i+1)])
        
        while len(features) < 10:
            features.append(temp_history[-1] if temp_history else 25.0)
            features.append(hum_history[-1] if hum_history else 60.0)
        
        features = np.array(features).reshape(1, -1)
        pred_temp = temp_model.predict(features)[0]
        pred_hum = hum_model.predict(features)[0]
        
        return round(pred_temp, 2), round(pred_hum, 2)
    except Exception as e:
        print(f"✗ Prediction error: {e}")
        return temp_history[-1] if temp_history else 25.0, hum_history[-1] if hum_history else 60.0

# ============ CALCULATIONS ============
def calculate_thi(temp, hum):
    """Calculate Temperature-Humidity Index"""
    thi = (1.8 * temp + 32) - ((0.55 - 0.0055 * hum) * (1.8 * temp - 26))
    return round(thi, 2)

def get_comfort_status(thi):
    """Determine comfort status based on THI"""
    if thi <= 72:
        return "Comfortable"
    elif thi <= 78:
        return "Mild Stress"
    elif thi <= 84:
        return "Moderate Stress"
    elif thi <= 89:
        return "Severe Stress"
    else:
        return "Critical"

def auto_control_relays(temp, hum):
    """
    CORRECTED auto control logic based on breed settings:
    - Relay 1 (Mist): Turn ON (1) if temp > temp_threshold_high
    - Relay 2 (Fan): Turn ON (1) if humidity > humidity_threshold OR if temp < temp_threshold_low (turn OFF)
    - Relay 3 (Heater): Turn ON (1) if temp < temp_threshold_low
    """
    mist = 0  # Default OFF
    fan = 0   # Default OFF
    heater = 0  # Default OFF
    
    # Relay 1: Mist ON if temperature too high
    if temp > breed_settings['temp_threshold_high']:
        mist = 1
    
    # Relay 2: Fan ON if humidity too high, OFF if temp too low
    if hum > breed_settings['humidity_threshold']:
        fan = 1
    elif temp < breed_settings['temp_threshold_low']:
        fan = 0  # Turn OFF fan when temp is low
    else:
        fan = 1  # Otherwise keep fan ON for circulation
    
    # Relay 3: Heater ON if temperature too low
    if temp < breed_settings['temp_threshold_low']:
        heater = 1
    
    return mist, fan, heater

# ============ SERIAL COMMUNICATION ============
def auto_detect_arduino():
    """Auto-detect Arduino COM port"""
    print("\n🔍 Scanning for Arduino...")
    ports = serial.tools.list_ports.comports()
    
    if not ports:
        print("⚠ No serial ports found!")
        return None
    
    print(f"Found {len(ports)} port(s):")
    for port in ports:
        print(f"  - {port.device}: {port.description}")
        if 'Arduino' in port.description or 'CH340' in port.description or 'USB' in port.description or 'Serial' in port.description:
            print(f"✓ Arduino detected on {port.device}")
            return port.device
    
    if ports:
        print(f"⚠ Using first available port: {ports[0].device}")
        return ports[0].device
    
    return None

def connect_arduino():
    """Connect to Arduino via serial"""
    global arduino, SERIAL_PORT
    
    if SERIAL_PORT is None:
        SERIAL_PORT = auto_detect_arduino()
    
    if SERIAL_PORT is None:
        print("⚠ Arduino not found. Running in simulation mode.")
        return False
    
    try:
        arduino = serial.Serial(SERIAL_PORT, BAUD_RATE, timeout=1)
        time.sleep(3)
        arduino.reset_input_buffer()
        arduino.reset_output_buffer()
        
        connection_status['arduino'] = True
        print(f"✓ Connected to Arduino on {SERIAL_PORT}")
        return True
    except Exception as e:
        print(f"⚠ Serial error: {e}")
        arduino = None
        connection_status['arduino'] = False
        return False

def send_relay_command(relay_num, state):
    """Send relay control command to Arduino"""
    global arduino
    try:
        if arduino and arduino.is_open:
            command = f"RELAY{relay_num}:{state}\n"
            arduino.write(command.encode())
            print(f"→ Arduino: {command.strip()}")
            time.sleep(0.05)
            return True
        return False
    except Exception as e:
        print(f"✗ Send error: {e}")
        return False

def read_from_arduino():
    """Continuously read sensor data and control relays"""
    global current_data, arduino, control_mode, manual_relay_states
    global reading_counter, temp_history, hum_history
    
    print("🔄 Arduino reading thread started")
    consecutive_failures = 0
    max_failures = 10
    
    while True:
        try:
            if arduino and arduino.is_open:
                if arduino.in_waiting > 0:
                    try:
                        line = arduino.readline().decode('utf-8', errors='ignore').strip()
                        
                        if line:
                            print(f"← Arduino: {line}")
                            
                            if line.startswith("DATA:"):
                                consecutive_failures = 0
                                data_str = line.replace("DATA:", "").strip()
                                data = data_str.split(",")
                                
                                if len(data) >= 2:
                                    try:
                                        temp = float(data[0])
                                        hum = float(data[1])
                                        
                                        if 0 <= temp <= 60 and 0 <= hum <= 100:
                                            thi = calculate_thi(temp, hum)
                                            comfort = get_comfort_status(thi)
                                            
                                            temp_history.append(temp)
                                            hum_history.append(hum)
                                            if len(temp_history) > 100:
                                                temp_history.pop(0)
                                                hum_history.pop(0)
                                            
                                            reading_counter += 1
                                            
                                            if reading_counter % 5 == 0 and len(temp_history) >= 5:
                                                pred_temp, pred_hum = predict_next_hour(temp_history, hum_history)
                                                current_data['pred_temp'] = pred_temp
                                                current_data['pred_hum'] = pred_hum
                                                print(f"🔮 Prediction #{reading_counter//5}: Temp={pred_temp}°C, Hum={pred_hum}%")
                                                
                                                try:
                                                    conn = sqlite3.connect(DB_NAME)
                                                    c = conn.cursor()
                                                    c.execute("INSERT INTO predictions (timestamp, predicted_temp, predicted_humidity) VALUES (?, ?, ?)",
                                                              (datetime.now().isoformat(), pred_temp, pred_hum))
                                                    conn.commit()
                                                    conn.close()
                                                except Exception as e:
                                                    print(f"⚠ DB prediction insert error: {e}")
                                            
                                            if control_mode == 'auto':
                                                mist, fan, heater = auto_control_relays(temp, hum)
                                                
                                                if current_data['mist'] != mist:
                                                    send_relay_command(1, mist)
                                                    current_data['mist'] = mist
                                                
                                                if current_data['fan'] != fan:
                                                    send_relay_command(2, fan)
                                                    current_data['fan'] = fan
                                                
                                                if current_data['heater'] != heater:
                                                    send_relay_command(3, heater)
                                                    current_data['heater'] = heater
                                            else:
                                                current_data['mist'] = manual_relay_states['mist']
                                                current_data['fan'] = manual_relay_states['fan']
                                                current_data['heater'] = manual_relay_states['heater']
                                            
                                            current_data.update({
                                                'temperature': temp,
                                                'humidity': hum,
                                                'thi': thi,
                                                'comfort': comfort
                                            })
                                            
                                            print(f"✓ Updated: T={temp}°C, H={hum}%, THI={thi}, {comfort} | Mist={current_data['mist']}, Fan={current_data['fan']}, Heater={current_data['heater']}")
                                            
                                            try:
                                                conn = sqlite3.connect(DB_NAME)
                                                c = conn.cursor()
                                                c.execute("""INSERT INTO sensor_readings 
                                                            (timestamp, temperature, humidity, thi, comfort_status, mist_state, fan_state, heater_state)
                                                            VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                                                          (datetime.now().isoformat(), temp, hum, thi, comfort, 
                                                           current_data['mist'], current_data['fan'], current_data['heater']))
                                                conn.commit()
                                                conn.close()
                                            except Exception as e:
                                                print(f"⚠ DB sensor insert error: {e}")
                                        
                                        else:
                                            print(f"⚠ Sensor values out of range: T={temp}, H={hum}")
                                    
                                    except ValueError as e:
                                        print(f"✗ Parse error: {e}")
                            
                            elif line.startswith("ERROR:"):
                                print(f"⚠ Arduino error: {line}")
                                consecutive_failures += 1
                    
                    except Exception as e:
                        print(f"✗ Read error: {e}")
                        consecutive_failures += 1
                
                if consecutive_failures >= max_failures:
                    print(f"⚠ Too many failures, attempting reconnect...")
                    arduino.close()
                    time.sleep(2)
                    connect_arduino()
                    consecutive_failures = 0
            
            else:
                if not connection_status['arduino']:
                    print("⚠ Arduino disconnected, attempting reconnect...")
                    connect_arduino()
                    time.sleep(5)
            
            time.sleep(0.1)
            
        except Exception as e:
            print(f"✗ Thread error: {e}")
            time.sleep(2)

# ============ FLASK ROUTES ============

@app.route('/')
def index():
    return render_template('dashboard.html')

@app.route('/api/status', methods=['GET'])
def get_status():
    return jsonify(connection_status)

@app.route('/api/current', methods=['GET'])
def get_current_data():
    return jsonify({
        'mode': control_mode,
        'data': current_data,
        'status': connection_status,
        'reading_count': reading_counter,
        'breed_settings': breed_settings,
        'selected_breed': selected_breed
    })

@app.route('/api/mode', methods=['POST'])
def set_control_mode():
    global control_mode
    data = request.json
    mode = data.get('mode', 'auto')
    
    if mode in ['auto', 'manual']:
        control_mode = mode
        print(f"✓ Control mode changed to: {mode.upper()}")
        return jsonify({'success': True, 'mode': control_mode})
    
    return jsonify({'success': False, 'error': 'Invalid mode'}), 400

@app.route('/api/relay', methods=['POST'])
def control_relay():
    global manual_relay_states
    
    if control_mode != 'manual':
        return jsonify({'success': False, 'error': 'Not in manual mode'}), 400
    
    data = request.json
    relay_name = data.get('relay')
    state = data.get('state', 0)
    
    relay_map = {'mist': 1, 'fan': 2, 'heater': 3}
    
    if relay_name in relay_map and state in [0, 1]:
        relay_num = relay_map[relay_name]
        manual_relay_states[relay_name] = state
        send_relay_command(relay_num, state)
        print(f"✓ Manual control: {relay_name.upper()} = {state}")
        return jsonify({'success': True, 'relay': relay_name, 'state': state})
    
    return jsonify({'success': False, 'error': 'Invalid parameters'}), 400

@app.route('/api/breeds', methods=['GET'])
def get_breeds():
    """Get list of all breeds"""
    try:
        conn = sqlite3.connect(DB_NAME)
        c = conn.cursor()
        c.execute("SELECT * FROM breed_compatibility ORDER BY breed")
        rows = c.fetchall()
        conn.close()
        
        breeds = []
        for row in rows:
            breeds.append({
                'id': row[0],
                'breed': row[1],
                'country': row[2],
                'temp_min': row[3],
                'temp_max': row[4],
                'milk_production': row[5],
                'climate': row[6],
                'animal_type': row[7]
            })
        
        return jsonify(breeds)
    except Exception as e:
        print(f"✗ Breeds error: {e}")
        return jsonify([])

@app.route('/api/breed/select', methods=['POST'])
def select_breed():
    """Select a breed and update relay thresholds"""
    global selected_breed, breed_settings
    
    data = request.json
    breed_name = data.get('breed')
    
    try:
        conn = sqlite3.connect(DB_NAME)
        c = conn.cursor()
        c.execute("SELECT * FROM breed_compatibility WHERE breed = ?", (breed_name,))
        row = c.fetchone()
        conn.close()
        
        if row:
            selected_breed = breed_name
            temp_min = row[3]
            temp_max = row[4]
            
            # Calculate thresholds based on breed's ideal temperature range
            # High threshold: Use max temp as threshold for mist activation
            # Low threshold: Use min temp as threshold for heater activation
            breed_settings['ideal_temp_min'] = temp_min
            breed_settings['ideal_temp_max'] = temp_max
            breed_settings['temp_threshold_high'] = temp_max - 2  # Mist ON threshold
            breed_settings['temp_threshold_low'] = temp_min + 2   # Heater ON threshold
            breed_settings['humidity_threshold'] = 75.0  # Standard threshold
            
            print(f"✓ Breed selected: {breed_name}")
            print(f"  Thresholds - High: {breed_settings['temp_threshold_high']}°C (Mist ON), Low: {breed_settings['temp_threshold_low']}°C (Heater ON)")
            
            return jsonify({
                'success': True,
                'breed': selected_breed,
                'settings': breed_settings,
                'breed_info': {
                    'breed': row[1],
                    'country': row[2],
                    'temp_min': temp_min,
                    'temp_max': temp_max,
                    'milk_production': row[5],
                    'climate': row[6],
                    'animal_type': row[7]
                }
            })
        else:
            return jsonify({'success': False, 'error': 'Breed not found'}), 404
    
    except Exception as e:
        print(f"✗ Breed selection error: {e}")
        return jsonify({'success': False, 'error': str(e)}), 400

@app.route('/api/history', methods=['GET'])
def get_history():
    limit = request.args.get('limit', 100, type=int)
    
    try:
        conn = sqlite3.connect(DB_NAME)
        c = conn.cursor()
        c.execute(f"SELECT * FROM sensor_readings ORDER BY timestamp DESC LIMIT {limit}")
        rows = c.fetchall()
        conn.close()
        
        history = []
        for row in rows:
            history.append({
                'timestamp': row[1],
                'temperature': row[2],
                'humidity': row[3],
                'thi': row[4],
                'comfort': row[5],
                'mist': row[6],
                'fan': row[7],
                'heater': row[8]
            })
        
        return jsonify(history[::-1])
    except Exception as e:
        print(f"✗ History error: {e}")
        return jsonify([])

@app.route('/api/breed-risk', methods=['GET'])
def breed_risk_analysis():
    temp = current_data['temperature']
    
    try:
        conn = sqlite3.connect(DB_NAME)
        df = pd.read_sql_query("SELECT * FROM breed_compatibility", conn)
        conn.close()
        
        results = []
        for _, row in df.iterrows():
            if row['ideal_temp_min'] <= temp <= row['ideal_temp_max']:
                risk = "Low"
                productivity = "High"
            elif abs(temp - row['ideal_temp_min']) <= 5 or abs(temp - row['ideal_temp_max']) <= 5:
                risk = "Moderate"
                productivity = "Medium"
            else:
                risk = "High"
                productivity = "Low"
            
            results.append({
                'breed': row['breed'],
                'country': row['country_region'],
                'temp_range': f"{row['ideal_temp_min']}-{row['ideal_temp_max']}°C",
                'risk': risk,
                'productivity': productivity,
                'milk_production': row['avg_milk_production'],
                'climate_type': row['climate_type'],
                'animal_type': row['animal_type']
            })
        
        return jsonify(results)
    except Exception as e:
        print(f"✗ Breed risk error: {e}")
        return jsonify([])

# ============ MAIN ============
if __name__ == '__main__':
    print("\n" + "="*50)
    print("🐄 SMART DAIRY FARM SYSTEM")
    print("="*50 + "\n")
    
    init_db()
    connect_arduino()
    
    serial_thread = threading.Thread(target=read_from_arduino, daemon=True)
    serial_thread.start()
    print("✓ Monitoring thread started\n")
    
    print("🌐 Starting Flask server...")
    print("   Dashboard: http://localhost:5000")
    print("="*50 + "\n")
    
    app.run(debug=True, host='0.0.0.0', port=5000, threaded=True, use_reloader=False)