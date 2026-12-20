# PONDPROOF AI (v1.6) — Complete Project Documentation

**HackWithAditya 2026 · Team Mavericks (`HWA26-N6R9`) · Smart Aquaculture Monitoring, Fault Isolation & Mobile Alert Platform**

---

## 1. Executive Summary

**PondProof AI** is an end-to-end smart aquaculture monitoring and decision-support platform designed for shrimp and fish farmers, aquaculture technicians, and farm administrators. It combines:

- **5-Channel Live IoT Telemetry** via an ESP32 hardware-in-the-loop (HIL) node over Wi-Fi HTTP or USB-Serial (`COM7`) with 10 physical status LEDs.
- **Fault vs. Real Pond Anomaly Isolation** using deterministic physics checks, ML classification (`RandomForestClassifier` + `IsolationForest`), and cross-channel Virtual Soft-Sensing recovery.
- **Proactive 1–2 Hour Nighttime DO Crash Prediction** and a **6-Hour Digital Twin** with causal counterfactual optimal control.
- **Guided Farmer Recovery & 7-Day Multilingual PDF Reports** featuring a plain-language 3-line summary in **English** and **Telugu** (free of alert/log clutter).
- **Role-Based Farm Security (RBAC)** with salted PBKDF2-SHA256 passwords, `403` enforcement, `400` validation, `429` rate limiting, and an Admin-only Audit Trail.
- **Multilingual Web UI + HD Voice Co-Pilot** across 8 Indian languages (`EN`, `TE`, `HI`, `TA`, `KN`, `ML`, `BN`, `OR`) plus a native **Android Farmer Companion App (`PondProof-AI.apk` v1.6)** with a 24/7 lock-screen blinking siren.

---

## 2. System Architecture

```mermaid
flowchart TB
    subgraph HW["Edge & Hardware Layer (R1)"]
        ESP["ESP32-WROOM-32 Node<br/>5 Analog Probes (GPIO 33,36,34,35,32)<br/>10 Status LEDs (5 Green + 5 Red)"]
        SER["USB-Serial Bridge<br/>hardware/serial_bridge.py (115200 baud)"]
        ESP -->|"USB Serial JSON"| SER
        ESP -->|"Wi-Fi HTTP POST /api/telemetry"| API
        SER -->|"HTTP POST /api/telemetry"| API
    end

    subgraph BACKEND["Backend Server & Intelligence (backend/)"]
        API["Tornado HTTP Server (Port 8000)<br/>backend/server.py"]
        SEC["R4 Security & Audit<br/>backend/security_r4.py<br/>PBKDF2-SHA256, Cookie Auth, RBAC, 429"]
        ENG["Core Decision Engine<br/>backend/pondproof_engine.py<br/>Dual-Pond State, R2 Trust Gate,<br/>DO Predictor, Digital Twin, 7-Day PDF"]
        DOC["Pond Doctor Vision<br/>backend/pond_doctor.py<br/>8x8 Patch Tokenizer + Water Fusion"]
        FRT["Frontier Features<br/>backend/frontier_features.py<br/>Soft Sensors, Bio-Acoustic, Radar, TTS"]
        GEM["Gemini Calibrator<br/>backend/gemini_calibrator.py<br/>11 Species Presets + Q&A Co-Pilot"]
        DB[("SQLite Database<br/>data/pondproof.db")]

        API <--> SEC
        API <--> ENG
        API <--> DOC
        API <--> FRT
        ENG <--> GEM
        SEC <--> DB
        ENG <--> DB
        DOC <--> DB
    end

    subgraph CLIENTS["Clients & External Alerts (R3, R5, Mobile)"]
        WEB["Responsive Web App (frontend/)<br/>Farmer / Technician / Admin Consoles<br/>8 Languages · 360px Mobile Ready"]
        APK["Android Companion APK (v1.6)<br/>5 Bottom Tabs, Voice Mic, PDF Download,<br/>PondGuardService + EmergencyAlertActivity"]
        EXT["External Alert Channels<br/>Telegram Bot · Meta WhatsApp · CallMeBot"]

        API <--> WEB
        API <--> APK
        API --> EXT
    end
```

---

## 3. Repository Structure

