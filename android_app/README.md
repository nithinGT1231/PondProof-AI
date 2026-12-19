# PondProof AI — Android App (Farmer Edition)

A sleek Kotlin Android application connected in real time to your **PondProof AI Laptop Server** (`http://<laptop-ip>:8000`), delivering **full Farmer-role feature parity** plus live lock-screen emergency alerts and Gemini voice assistant.

## Included Farmer Views & Features
1. **Login Page & Smooth Underwater Transitions** — Predefined Farmer account (`farmer@pondproof.ai` / `farmer123`) with the looping 1080p pond video backdrop and 3D underwater transition animations.
2. **Dashboard** — Live 5-probe telemetry cards, telemetry trends chart, AI suggestions, recent alerts, and quick stats.
3. **Analytics** — All 5 sensor meters, statistical breakdown table, and **Live DO & Crash Predictor (1–2h Ahead)** (without Technician diagnostics/benchmarks/classified alerts).
4. **AI Recommendations** — Live pond optimization & actionable guidance.
5. **Pond Doctor** — Fish/shrimp & water health visual diagnosis with native Android image picker support.
6. **Alerts** — Live warning/critical alert feed.
7. **Settings (via Top-Left Menu ☰)** — Language selection, HD Voice output, Guide, Emergency Siren controls, and **Smart Pond Automations**.
8. **Profile & Logout (via Top-Left Menu ☰)** — Farmer account & hardware overview plus smooth animated sign-out.

## 24/7 Lock-Screen Blinking Siren (`PondGuardService` + `EmergencyAlertActivity`)
- Polls `GET /api/emergency/status` every `2.5s` in the background.
- Wakes locked screens via `FullScreenIntent` + `setTurnScreenOn(true)`, flashes **Crimson Red ↔ White** every `380ms`, loops **Alarm** audio (`USAGE_ALARM`), and runs continuous SOS vibration until acknowledged.

## Build `.apk` in Android Studio or Gradle
1. Open `android_app/` in **Android Studio** (JDK 17 + Android SDK 36/37), or run `gradle assembleDebug` inside `android_app/`.
2. Install `app/build/outputs/apk/debug/app-debug.apk` (also copied to root `PondProof-AI.apk`) on your Android phone, connect to the same Wi-Fi/hotspot as your laptop (`python backend/server.py`), and set `http://<laptop-ip>:8000` in Settings (`⚙`).
