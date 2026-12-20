# PONDPROOF AI — Smart Aquaculture Monitoring, Fault Isolation & Mobile Alert System

**HackWithAditya 2026 · Team Mavericks (`HWA26-N6R9`) · Phase-2 Final**

PondProof AI is a full-stack smart aquaculture platform combining live 5-probe ESP32 telemetry, ML-driven sensor fault vs. real pond anomaly classification, guided farmer recovery workflows, role-based farm data security, multilingual HD voice assistance across 8 Indian aquaculture languages, and a real-time **Android Farmer Companion App** with lock-screen emergency sirens.

---

## One-Page System Architecture Diagram

```mermaid
flowchart TB
    subgraph HW["Hardware & Edge Telemetry (R1)"]
        ESP["ESP32 Microcontroller<br/>5 Analog Probes / Knobs + 10 Status LEDs"]
        SER["USB-Serial Bridge<br/>hardware/serial_bridge.py (COM7)"]
        ESP -->|"USB Serial 115200 baud"| SER
        ESP -->|"Wi-Fi HTTP POST /api/telemetry"| API
        SER -->|"HTTP POST /api/telemetry"| API
    end

    subgraph CORE["Backend Platform — Tornado Server & Python Intelligence (backend/)"]
        API["server.py (Port 8000)<br/>REST API, Validation & Static Host"]
        R4["security_r4.py (R4)<br/>PBKDF2-SHA256 Auth, Cookie Sessions,<br/>RBAC (403), Rate Limiter (429), Audit Log"]
        ENG["pondproof_engine.py (R1–R3, NFR)<br/>Dual-Pond State, R2 Trust Gate (Stuck/Drift/Spike),<br/>Linear DO Crash Predictor, R3 +30m Recovery,<br/>Digital Twin & Counterfactuals"]
        ML["ML & Vision Layer<br/>RandomForest (7 Pond States) + IsolationForest<br/>+ Pond Doctor CNN/Color Classifier"]
        GEM["gemini_calibrator.py + i18n TTS<br/>Species Calibration, Live Q&A Co-Pilot,<br/>gTTS / edge-tts Audio + ReportLab Weekly PDF"]
        DB[("SQLite Store<br/>data/pondproof.db<br/>& .env Secrets")]

        API <--> R4
        API <--> ENG
        ENG <--> ML
        API <--> GEM
        R4 <--> DB
        ENG <--> DB
    end

    subgraph CLIENTS["Farmer, Technician & External Alerts (R3, R5, Mobile)"]
        WEB["Responsive Web App (frontend/)<br/>Farmer View & Technician View<br/>EN / TE / HI / TA / KN / ML / BN / OR · 360px Mobile"]
        APK["Android Companion APK (Farmer Edition)<br/>5 Bottom Tabs, Gemini Mic Voice,<br/>Persistent Live Status + Lock-Screen Siren"]
        NOTIF["External Notifications & Exports<br/>WhatsApp (CallMeBot / Meta),<br/>Telegram Bot & ReportLab Weekly PDF"]

        API <--> WEB
        API <--> APK
        ENG --> NOTIF
    end
```

---

## Phase-2 Requirements Coverage (R1–R5 & NFR)

| Requirement | Implementation Summary | Key Modules |
|---|---|---|
| **R1 · Live Pond Sensing** | Reads DO, pH, Temperature, Salinity/TDS, and Turbidity from ESP32 (`esp32_5knob_leds.ino` via USB `COM7` or Wi-Fi); side-by-side Dual-Pond live vs. reference telemetry + sub-second threshold alerts. | `hardware/`, `backend/pondproof_engine.py` |
| **R2 · Fault vs. Real Anomaly** | Separates **Stuck**, **Drifting**, and **Spiking** sensor faults from true biological pond problems (`Freshwater Dilution`, `Thermal Stress`, `Nighttime DO Crash`, `Algal Bloom`). Includes deterministic **20+20 benchmark** (`100%` binary / `100%` 4-class) and **1–2h ahead Nighttime DO Crash Predictor**. | `backend/pondproof_engine.py`, `ml/` |
| **R3 · Guided Investigation & PDF** | Anomaly-specific 4-step checklists (`Aerator`, `Feeding`, `Water Exchange`, `Verification`) in English & Telugu, `+30 min` follow-up recovery logging, and downloadable **ReportLab Weekly PDF** summaries. | `backend/pondproof_engine.py`, `backend/server.py` |
| **R4 · RBAC & Farm Security** | `farmer`, `technician`, and `admin` roles with **403 Forbidden** enforcement, strict input validation (**400**), endpoint burst rate limiting (**429**), salted PBKDF2-SHA256 password hashing, `.env` secret isolation, and **Admin-only Critical Action Audit Log**. UI cleanly splits **Farmer** vs. **Technician** views. | `backend/security_r4.py`, `backend/server.py` |
| **R5 · Multilingual & Mobile A11y** | Full UI & **HD Voice TTS** (`gTTS` / `edge-tts`) across English, Telugu, Hindi (+ Tamil, Kannada, Malayalam, Bengali, Odia), bold Indic Noto Sans typography, zero horizontal scroll at `360px`, interactive 4-step onboarding guide, plus native **Android Farmer Companion APK** (`PondProof-AI.apk`) with live notifications & emergency siren. | `frontend/i18n_r5.js`, `android_app/` |
| **NFR · Perf, Tests & One-Cmd Setup** | Sub-second E2E alerts (`max 109.25 ms` < 60s target), `77.26%` automated backend test coverage (`pytest-cov` >= 60% rule), E2E HTTP/UI integration tests, `Dockerfile` + `docker-compose.yml`, and `start_project.bat` / `start.sh`. | `tests/test_pondproof.py`, `tests/perf_benchmark.py`, `docker-compose.yml` |