```text
PONDPROOF/
├── backend/
│   ├── server.py               # Tornado HTTP server, REST API routes, RBAC checks, static hosting
│   ├── pondproof_engine.py     # Dual-pond engine, R2 fault isolation, DO predictor, Digital Twin, 7-day PDF
│   ├── security_r4.py          # PBKDF2-SHA256 auth, HMAC cookies, RBAC permissions, rate limiter, audit log
│   ├── gemini_calibrator.py    # 11 species presets, Gemini calibration, live Q&A & photo diagnosis
│   ├── pond_doctor.py          # 8x8 spatial-spectral fish pathology classifier + water-stress fusion
│   ├── frontier_features.py    # Virtual soft sensors, bio-acoustic analyzer, outbreak radar, gTTS/edge-tts
│   ├── telegram_notifier.py    # Telegram Bot alert & chat-ID auto-detection integration
│   └── whatsapp_notifier.py    # Meta WhatsApp Cloud API & CallMeBot 24/7 alert integration
├── frontend/
│   ├── index.html              # Full desktop & responsive dashboard (Login Gate + 8 subviews)
│   ├── mobile.html             # Compact mobile controller & voice page
│   ├── app.js                  # Live polling, Chart.js graphs, Digital Twin, R2/R3/R4 controls
│   ├── i18n_r5.js              # 8-language localization, TTS voice synthesis, 4-step onboarding guide
│   ├── styles.css              # Aquatic glass theme, animated waves, 360px responsive layout, role rules
│   ├── assets/                 # 1080p login video & pond visual assets
│   └── static/images/          # PondProof logo & splash artwork
├── android_app/                # Native Kotlin Android companion (Farmer Edition v1.6, versionCode 7)
│   ├── app/build.gradle.kts
│   └── app/src/main/
│       ├── AndroidManifest.xml
│       ├── java/com/pondproof/companion/
│       │   ├── MainActivity.kt             # WebView bridge, 5 tabs, Gemini voice dialog, PDF DownloadManager
│       │   ├── PondGuardService.kt         # 2.5s background polling, persistent status & warning alerts
│       │   └── EmergencyAlertActivity.kt   # Lock-screen crimson/white flashing alarm + siren + vibration
│       └── res/                            # Vector drawables, rounded dialog surfaces, shortcuts & layouts
├── hardware/
│   ├── esp32_5knob_leds.ino    # ESP32-WROOM-32 firmware (5 ADC1 knobs + 10 status LEDs + Wi-Fi/Serial)
│   └── serial_bridge.py        # Auto-reconnecting USB-Serial -> HTTP bridge (115200 baud)
├── ml/
│   ├── generate_and_train.py   # 6,300-row dataset generator + Pond Nature RandomForest & IsolationForest
│   ├── train_soft_sensors.py   # Cross-channel RandomForestRegressor virtual soft-sensor trainer
│   └── train_pond_doctor.py    # 8x8 patch token RandomForest trainer (7 pathology/water classes)
├── models/                     # Pre-trained .joblib models & evaluation metadata JSONs
├── data/                       # pond_training_dataset.csv & runtime SQLite DB (data/pondproof.db)
├── tests/
│   ├── test_pondproof.py       # Full E2E & unit suite (9 test modules, R1–R5, Gemini, Android)
│   └── perf_benchmark.py       # NFR latency, burst throughput & 20+20 ML accuracy benchmark
├── docs/
│   ├── PROJECT_DOCUMENTATION.md
│   └── TEST_EVIDENCE.md        # Measured pytest-cov & NFR benchmark report
├── .github/workflows/
│   ├── ci.yml                  # Automated pytest (>=60% coverage) & perf_benchmark CI pipeline
│   └── build-android-apk.yml   # Automated Gradle 9.3.1 Android debug APK build workflow
├── Dockerfile & docker-compose.yml
├── start_project.bat & start.sh
├── requirements.txt
├── .env.example
└── PondProof-AI.apk            # Pre-built Android Farmer Companion APK (v1.6)
```

---

## 4. Requirements Coverage (R1–R5 & NFR)

