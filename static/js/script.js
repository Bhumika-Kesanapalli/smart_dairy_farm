// ============================================
// SMART DAIRY FARM DASHBOARD - JAVASCRIPT
// ============================================

// Global Variables
let tempChart, humChart, thiChart, predictionChart;
let currentMode = 'auto';
let relayStates = { mist: 0, fan: 0, heater: 0 };
let selectedBreed = null;
let breedSettings = null;

// ============================================
// INITIALIZE CHARTS
// ============================================
function initCharts() {
    const chartConfig = (label, color) => ({
        type: 'line',
        data: {
            labels: [],
            datasets: [{
                label: label,
                data: [],
                borderColor: color,
                backgroundColor: color + '33',
                tension: 0.4,
                fill: true,
                pointRadius: 3,
                pointHoverRadius: 6
            }]
        },
        options: {
            responsive: true,
            maintainAspectRatio: true,
            plugins: {
                legend: {
                    display: true,
                    position: 'top'
                }
            },
            scales: {
                x: {
                    display: false
                },
                y: {
                    beginAtZero: false,
                    grid: {
                        color: 'rgba(0, 0, 0, 0.1)'
                    }
                }
            },
            animation: {
                duration: 750
            }
        }
    });

    tempChart = new Chart(
        document.getElementById('tempChart'),
        chartConfig('Temperature (°C)', '#e74c3c')
    );

    humChart = new Chart(
        document.getElementById('humChart'),
        chartConfig('Humidity (%)', '#3498db')
    );

    thiChart = new Chart(
        document.getElementById('thiChart'),
        chartConfig('THI', '#f39c12')
    );

    predictionChart = new Chart(document.getElementById('predictionChart'), {
        type: 'bar',
        data: {
            labels: ['Current Temp', 'Predicted Temp', 'Current Hum', 'Predicted Hum'],
            datasets: [{
                label: 'Values',
                data: [0, 0, 0, 0],
                backgroundColor: [
                    '#e74c3c',
                    '#c0392b',
                    '#3498db',
                    '#2980b9'
                ],
                borderRadius: 8
            }]
        },
        options: {
            responsive: true,
            plugins: {
                legend: {
                    display: false
                }
            },
            scales: {
                y: {
                    beginAtZero: true
                }
            }
        }
    });
    
    console.log('✓ Charts initialized');
}

// ============================================
// FETCH SYSTEM STATUS
// ============================================
async function fetchSystemStatus() {
    try {
        const response = await fetch('/api/status');
        const status = await response.json();
        
        updateStatusBadge('arduinoStatus', 'Arduino', status.arduino);
        updateStatusBadge('modelStatus', 'ML Models', status.models);
        updateStatusBadge('dbStatus', 'Database', status.database);
    } catch (error) {
        console.error('Error fetching system status:', error);
    }
}

function updateStatusBadge(elementId, label, isConnected) {
    const badge = document.getElementById(elementId);
    if (isConnected) {
        badge.className = 'badge bg-success';
        badge.textContent = `${label}: Connected`;
    } else {
        badge.className = 'badge bg-warning';
        badge.textContent = `${label}: Disconnected`;
    }
}

// ============================================
// LOAD BREEDS INTO DROPDOWN
// ============================================
async function loadBreeds() {
    try {
        const response = await fetch('/api/breeds');
        const breeds = await response.json();
        
        const select = document.getElementById('breedSelect');
        select.innerHTML = '<option value="">-- Choose Breed --</option>';
        
        breeds.forEach(breed => {
            const option = document.createElement('option');
            option.value = breed.breed;
            option.textContent = `${breed.breed} (${breed.country})`;
            option.dataset.info = JSON.stringify(breed);
            select.appendChild(option);
        });
        
        console.log(`✓ Loaded ${breeds.length} breeds`);
    } catch (error) {
        console.error('Error loading breeds:', error);
    }
}

