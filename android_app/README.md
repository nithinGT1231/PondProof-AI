# PondProof AI — Lightweight Android Companion App

A sleek, lightweight Kotlin Android application connected in real time to your **PondProof AI Laptop Server** (`http://<laptop-ip>:8000`).

## Lightweight App Views (No R1/R2 Clutter)
While your full **Website (Laptop & Mobile Browser)** retains all features including R1 & R2, the **Android Mobile App** keeps only the 4 essential field tabs:
1. **Dashboard** — Live water quality cards, status banner & telemetry trends.
2. **Analytics** — Sensor arc gauges, recovery checklist, `+30m` follow-up & Weekly PDF export.
3. **Pond Doctor** — Instant fish/shrimp & water health visual diagnosis.
4. **Alerts** — Live emergency & incident log.

## Predefined Login & Dual Roles
- Predefined accounts only (no Sign Up screen):
  - **Farmer**: `farmer@pondproof.ai` / `farmer123`
  - **Technician**: `tech@pondproof.ai` / `tech123`
- Top branded header lets you switch roles (`Farmer | Tech`) or open **Server Settings (`⚙`)** to configure your laptop IP and test the siren.

## 24/7 Lock-Screen Blinking Siren (`PondGuardService` + `EmergencyAlertActivity`)
- Polls `GET /api/emergency/status` every `2.5s` in the background.
- Wakes locked screens via `FullScreenIntent` + `setTurnScreenOn(true)`, flashes **Crimson Red ↔ White** every `380ms`, loops **Alarm** audio (`USAGE_ALARM`), and runs continuous SOS vibration until acknowledged.

## Build `.apk` in Android Studio
1. Open `android_app/` in **Android Studio** (JDK 17 + Android SDK 34).
2. Click **Build → Build Bundle(s) / APK(s) → Build APK(s)**.
3. Install `app/build/outputs/apk/debug/app-debug.apk` on your phones, connect to the same Wi-Fi/hotspot as your laptop (`python backend/server.py`), and enter `http://<laptop-ip>:8000` in Settings (`⚙`).