---

## One-Command Setup & Run Steps

### Option 1 — Docker Compose (Clean Machine, Any OS)

```bash
docker compose up --build
```
Open `http://127.0.0.1:8000` in your browser.

### Option 2 — Windows One-Command Launcher

Double-click **`start_project.bat`** or run in PowerShell/CMD:
```bat
start_project.bat
```
For wired ESP32 USB-Serial (`COM7`):
```bat
start_project.bat --wired COM7
```
*(Automatically creates `.env`, sets up `.venv`, installs `requirements.txt`, and launches the server on port `8000`.)*

### Option 3 — macOS / Linux One-Command Launcher

```bash
chmod +x start.sh && ./start.sh
```

### Option 4 — Manual Python Setup

```bash
python -m venv .venv
# Windows PowerShell: .venv\Scripts\Activate.ps1
# macOS/Linux:        source .venv/bin/activate
pip install -r requirements.txt
python -u backend/server.py
```

---

## Environment Variables (`.env.example`)

Copy `.env.example` to `.env` (automatic when using `start_project.bat` / `start.sh`). **Never commit `.env` to Git.**

| Variable | Default | Purpose |
|---|---|---|
| `PONDPROOF_PORT` | `8000` | HTTP server port |
| `PONDPROOF_SENSOR_MODE` | `wireless` | `wireless` (HTTP telemetry) or `wired` (USB serial) |
| `PONDPROOF_COM_PORT` | `COM7` | Serial port for wired ESP32 bridge |
| `PONDPROOF_AUTH_SECRET` | *(auto-generated)* | Secret key for signing `pondproof_session` cookies |
| `PONDPROOF_DEVICE_KEY` | *(empty)* | Optional `X-Device-Key` shared secret for ESP32 `/api/telemetry` |
| `PONDPROOF_FARMER_PASS` | `farmer123` | Predefined password for `farmer@pondproof.ai` |
| `PONDPROOF_TECH_PASS` | `tech123` | Predefined password for `tech@pondproof.ai` |
| `PONDPROOF_ADMIN_PASS` | `admin123` | Predefined password for `admin@pondproof.ai` |
| `GEMINI_API_KEY` | *(empty)* | Optional Google Gemini key for species calibration & voice co-pilot |
| `TELEGRAM_BOT_TOKEN` | *(empty)* | Telegram Bot token for free 24/7 pond alerts |
| `TELEGRAM_CHAT_ID` | *(empty)* | Destination Telegram chat ID |
| `WHATSAPP_PHONE_NUMBER_ID` | *(empty)* | Meta WhatsApp Cloud API phone ID |
| `WHATSAPP_ACCESS_TOKEN` | *(empty)* | Meta WhatsApp Cloud API bearer token |
| `WHATSAPP_RECIPIENT` | *(empty)* | Alert recipient phone number with country code |
| `CALLMEBOT_APIKEY` | *(empty)* | Free 24/7 CallMeBot WhatsApp API key |

---

## Test, Coverage & Performance Commands

1. **Run full R1–R5 E2E & unit verification suite (one command):**
   ```bash
   python -u tests/test_pondproof.py
   ```
2. **Run automated test suite with backend coverage enforcement (`>= 60%`):**
   ```bash
   python -m pytest tests/test_pondproof.py -v --cov=backend --cov-report=term-missing --cov-fail-under=60
   ```