// ============================================
// SELECT BREED
// ============================================
async function selectBreed() {
    const select = document.getElementById('breedSelect');
    const breedName = select.value;
    
    if (!breedName) {
        document.getElementById('breedInfo').style.display = 'none';
        return;
    }
    
    try {
        const response = await fetch('/api/breed/select', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ breed: breedName })
        });
        
        const result = await response.json();
        
        if (result.success) {
            selectedBreed = result.breed;
            breedSettings = result.settings;
            
            // Update breed info display
            const info = result.breed_info;
            document.getElementById('breedName').textContent = info.breed;
            document.getElementById('breedRegion').textContent = info.country;
            document.getElementById('breedClimate').textContent = info.climate;
            document.getElementById('breedTempRange').textContent = `${info.temp_min}°C - ${info.temp_max}°C`;
            document.getElementById('breedMilk').textContent = info.milk_production;
            
            // Update threshold displays
            document.getElementById('thresholdHigh').textContent = result.settings.temp_threshold_high.toFixed(1);
            document.getElementById('thresholdLow').textContent = result.settings.temp_threshold_low.toFixed(1);
            document.getElementById('thresholdHumidity').textContent = result.settings.humidity_threshold.toFixed(0);
            
            document.getElementById('breedInfo').style.display = 'block';
            
            // Update auto logic info
            updateAutoLogicInfo(result.settings);
            
            console.log(`✓ Breed selected: ${breedName}`);
            console.log('  Settings:', result.settings);
        }
    } catch (error) {
        console.error('Error selecting breed:', error);
    }
}

// ============================================
// UPDATE AUTO LOGIC INFO
// ============================================
function updateAutoLogicInfo(settings) {
    const autoInfo = document.getElementById('autoLogicInfo');
    autoInfo.innerHTML = `
        <strong>ℹ️ Auto Control Logic (Breed-Specific):</strong><br>
        • <strong>Mist (Relay 1):</strong> Turn ON if Temp > ${settings.temp_threshold_high.toFixed(1)}°C<br>
        • <strong>Fan (Relay 2):</strong> Turn ON if Humidity > ${settings.humidity_threshold.toFixed(0)}%, Turn OFF if Temp < ${settings.temp_threshold_low.toFixed(1)}°C<br>
        • <strong>Heater (Relay 3):</strong> Turn ON if Temp < ${settings.temp_threshold_low.toFixed(1)}°C
    `;
}

// ============================================
// SET CONTROL MODE
// ============================================
async function setMode(mode) {
    try {
        const response = await fetch('/api/mode', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ mode: mode })
        });
        
        const result = await response.json();
        if (result.success) {
            currentMode = mode;
            updateModeUI(mode);
        }
    } catch (error) {
        console.error('Error setting mode:', error);
    }
}

// ============================================
// UPDATE MODE UI
// ============================================
function updateModeUI(mode) {
    const autoBtn = document.getElementById('btnAutoMode');
    const manualBtn = document.getElementById('btnManualMode');
    const modeDesc = document.getElementById('modeDescription');
    const autoInfo = document.getElementById('autoLogicInfo');
    
    const mistBtn = document.getElementById('mistBtn');
    const fanBtn = document.getElementById('fanBtn');
    const heaterBtn = document.getElementById('heaterBtn');

    if (mode === 'auto') {
        autoBtn.classList.remove('btn-outline-success');
        autoBtn.classList.add('btn-success');
        manualBtn.classList.remove('btn-warning');
        manualBtn.classList.add('btn-outline-warning');
        
        modeDesc.textContent = 'System automatically controls devices based on sensor readings';
        autoInfo.style.display = 'block';
        
        mistBtn.disabled = true;
        fanBtn.disabled = true;
        heaterBtn.disabled = true;
    } else {
        autoBtn.classList.remove('btn-success');
        autoBtn.classList.add('btn-outline-success');
        manualBtn.classList.remove('btn-outline-warning');
        manualBtn.classList.add('btn-warning');
        
        modeDesc.textContent = 'You have full manual control. Click buttons to control devices.';
        autoInfo.style.display = 'none';
        
        mistBtn.disabled = false;
        fanBtn.disabled = false;
        heaterBtn.disabled = false;
    }
}

