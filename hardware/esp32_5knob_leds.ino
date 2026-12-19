/*
 * PONDPROOF AI — ESP32 5-Knob HIL Telemetry Node + 10-LED Indicator Board
 *
 * Hardware Setup (38-Pin ESP32-WROOM-32):
 *   5x 10k Potentiometer Knobs (outer pins to 3.3V and GND, wiper to GPIO):
 *     Knob 1 (Dissolved Oxygen 0-12 mg/L) -> GPIO33
 *     Knob 2 (Temperature 15-42 C)        -> GPIO36 (VP, Input-Only ADC1)
 *     Knob 3 (pH 4.0-11.0)                -> GPIO34 (Input-Only ADC1)
 *     Knob 4 (Salinity/TDS 0-40 ppt)      -> GPIO35 (Input-Only ADC1)
 *     Knob 5 (Turbidity 0-350 NTU)        -> GPIO32
 *
 *   10x Indicator LEDs (each with 220-330 ohm resistor to GND):
 *     DO        : Green = GPIO13, Red = GPIO14
 *     Temp      : Green = GPIO16, Red = GPIO17
 *     pH        : Green = GPIO18, Red = GPIO19
 *     Salinity  : Green = GPIO23, Red = GPIO25
 *     Turbidity : Green = GPIO26, Red = GPIO27
 *
 *   Light, Submersion, Aerator, and Fault Triggers are controlled in the
 *   PONDPROOF AI Dashboard UI and synced back to these 10 physical LEDs!
 */

#include <WiFi.h>
#include <HTTPClient.h>
#include <ArduinoJson.h>  // Install "ArduinoJson" v6+ via Arduino Library Manager

// ---- Configure Wi-Fi & Laptop Server IP ----
const char* WIFI_SSID = "YOUR_WIFI_OR_HOTSPOT";
const char* WIFI_PASS = "YOUR_PASSWORD";
const char* SERVER_URL = "http://192.168.1.100:8000/api/telemetry";

// ---- 5 Knob ADC1 Pins ----
const int KNOB_PINS[5] = {33, 36, 34, 35, 32};
const char* KNOB_KEYS[5] = {"do_mg_l", "temp_c", "ph", "tds_ppt", "turbidity_ntu"};
const float KNOB_MIN[5] = {0.0f, 15.0f, 4.0f, 0.0f, 0.0f};
const float KNOB_MAX[5] = {12.0f, 42.0f, 11.0f, 40.0f, 350.0f};
const bool KNOB_INVERT[5] = {true, false, true, true, true};
float SAFE_MIN[5] = {5.0f, 25.0f, 7.4f, 10.0f, 15.0f};
float SAFE_MAX[5] = {9.5f, 32.0f, 8.6f, 28.0f, 70.0f};

// ---- 10 LED Output Pins (5 Green, 5 Red) ----
const int LED_GREEN[5] = {13, 16, 18, 23, 26};
const int LED_RED[5]   = {14, 17, 19, 25, 27};

enum LedMode { LED_GREEN_ON, LED_AMBER_ON, LED_RED_ON, LED_RED_BLINK };
LedMode ledModes[5] = {LED_GREEN_ON, LED_GREEN_ON, LED_GREEN_ON, LED_GREEN_ON, LED_GREEN_ON};

float smoothed[5] = {6.8f, 28.5f, 7.9f, 18.0f, 35.0f};
unsigned long lastSendMs = 0;
unsigned long lastBlinkMs = 0;
unsigned long lastRemoteLedMs = 0;
bool blinkPhase = false;
String serialRxBuf = "";

float readKnobScaled(int idx) {
  long sum = 0;
  for (int i = 0; i < 8; i++) {
    sum += analogRead(KNOB_PINS[idx]);
    delayMicroseconds(50);
  }
  float norm = (sum / 8.0f) / 4095.0f;
  if (KNOB_INVERT[idx]) {
    norm = 1.0f - norm;
  }
  float rawVal = KNOB_MIN[idx] + norm * (KNOB_MAX[idx] - KNOB_MIN[idx]);
  // Light exponential smoothing for fast knob response with minimal ADC jitter
  smoothed[idx] = 0.35f * smoothed[idx] + 0.65f * rawVal;
  return smoothed[idx];
}

LedMode parseLedString(const char* s) {
  if (strcmp(s, "GREEN") == 0) return LED_GREEN_ON;
  if (strcmp(s, "AMBER") == 0) return LED_AMBER_ON;
  if (strcmp(s, "BLINK_RED") == 0) return LED_RED_BLINK;
  return LED_RED_ON;
}

