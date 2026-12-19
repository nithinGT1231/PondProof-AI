# PONDPROOF AI — Smart Aquaculture Monitoring & Digital Twin

PONDPROOF AI is a full-stack aquaculture water-quality monitoring, sensor-trust verification, machine learning diagnostics, and ESP32 hardware-in-the-loop (HIL) telemetry platform.

## Key Capabilities

- **5-Channel Water Quality Telemetry**: Monitors Dissolved Oxygen (`do_mg_l`), Temperature (`temp_c`), pH (`ph`), Salinity/TDS (`tds_ppt`), and Turbidity (`turbidity_ntu`) alongside light, submersion, and aerator context.
- **Sensor Trust & Fault Detection**: Detects frozen/stuck channels, out-of-range physical readings, and dry-probe conditions before triggering false emergency alarms.
- **ML Diagnostics (`ml/generate_and_train.py`)**: Combines a `RandomForestClassifier` (7 pond nature states) and an `IsolationForest` anomaly detector, with trained artifacts stored in `models/`.
- **Species Calibration & Gemini AI Advisories**: Supports species-specific safe ranges and optimal targets (`backend/gemini_calibrator.py`) with offline presets and optional Google Gemini API calibration.
- **Digital Twin & Incident Forensics**: 6-hour trajectory simulation, SQLite incident logging, and exportable reports.
- **Real-Time Alerting**: Configurable Telegram Bot (`backend/telegram_notifier.py`) and WhatsApp (`backend/whatsapp_notifier.py`) notifications.
- **ESP32 Hardware Integration (`hardware/`)**: Supports wireless Wi-Fi HTTP telemetry and wired USB-Serial bridging (`hardware/serial_bridge.py`) with 10-LED status feedback (`hardware/esp32_5knob_leds.ino`).
- **Responsive Dashboard (`frontend/`)**: Desktop web dashboard (`/`) and mobile view (`/mobile`).

## Project Structure

```text
PONDPROOF/
├── backend/
│   ├── server.py               # Tornado HTTP server & REST API
│   ├── pondproof_engine.py     # Trust engine, ML inference, digital twin & SQLite store
│   ├── gemini_calibrator.py    # Species presets & optional Gemini API calibration
│   ├── telegram_notifier.py    # Telegram Bot alert integration
│   └── whatsapp_notifier.py    # WhatsApp alert integration
├── frontend/                   # Dashboard UI (desktop + mobile) and static assets
├── hardware/
│   ├── esp32_5knob_leds.ino    # ESP32 5-knob HIL telemetry & 10-LED firmware
│   └── serial_bridge.py        # USB-Serial to HTTP telemetry bridge
├── ml/
│   └── generate_and_train.py   # Synthetic dataset generator & model training script
├── models/                     # Pre-trained joblib models & model_metadata.json
├── data/
│   └── pond_training_dataset.csv
├── tests/
│   └── test_pondproof.py       # End-to-end engine, calibration & HTTP API checks
├── start_project.bat           # Windows quick launcher (wired COM7 mode)
├── requirements.txt
├── .env.example
└── LICENSE
```

## Quick Start

1. **Create a Python environment (Python 3.12 recommended) and install dependencies:**

   ```bash
   python -m venv .venv
   # Windows PowerShell:
   .venv\Scripts\Activate.ps1
   # macOS/Linux:
   # source .venv/bin/activate

   pip install -r requirements.txt
   ```

2. **Start the server:**

   ```bash
   # Wireless / UI simulation mode (default port 8000):
   python backend/server.py

   # Or wired ESP32 USB-Serial mode (adjust COM port as needed):
   python backend/server.py --wired --com-port COM7
   ```

   Open `http://127.0.0.1:8000` in your browser (or `http://127.0.0.1:8000/mobile` on mobile).

3. **Run verification tests:**

   ```bash
   python tests/test_pondproof.py
   ```

4. **Retrain ML models (optional):**

   ```bash
   python ml/generate_and_train.py
   ```

## License

This project is licensed under the MIT License — see the [LICENSE](LICENSE) file for details.