// ============================================
// TOGGLE RELAY
// ============================================
async function toggleRelay(relayName) {
    if (currentMode !== 'manual') return;
    
    const newState = relayStates[relayName] === 0 ? 1 : 0;
    
    try {
        const response = await fetch('/api/relay', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ relay: relayName, state: newState })
        });
        
        const result = await response.json();
        if (result.success) {
            relayStates[relayName] = newState;
            updateRelayButton(relayName, newState);
        }
    } catch (error) {
        console.error('Error controlling relay:', error);
    }
}

// ============================================
// UPDATE RELAY BUTTON
// ============================================
function updateRelayButton(relayName, state) {
    const btn = document.getElementById(relayName + 'Btn');
    
    if (state === 1) {
        btn.classList.remove('btn-relay-on');
        btn.classList.add('btn-relay-off');
        btn.textContent = 'Turn OFF';
    } else {
        btn.classList.remove('btn-relay-off');
        btn.classList.add('btn-relay-on');
        btn.textContent = 'Turn ON';
    }
}

// ============================================
// FETCH CURRENT DATA
// ============================================
async function fetchCurrentData() {
    try {
        const response = await fetch('/api/current');
        const data = await response.json();
        
        if (data.mode !== currentMode) {
            currentMode = data.mode;
            updateModeUI(currentMode);
        }
        
        // Update breed settings if changed
        if (data.breed_settings && data.selected_breed) {
            if (data.selected_breed !== selectedBreed) {
                selectedBreed = data.selected_breed;
                breedSettings = data.breed_settings;
                
                // Update UI if needed
                const select = document.getElementById('breedSelect');
                if (select.value !== selectedBreed) {
                    select.value = selectedBreed;
                }
            }
            
            if (breedSettings) {
                updateAutoLogicInfo(data.breed_settings);
            }
        }
        
        updateCurrentReadings(data.data);
    } catch (error) {
        console.error('Error fetching current data:', error);
    }
}

// ============================================
// UPDATE CURRENT READINGS
// ============================================
function updateCurrentReadings(data) {
    document.getElementById('currentTemp').textContent = data.temperature.toFixed(1);
    document.getElementById('currentHum').textContent = data.humidity.toFixed(1);
    document.getElementById('currentTHI').textContent = data.thi.toFixed(1);
    document.getElementById('comfortText').textContent = data.comfort;

    const comfortCard = document.getElementById('comfortStatus');
    comfortCard.className = 'status-card';
    
    if (data.comfort === 'Comfortable') {
        comfortCard.classList.add('comfort-excellent');
    } else if (data.comfort.includes('Mild')) {
        comfortCard.classList.add('comfort-mild');
    } else if (data.comfort.includes('Moderate')) {
        comfortCard.classList.add('comfort-moderate');
    } else if (data.comfort.includes('Severe')) {
        comfortCard.classList.add('comfort-severe');
    } else {
        comfortCard.classList.add('comfort-critical');
    }

    updateDeviceIndicator('mist', data.mist);
    updateDeviceIndicator('fan', data.fan);
    updateDeviceIndicator('heater', data.heater);

    relayStates.mist = data.mist;
    relayStates.fan = data.fan;
    relayStates.heater = data.heater;

    if (currentMode === 'manual') {
        updateRelayButton('mist', data.mist);
        updateRelayButton('fan', data.fan);
        updateRelayButton('heater', data.heater);
    }

    document.getElementById('predTemp').textContent = data.pred_temp.toFixed(1);
    document.getElementById('predHum').textContent = data.pred_hum.toFixed(1);

    predictionChart.data.datasets[0].data = [
        data.temperature,
        data.pred_temp,
        data.humidity,
        data.pred_hum
    ];
    predictionChart.update('none');
}

// ============================================
// UPDATE DEVICE INDICATOR
// ============================================
function updateDeviceIndicator(device, state) {
    const indicator = document.getElementById(device + 'Indicator');
    const status = document.getElementById(device + 'Status');
    
    if (state === 1) {
        indicator.classList.remove('device-off');
        indicator.classList.add('device-on');
        status.textContent = 'ON';
    } else {
        indicator.classList.remove('device-on');
        indicator.classList.add('device-off');
        status.textContent = 'OFF';
    }
}