void applyLocalFallbackLeds() {
  for (int i = 0; i < 5; i++) {
    if (smoothed[i] >= SAFE_MIN[i] && smoothed[i] <= SAFE_MAX[i]) {
      ledModes[i] = LED_GREEN_ON;
    } else {
      ledModes[i] = LED_RED_ON;
    }
  }
}

void refreshLeds() {
  unsigned long now = millis();
  if (now - lastBlinkMs >= 280) {
    lastBlinkMs = now;
    blinkPhase = !blinkPhase;
  }
  for (int i = 0; i < 5; i++) {
    switch (ledModes[i]) {
      case LED_GREEN_ON:
        digitalWrite(LED_GREEN[i], HIGH);
        digitalWrite(LED_RED[i], LOW);
        break;
      case LED_AMBER_ON:
        digitalWrite(LED_GREEN[i], HIGH);
        digitalWrite(LED_RED[i], HIGH);
        break;
      case LED_RED_ON:
        digitalWrite(LED_GREEN[i], LOW);
        digitalWrite(LED_RED[i], HIGH);
        break;
      case LED_RED_BLINK:
        digitalWrite(LED_GREEN[i], LOW);
        digitalWrite(LED_RED[i], blinkPhase ? HIGH : LOW);
        break;
    }
  }
}

void setup() {
  Serial.begin(115200);
  analogReadResolution(12);

  for (int i = 0; i < 5; i++) {
    pinMode(LED_GREEN[i], OUTPUT);
    pinMode(LED_RED[i], OUTPUT);
    digitalWrite(LED_GREEN[i], LOW);
    digitalWrite(LED_RED[i], LOW);
  }

  WiFi.begin(WIFI_SSID, WIFI_PASS);
  Serial.print("Connecting Wi-Fi");
  int tries = 0;
  while (WiFi.status() != WL_CONNECTED && tries < 20) {
    delay(400);
    Serial.print(".");
    tries++;
  }
  Serial.println(WiFi.status() == WL_CONNECTED ? "\nWi-Fi Connected!" : "\nOffline fallback active.");
}

void applyServerLedPayload(const String& jsonStr) {
  StaticJsonDocument<1024> inDoc;
  if (deserializeJson(inDoc, jsonStr)) return;
  JsonObject leds = inDoc["led_states"];
  if (!leds.isNull()) {
    for (int i = 0; i < 5; i++) {
      const char* st = leds[KNOB_KEYS[i]] | "RED";
      ledModes[i] = parseLedString(st);
    }
    lastRemoteLedMs = millis();
  }
  JsonArray sMin = inDoc["safe_min"];
  JsonArray sMax = inDoc["safe_max"];
  if (!sMin.isNull() && !sMax.isNull() && sMin.size() == 5 && sMax.size() == 5) {
    for (int i = 0; i < 5; i++) {
      SAFE_MIN[i] = sMin[i].as<float>();
      SAFE_MAX[i] = sMax[i].as<float>();
    }
  }
}

void readSerialLedCommands() {
  while (Serial.available() > 0) {
    char c = (char)Serial.read();
    if (c == '\n') {
      serialRxBuf.trim();
      if (serialRxBuf.startsWith("{")) {
        applyServerLedPayload(serialRxBuf);
      }
      serialRxBuf = "";
    } else if (c != '\r' && serialRxBuf.length() < 900) {
      serialRxBuf += c;
    }
  }
}

void loop() {
  readSerialLedCommands();
  for (int i = 0; i < 5; i++) {
    readKnobScaled(i);
  }
  refreshLeds();

  unsigned long now = millis();
  if (now - lastSendMs < 100) return;
  lastSendMs = now;

  StaticJsonDocument<256> outDoc;
  outDoc["source_type"] = "HIL_5_KNOB_RIG";
  outDoc["compact"] = true;
  for (int i = 0; i < 5; i++) {
    outDoc[KNOB_KEYS[i]] = roundf(smoothed[i] * 100.0f) / 100.0f;
  }
  String jsonPayload;
  serializeJson(outDoc, jsonPayload);

  // Also print on USB Serial for serial_bridge.py (wired mode)
  Serial.println(jsonPayload);

  if (WiFi.status() == WL_CONNECTED) {
    HTTPClient http;
    http.begin(SERVER_URL);
    http.addHeader("Content-Type", "application/json");
    http.setTimeout(1500);
    int code = http.POST(jsonPayload);
    if (code == 200) {
      String resp = http.getString();
      applyServerLedPayload(resp);
    } else if (millis() - lastRemoteLedMs > 2500) {
      applyLocalFallbackLeds();
    }
    http.end();
  } else if (millis() - lastRemoteLedMs > 2500) {
    applyLocalFallbackLeds();
  }
}