| Requirement | Capability | Implementation |
|---|---|---|
| **R1 · Live Dual-Pond Sensing** | Continuous 5-probe telemetry (`do_mg_l`, `temp_c`, `ph`, `tds_ppt`, `turbidity_ntu`), dual-pond live vs. simulated healthy comparison (`pond_1` vs. `pond_2`), and sub-second LED/UI threshold alerting. | [esp32_5knob_leds.ino](file:///c:/Users/nithi/OneDrive/Attachments/Desktop/PONDPROOF/hardware/esp32_5knob_leds.ino), [pondproof_engine.py](file:///c:/Users/nithi/OneDrive/Attachments/Desktop/PONDPROOF/backend/pondproof_engine.py) |
| **R2 · Sensor Fault vs. Real Pond Anomaly** | Separates **Stuck**, **Drifting**, and **Spiking** sensor faults from true biological crises (`nighttime_respiration_depletion`, `excessive_algal_bloom`, `thermal_oxygen_stress`, `freshwater_dilution_shock`, etc.), includes Virtual Soft-Sensing reconstruction, **20+20 benchmark** (`100%` binary / `100%` 4-class, `>= 80%` per-class rule), and **1–2h ahead DO Crash Predictor**. | [pondproof_engine.py](file:///c:/Users/nithi/OneDrive/Attachments/Desktop/PONDPROOF/backend/pondproof_engine.py), [frontier_features.py](file:///c:/Users/nithi/OneDrive/Attachments/Desktop/PONDPROOF/backend/frontier_features.py) |
| **R3 · Guided Investigation & 7-Day PDF** | Anomaly-specific 4-step checklists (`Aerator`, `Feeding`, `Water Exchange`, `Verification`) in English & Telugu, `+30m` follow-up recovery logging, and **ReportLab 7-Day Pond Analytics PDF** featuring a 3-line plain farmer summary in English & Telugu without alert/log clutter. | [pondproof_engine.py](file:///c:/Users/nithi/OneDrive/Attachments/Desktop/PONDPROOF/backend/pondproof_engine.py), [server.py](file:///c:/Users/nithi/OneDrive/Attachments/Desktop/PONDPROOF/backend/server.py) |
| **R4 · RBAC, Validation & Security Audit** | Three roles (`farmer`, `technician`, `admin`) with `401`/`403` enforcement, PBKDF2-SHA256 (`240,000` iterations + 16-byte CSPRNG salt), `.env` secret isolation, `400` input validation, `429` sliding-window rate limiting, and Admin-only Audit Trail. | [security_r4.py](file:///c:/Users/nithi/OneDrive/Attachments/Desktop/PONDPROOF/backend/security_r4.py), [server.py](file:///c:/Users/nithi/OneDrive/Attachments/Desktop/PONDPROOF/backend/server.py) |
| **R5 · Multilingual, Voice, Mobile & A11y** | Global language switcher (`EN`, `TE`, `HI`, `TA`, `KN`, `ML`, `BN`, `OR`), HD TTS (`/api/voice-tts` via `gTTS` / `edge-tts`), 4-step onboarding tour with Replay, skip-to-content / `aria-label` / `:focus-visible` / `alt` accessibility, zero-overflow `360px` CSS, and native Android APK `v1.6`. | [i18n_r5.js](file:///c:/Users/nithi/OneDrive/Attachments/Desktop/PONDPROOF/frontend/i18n_r5.js), [styles.css](file:///c:/Users/nithi/OneDrive/Attachments/Desktop/PONDPROOF/frontend/styles.css), [android_app/](file:///c:/Users/nithi/OneDrive/Attachments/Desktop/PONDPROOF/android_app/README.md) |
| **NFR · Performance, Coverage & Setup** | Alert E2E latency `max 109.25 ms` (`< 60,000 ms` target), `52.6 req/s` burst throughput (`0` errors), `77.26%` backend test coverage (`>= 60%` enforced), and one-command launch via `start_project.bat`, `start.sh`, or `docker compose up --build`. | [tests/test_pondproof.py](file:///c:/Users/nithi/OneDrive/Attachments/Desktop/PONDPROOF/tests/test_pondproof.py), [tests/perf_benchmark.py](file:///c:/Users/nithi/OneDrive/Attachments/Desktop/PONDPROOF/tests/perf_benchmark.py) |

---

## 5. Hardware & Edge Telemetry (`hardware/`)

The ESP32-WROOM-32 HIL firmware ([esp32_5knob_leds.ino](file:///c:/Users/nithi/OneDrive/Attachments/Desktop/PONDPROOF/hardware/esp32_5knob_leds.ino)) samples 5 analog 10k potentiometer channels (8× oversampled with exponential smoothing) and drives 10 GPIO indicator LEDs (`GREEN`, `AMBER`, `RED`, `BLINK_RED`):

| Channel | Parameter | Range | ADC1 Pin | Green LED Pin | Red LED Pin |
|---|---|---|---|---|---|
| 1 | Dissolved Oxygen (`do_mg_l`) | `0.0 – 12.0 mg/L` | `GPIO33` | `GPIO13` | `GPIO14` |
| 2 | Water Temperature (`temp_c`) | `15.0 – 42.0 °C` | `GPIO36` | `GPIO16` | `GPIO17` |
| 3 | Pond pH (`ph`) | `4.0 – 11.0 pH` | `GPIO34` | `GPIO18` | `GPIO19` |
| 4 | Salinity / TDS (`tds_ppt`) | `0.0 – 40.0 ppt` | `GPIO35` | `GPIO23` | `GPIO25` |
| 5 | Turbidity (`turbidity_ntu`) | `0.0 – 350.0 NTU` | `GPIO32` | `GPIO26` | `GPIO27` |

- **Wireless Mode:** ESP32 posts JSON directly to `http://<laptop-ip>:8000/api/telemetry` (optional `X-Device-Key` header).
- **Wired USB-Serial Mode:** `hardware/serial_bridge.py --port COM7 --baud 115200` forwards serial JSON lines to `http://127.0.0.1:8000/api/telemetry` with automatic COM port discovery (`CP210`, `CH340`, `FTDI`, `UART`) and backlog draining for minimal lag.

---

## 6. AI, ML & Domain Intelligence Layer (`ml/`, `models/`, `backend/`)

### 6.1 Pond Nature Classifier & Anomaly Detector (`ml/generate_and_train.py`)
- **Dataset:** `6,300` rows (`5,040` train / `1,260` test) across 7 aquaculture pond states: `balanced_productive`, `nighttime_respiration_depletion`, `aeration_circulation_deficit`, `excessive_algal_bloom`, `organic_decay_bloom_crash`, `thermal_oxygen_stress`, `freshwater_dilution_shock`.
- **Engineered Features (`10`):** `do_mg_l`, `temp_c`, `ph`, `tds_ppt`, `turbidity_ntu`, `light_log`, `do_sat_mg_l` (Benson–Krause saturation with salinity factor), `do_sat_deficit`, `ph_dev_from_8`, `is_low_light`.
- **Measured Metrics ([model_metadata.json](file:///c:/Users/nithi/OneDrive/Attachments/Desktop/PONDPROOF/models/model_metadata.json)):**
  - `RandomForestClassifier`: `99.84%` test accuracy, `0.9984` macro-F1, `99.81%` CV mean accuracy.
  - `IsolationForest`: `90.32%` binary separation accuracy, `0.9405` binary F1.

### 6.2 Self-Healing Virtual Soft-Sensing (`ml/train_soft_sensors.py`)
- Trains 5 cross-channel `RandomForestRegressor` models so when a sensor is marked `FAULT` (stuck/drifting/spiking/dry), the remaining healthy probes + light context reconstruct the missing value with a 90% confidence interval (`ci_90_halfwidth`).
- **R² Scores ([soft_sensor_metadata.json](file:///c:/Users/nithi/OneDrive/Attachments/Desktop/PONDPROOF/models/soft_sensor_metadata.json)):** `ph = 0.8630`, `turbidity_ntu = 0.7200`, `do_mg_l = 0.6281`, `tds_ppt = 0.5877`, `temp_c = 0.5551`.

### 6.3 Pond Doctor Visual Pathology (`ml/train_pond_doctor.py`, `backend/pond_doctor.py`)
- Splits uploaded fish images into an `8 × 8` grid (`64` spatial-spectral patch tokens, `16` RGB/HSV/redness/whiteness/edge features per token) classified into 7 classes (`healthy_tissue`, `eus_ulcer_lesion`, `columnaris_white_patch`, `saprolegnia_fungal`, `gill_hypoxia_necrosis`, `fin_rot_erosion`, `background_water`), then fuses visual scores with live pond water-stress triggers (or delegates directly to Gemini Vision when `GEMINI_API_KEY` is configured).
- **Measured Held-Out Accuracy ([pond_doctor_metadata.json](file:///c:/Users/nithi/OneDrive/Attachments/Desktop/PONDPROOF/models/pond_doctor_metadata.json)):** `100.0%` across `3,850` patches (`2,694` train / `578` val / `578` test).

### 6.4 Species Calibration (`backend/gemini_calibrator.py`)
- Includes **11 built-in aquaculture species presets** (`shrimp`, `tiger_shrimp`, `tilapia`, `catfish`, `carp`, `catla`, `murrel`, `seabass`, `mud_crab`, `trout`, `koi`) plus custom species calibration via Gemini API.

---

## 7. Security & RBAC Matrix (`backend/security_r4.py`)

| Role | Default Credentials | Allowed Capabilities | Blocked Actions (`403`) |
|---|---|---|---|
| **Farmer** | `farmer@pondproof.ai` / `farmer123` | View live dashboard, analytics, 7-day PDF, AI advice, Pond Doctor scans, acknowledge alarms, log R3 checklist steps. | Manual hardware overrides, R2 fault injection, global thresholds, notification secrets, Admin Audit Log. |
| **Technician** | `tech@pondproof.ai` / `tech123` | All Farmer capabilities + manual/sensor overrides, scenarios, R2 fault injection & 20+20 benchmarks, `+30m` follow-up, test emergency siren. | Global species threshold edits, notification secret updates, Admin Audit Log, rate-limit reset. |
| **Admin** | `admin@pondproof.ai` / `admin123` | Full governance across Farmer & Technician capabilities + global species thresholds, Telegram/WhatsApp credentials, Audit Trail inspection, rate-limit reset. | — |

- Passwords are stored in SQLite (`users` table) using `pbkdf2_sha256` with `240,000` iterations and a 16-byte CSPRNG salt.
- All sensitive keys (`password`, `secret`, `token`, `api_key`, `authorization`) are redacted before writing to `audit_logs`.

---

## 8. REST API Reference (`backend/server.py`)

| Endpoint | Methods | Purpose | Access |
|---|---|---|---|
| `/api/health` | `GET` | Server health probe | Public |
| `/api/state` | `GET` | Full live state (`latest`, `r1_ponds`, `r2_state`, `r3_state`, `r4_security`, `bio_acoustic`, `radar`) | Public (masked secrets) |
| `/api/telemetry` | `POST` | Ingest 5-probe ESP32 telemetry & evaluate R1/R2/ML/alerts | Public / optional `X-Device-Key` |
| `/api/manual-controls` | `POST` | Update light preset, submersion, aerator, frozen probe overrides | Technician / Admin |
| `/api/sensor-connection` | `GET`, `POST` | Inspect or switch `wireless` vs. `wired` COM port bridge | Read: Public; Write: Technician / Admin |
| `/api/reset-readings` | `POST` | Clear live readings and reset to waiting state | Technician / Admin |
| `/api/species/config` & `/api/species/calibrate` | `GET` / `POST` | Read or recalibrate active aquaculture species profile | Read: Public; Write: Admin |
| `/api/thresholds` | `POST` | Update safe alert bands & recalibrate LEDs immediately | Admin |
| `/api/recommendations/enhance` | `POST` | Enhance live advisories with Gemini AI | Public / Authenticated |
| `/api/pond-doctor/analyze` & `/history` | `POST` / `GET` | Run 64-token fish disease scan & inspect history | Public / Authenticated |
| `/api/bio-acoustic` | `POST` | Submit piezo/hydrophone surface-gasp & vibration metrics | Public / Authenticated |
| `/api/radar`, `/broadcast`, `/simulate-peer` | `GET` / `POST` | Federated canal-linked pond outbreak radar | Public / Authenticated |
| `/api/voice-advisory` & `/api/voice-tts` | `GET` | Multilingual spoken script & MP3 audio stream (`gTTS` / `edge-tts`) | Public |
| `/api/assistant/ask` | `POST` | Live pond Q&A co-pilot (used by Web & Android Mic FAB) | Public |
| `/api/digital-twin/simulate` | `POST` | 6-hour DO trajectory & causal counterfactual optimizer | Public |
| `/api/requirements/r2/inject`, `benchmark`, `predict-do` | `POST` | R2 fault injection, 20+20 benchmark & DO crash predictor | Technician / Admin (`inject`) |
| `/api/requirements/r3/investigate`, `followup` | `POST` | Log 4-step R3 checklist & capture `+30m` recovery reading | Farmer+ (`investigate`), Tech+ (`followup`) |
| `/api/requirements/r3/weekly-pdf` | `GET` | Download 7-Day Pond Analytics PDF (`?lang=en` or `?lang=te`) | Public |
| `/api/emergency/status`, `ack`, `test` | `GET` / `POST` | Poll siren state, acknowledge alarm, or trigger test siren | `ack`: Farmer+; `test`: Tech+ |
| `/api/telegram/*` & `/api/whatsapp/*` | `POST` | Configure, detect chat ID, and test Telegram / WhatsApp / CallMeBot | Admin |
| `/api/auth/login`, `logout`, `me` | `POST` / `GET` | Cookie session authentication | Public / Authenticated |
| `/api/r4/audit-log`, `rate-limit-probe`, `rate-limit-reset` | `GET` / `POST` | Inspect security audit logs & verify `429` throttling | Admin (`audit-log` & `reset`) |
| `/api/report`, `/mobile` | `GET` | JSON summary report & compact mobile UI | Public |

---

## 9. Android Companion App (`android_app/`, v1.6)

- **Package:** `com.pondproof.companion` · `versionCode = 7` · `versionName = "1.6"` · `minSdk = 26` · `targetSdk = 36` · `compileSdk = 37`.
- **Farmer Edition Navigation:** 5 native bottom tabs (**Dashboard**, **Analytics**, **AI Advice**, **Doctor**, **Alerts**), loading splash overlay (`webLoadingOverlay`), smooth fade animations, hardware-accelerated WebView, and `DownloadManager` integration for 7-day PDFs.
- **Voice Assistant:** Floating **Ask Pond AI** button (`SpeechRecognizer` + `RecognizerIntent` -> `POST /api/assistant/ask` -> `TextToSpeech` in active language, plus `pondproof://ask` app shortcut).
- **24/7 Guard Service (`PondGuardService`):** Foreground service polling `/api/emergency/status` every `2.5s`, maintaining a persistent live pond status notification, sending high-priority drop-out/warning notifications, and launching `EmergencyAlertActivity` (full-screen crimson/white blinking takeover over lock screen with looping alarm audio and SOS vibration) on critical events.

---

## 10. Configuration, Deployment & Testing

### Environment Variables (`.env.example`)
Copy `.env.example` to `.env` (automatic on `start_project.bat` / `start.sh`). Never commit `.env` to Git.
- **Server / Hardware:** `PONDPROOF_PORT` (`8000`), `PONDPROOF_SENSOR_MODE` (`wireless` / `wired`), `PONDPROOF_COM_PORT` (`COM7`).
- **Security:** `PONDPROOF_AUTH_SECRET`, `PONDPROOF_DEVICE_KEY`, `PONDPROOF_FARMER_PASS`, `PONDPROOF_TECH_PASS`, `PONDPROOF_ADMIN_PASS`.
- **Optional Integrations:** `GEMINI_API_KEY`, `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`, `WHATSAPP_PHONE_NUMBER_ID`, `WHATSAPP_ACCESS_TOKEN`, `WHATSAPP_RECIPIENT`, `CALLMEBOT_APIKEY`.

### Deployment Options
- **Windows:** `start_project.bat` (or `start_project.bat --wired COM7`)
- **macOS / Linux:** `chmod +x start.sh && ./start.sh`
- **Docker:** `docker compose up --build`
- **Manual Python 3.12:** `pip install -r requirements.txt` (`scikit-learn>=1.9.1,<1.10.0`) then `python -u backend/server.py`

### Verification Commands
```bash
# 1. Automated E2E & unit tests with >= 60% backend coverage gate
python -m pytest tests/test_pondproof.py -v --cov=backend --cov-report=term-missing --cov-fail-under=60

# 2. NFR performance & alert-under-1-minute benchmark
python -u tests/perf_benchmark.py
```
Latest verified results (see [docs/TEST_EVIDENCE.md](file:///c:/Users/nithi/OneDrive/Attachments/Desktop/PONDPROOF/docs/TEST_EVIDENCE.md)): **9/9 tests passed (`77.26%` coverage)**, **max alert latency `109.25 ms`**, **read burst `52.6 req/s` (`0` errors)**, and **20+20 ML benchmark `100.0%` binary / `100.0%` 4-class**.