3. **Run NFR performance & alert-under-1-minute benchmark:**
   ```bash
   python -u tests/perf_benchmark.py
   ```

See [docs/PROJECT_DOCUMENTATION.md](docs/PROJECT_DOCUMENTATION.md) for full architecture, hardware, ML, RBAC, REST API, and Android documentation, and [docs/TEST_EVIDENCE.md](docs/TEST_EVIDENCE.md) for measured coverage (`77.26%`), alert latency (`54.87 ms – 109.25 ms`), and burst throughput (`52.6 req/s`).

---

## Android Companion App (Farmer Edition — `PondProof-AI.apk`)

- Located in `android_app/` with pre-built root APK [PondProof-AI.apk](PondProof-AI.apk) (`v1.6`, `versionCode 7`).
- Mirrors the **Farmer role** across 5 bottom tabs (**Dashboard**, **Analytics**, **AI Advice**, **Doctor**, **Alerts**), includes the looping 1080p Login screen, Gemini **Ask Pond AI** live microphone dialog, **persistent live pond status notification**, **drop-out issue/recommendation alerts**, and **24/7 lock-screen blinking Emergency Siren** (`PondGuardService` + `EmergencyAlertActivity`).
- Connect to the same Wi-Fi/hotspot as your laptop and enter `http://<laptop-lan-ip>:8000` in **⚙ Settings**.

---

## Project Structure

```text
PONDPROOF/
├── backend/                  # Tornado server, ML/R1-R3 engine, R4 RBAC/audit, Gemini, PDF & notifiers
├── frontend/                 # Responsive web UI (Farmer + Technician roles, EN/TE/HI/TA/KN/ML/BN/OR)
├── android_app/              # Native Kotlin Android companion app (Farmer Edition)
├── hardware/                 # ESP32 5-knob HIL firmware & USB-Serial bridge
├── ml/ & models/             # RandomForest, IsolationForest, Soft Sensors & Pond Doctor models
├── tests/                    # End-to-end tests (test_pondproof.py) & NFR benchmark (perf_benchmark.py)
├── docs/
│   ├── PROJECT_DOCUMENTATION.md  # Full technical, API, hardware, ML & Android documentation
│   └── TEST_EVIDENCE.md          # Measured pytest-cov & NFR latency/throughput evidence
├── Dockerfile                # Container image for one-command deployment
├── docker-compose.yml        # One-command containerized launch (`docker compose up`)
├── start_project.bat         # Windows one-command setup & launcher
├── start.sh                  # Linux/macOS one-command setup & launcher
├── requirements.txt          # Python + pytest-cov dependencies
└── PondProof-AI.apk          # Pre-built Android Farmer Companion APK (v1.6)
```

---

## 3-Minute Demo Video Recording Guide (MC-4 Final Checklist)

1. **`0:00 – 0:25` · One-Command Start & Login:** Launch `start_project.bat` (or `docker compose up`), open `http://127.0.0.1:8000`, highlight the Farmer login UI, and sign in as Technician (`tech@pondproof.ai`) first to show full diagnostics.
2. **`0:25 – 0:55` · R1 Live Dual-Pond Sensing:** Show Pond 1 (ESP32 live stream) alongside Pond 2 (simulated reference). Lower pH below `7.4` (simulating vinegar drop) and show the immediate sub-second alert.
3. **`0:55 – 1:30` · R2 Fault vs. Anomaly + DO Crash Predictor:** On **Analytics**, inject Stuck / Drift / Spike faults vs. Night DO Crash & Algal Bloom, click **Run 20+20 Test Stream** (`100%` pass >= 80% rule), and show the **Live DO & Crash Predictor** lead-time chart.
4. **`1:30 – 2:00` · R3 Guided Investigation & ReportLab PDF:** Complete the 4-step checklist in English/Telugu, capture the `+30m` recovery reading, and open the generated **Weekly PDF** report.
5. **`2:00 – 2:25` · R4 Security (RBAC, Rate Limit, Audit Log):** Show Technician getting `403` on Admin-only endpoints, trigger `429` burst rate limiting, then sign in as `admin@pondproof.ai` to inspect the **Critical Action Audit Log**.
6. **`2:25 – 3:00` · R5 Multilingual + Android Farmer App + NFR:** Switch UI to **Telugu / Hindi**, trigger HD **Listen** speech & replay the 4-step **Guide**, show `360px` mobile view + **Android Farmer APK** live notifications & blinking siren, and show `pytest --cov=backend` (`77.26%`) + `perf_benchmark.py` (`~109 ms` max alert latency).

## License

MIT License — see [LICENSE](LICENSE).