// ============================================
// FETCH HISTORICAL DATA
// ============================================
async function fetchHistory() {
    try {
        const response = await fetch('/api/history?limit=50');
        const data = await response.json();
        
        console.log('History data received:', data.length, 'readings');
        
        if (data.length === 0) {
            console.warn('No historical data available yet');
            return;
        }
        
        const labels = data.map(d => {
            const date = new Date(d.timestamp);
            return date.toLocaleTimeString();
        });
        
        const temps = data.map(d => d.temperature);
        const hums = data.map(d => d.humidity);
        const thiValues = data.map(d => d.thi);

        tempChart.data.labels = labels;
        tempChart.data.datasets[0].data = temps;
        tempChart.update('none');

        humChart.data.labels = labels;
        humChart.data.datasets[0].data = hums;
        humChart.update('none');

        thiChart.data.labels = labels;
        thiChart.data.datasets[0].data = thiValues;
        thiChart.update('none');
        
        console.log('✓ Charts updated with', data.length, 'data points');
    } catch (error) {
        console.error('Error fetching history:', error);
    }
}

// ============================================
// FETCH BREED COMPATIBILITY DATA
// ============================================
async function fetchBreedData() {
    try {
        const response = await fetch('/api/breed-risk');
        const data = await response.json();
        
        console.log('Breed data received:', data.length, 'breeds');
        
        const tbody = document.getElementById('breedTableBody');
        tbody.innerHTML = '';

        if (data.length === 0) {
            tbody.innerHTML = '<tr><td colspan="8" class="text-center">No breed data available</td></tr>';
            console.warn('No breed data in database');
            return;
        }

        data.forEach(breed => {
            const row = document.createElement('tr');
            
            if (breed.risk === 'Low') {
                row.classList.add('risk-low');
            } else if (breed.risk === 'Moderate') {
                row.classList.add('risk-moderate');
            } else {
                row.classList.add('risk-high');
            }
            
            row.innerHTML = `
                <td><strong>${breed.breed}</strong></td>
                <td>${breed.country}</td>
                <td>${breed.temp_range}</td>
                <td>${breed.climate_type}</td>
                <td>${breed.animal_type}</td>
                <td>
                    <span class="badge bg-${breed.risk === 'Low' ? 'success' : breed.risk === 'Moderate' ? 'warning' : 'danger'}">
                        ${breed.risk}
                    </span>
                </td>
                <td>
                    <span class="badge bg-${breed.productivity === 'High' ? 'success' : breed.productivity === 'Medium' ? 'warning' : 'secondary'}">
                        ${breed.productivity}
                    </span>
                </td>
                <td>${breed.milk_production} L/day</td>
            `;
            
            tbody.appendChild(row);
        });
        
        console.log('✓ Breed table updated with', data.length, 'breeds');
    } catch (error) {
        console.error('Error fetching breed data:', error);
        document.getElementById('breedTableBody').innerHTML = 
            '<tr><td colspan="8" class="text-center text-danger">Error loading breed data</td></tr>';
    }
}

// ============================================
// INITIALIZE ON PAGE LOAD
// ============================================
window.onload = function() {
    console.log('🐄 Smart Dairy Farm Dashboard Initialized');
    
    initCharts();
    loadBreeds();
    
    fetchSystemStatus();
    fetchCurrentData();
    fetchHistory();
    fetchBreedData();

    setInterval(fetchCurrentData, 3000);
    setInterval(fetchHistory, 30000);
    setInterval(fetchBreedData, 30000);
    setInterval(fetchSystemStatus, 10000);
    
    console.log('✓ Auto-refresh intervals set');
    console.log('✓ Dashboard ready');
};

// ============================================
// ERROR HANDLING
// ============================================
window.addEventListener('error', function(event) {
    console.error('JavaScript Error:', event.error);
});

document.addEventListener('visibilitychange', function() {
    if (document.hidden) {
        console.log('Dashboard hidden');
    } else {
        console.log('Dashboard visible - refreshing data');
        fetchCurrentData();
        fetchHistory();
        fetchBreedData();
    }
});