#include <Wire.h>
#include <LiquidCrystal_I2C.h>
#include <DHT.h>

#define DHTPIN 6
#define DHTTYPE DHT11
#define RELAY_PIN 4      // Relay1 (Mist Maker)
#define RELAY_PIN2 3     // Relay2 (Exhaust Fan)
#define RELAY_PIN3 2     // Relay3 (Heater)

LiquidCrystal_I2C lcd(0x27, 16, 2);
DHT dht(DHTPIN, DHTTYPE);

int relay1State = 0;
int relay2State = 0;
int relay3State = 0;

unsigned long lastSendTime = 0;
const long sendInterval = 2000; // Send data every 2 seconds

void setup() {
  Serial.begin(9600);
  while (!Serial) {
    ; // Wait for serial port to connect
  }
  
  lcd.init();
  lcd.backlight();
  dht.begin();
  
  pinMode(RELAY_PIN, OUTPUT);
  pinMode(RELAY_PIN2, OUTPUT);
  pinMode(RELAY_PIN3, OUTPUT);
  
  // Initialize relays as OFF (HIGH for active-LOW relays)
  digitalWrite(RELAY_PIN, HIGH);
  digitalWrite(RELAY_PIN2, HIGH);
  digitalWrite(RELAY_PIN3, HIGH);
  
  lcd.setCursor(0, 0);
  lcd.print("System Ready");
  lcd.setCursor(0, 1);
  lcd.print("Connecting...");
  
  delay(2000);
  Serial.println("READY");
}

void loop() {
  // Check for relay control commands from Python
  if (Serial.available() > 0) {
    String command = Serial.readStringUntil('\n');
    command.trim();
    
    if (command.length() > 0) {
      processCommand(command);
    }
  }
  
  // Send sensor data at regular intervals
  unsigned long currentTime = millis();
  if (currentTime - lastSendTime >= sendInterval) {
    lastSendTime = currentTime;
    sendSensorData();
  }
  
  // Update LCD
  updateLCD();
  
  delay(100); // Small delay to prevent overloading
}

void sendSensorData() {
  float temp = dht.readTemperature();
  float hum = dht.readHumidity();
  
  if (isnan(temp) || isnan(hum)) {
    Serial.println("ERROR:Sensor");
    return;
  }
  
  // Send in format: DATA:temp,humidity
  Serial.print("DATA:");
  Serial.print(temp, 2);
  Serial.print(",");
  Serial.println(hum, 2);
}

void updateLCD() {
  float temp = dht.readTemperature();
  float hum = dht.readHumidity();
  
  if (!isnan(temp) && !isnan(hum)) {
    lcd.setCursor(0, 0);
    lcd.print("T:");
    lcd.print(temp, 1);
    lcd.print("C H:");
    lcd.print(hum, 0);
    lcd.print("%  ");
  }
  
  lcd.setCursor(0, 1);
  lcd.print("M:");
  lcd.print(relay1State);
  lcd.print(" F:");
  lcd.print(relay2State);
  lcd.print(" H:");
  lcd.print(relay3State);
  lcd.print("    ");
}

void processCommand(String command) {
  // Commands from Python:
  // RELAY1:0 or RELAY1:1
  // RELAY2:0 or RELAY2:1
  // RELAY3:0 or RELAY3:1
  // STATUS
  
  if (command.startsWith("RELAY1:")) {
    relay1State = command.substring(7).toInt();
    // INVERTED: State 1 = LOW (ON), State 0 = HIGH (OFF)
    digitalWrite(RELAY_PIN, relay1State ? LOW : HIGH);
    Serial.print("ACK:R1=");
    Serial.println(relay1State);
  }
  else if (command.startsWith("RELAY2:")) {
    relay2State = command.substring(7).toInt();
    // INVERTED: State 1 = LOW (ON), State 0 = HIGH (OFF)
    digitalWrite(RELAY_PIN2, relay2State ? LOW : HIGH);
    Serial.print("ACK:R2=");
    Serial.println(relay2State);
  }
  else if (command.startsWith("RELAY3:")) {
    relay3State = command.substring(7).toInt();
    // INVERTED: State 1 = LOW (ON), State 0 = HIGH (OFF)
    digitalWrite(RELAY_PIN3, relay3State ? LOW : HIGH);
    Serial.print("ACK:R3=");
    Serial.println(relay3State);
  }
  else if (command == "STATUS") {
    Serial.print("STATUS:R1=");
    Serial.print(relay1State);
    Serial.print(",R2=");
    Serial.print(relay2State);
    Serial.print(",R3=");
    Serial.println(relay3State);
  }
  else if (command == "PING") {
    Serial.println("PONG");
  }
}