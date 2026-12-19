"""PONDPROOF AI — Tornado Web Server & REST API.

Serves the responsive frontend (laptop + mobile) and exposes JSON endpoints for:
  - 5-knob telemetry ingestion (from ESP32 or UI sliders) + LED state return
  - Manual Entry context overrides (Light, Submersion, Aerator, Fault Injection)
  - Evaluator Scenarios 1-4
  - Digital Twin 6-hour simulation
  - Incident Report export
"""

from __future__ import annotations

import argparse
import atexit
import json
import os
import socket
import subprocess
import sys
import threading
from pathlib import Path
from typing import Any

import tornado.ioloop
import tornado.web

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from backend.frontier_features import (
    BioAcousticAnalyzer,
    FederatedOutbreakRadar,
    SUPPORTED_VOICE_LANGUAGES,
    build_voice_advisory,
)
from backend.pond_doctor import PondDoctorAnalyzer, generate_sample_specimen
from backend.pondproof_engine import CHANNELS, PondProofEngine
from backend.telegram_notifier import TelegramNotifier
from backend.whatsapp_notifier import MetaWhatsAppNotifier

FRONTEND_DIR = ROOT_DIR / "frontend"
SERIAL_BRIDGE_SCRIPT = ROOT_DIR / "hardware" / "serial_bridge.py"


class SensorConnectionManager:
    """Manages Wired (USB COM serial_bridge.py) vs Wireless (Wi-Fi ESP32 HTTP) mode."""

    def __init__(self, default_port: str = "COM7") -> None:
        self._lock = threading.Lock()
        self.mode: str = "wireless"
        self.port: str = default_port
        self._proc: subprocess.Popen[str] | None = None
        self.last_error: str | None = None
        atexit.register(self._stop_proc_unlocked)

    def _stop_proc_unlocked(self) -> None:
        if self._proc is not None and self._proc.poll() is None:
            self._proc.terminate()
            try:
                self._proc.wait(timeout=3.0)
            except subprocess.TimeoutExpired:
                self._proc.kill()
        self._proc = None

    def set_mode(self, mode: str, port: str | None = None) -> dict[str, Any]:
        normalized = mode.strip().lower()
        if normalized not in ("wired", "wireless"):
            raise ValueError("mode must be 'wired' or 'wireless'")

        with self._lock:
            target_port = (port or self.port or "COM7").strip() or "COM7"
            self.last_error = None

            if normalized == "wireless":
                self._stop_proc_unlocked()
                self.mode = "wireless"
                self.port = target_port
            else:
                already_running = (
                    self._proc is not None
                    and self._proc.poll() is None
                    and self.mode == "wired"
                    and self.port == target_port
                )
                if not already_running:
                    self._stop_proc_unlocked()
                    try:
                        self._proc = subprocess.Popen(
                            [sys.executable, str(SERIAL_BRIDGE_SCRIPT), "--port", target_port],
                            cwd=str(ROOT_DIR),
                            stdout=subprocess.DEVNULL,
                            stderr=subprocess.PIPE,
                            text=True,
                        )
                    except OSError as exc:
                        self.last_error = str(exc)
                        self._proc = None
                self.mode = "wired"
                self.port = target_port

        return self.status()

    def status(self) -> dict[str, Any]:
        with self._lock:
            running = self._proc is not None and self._proc.poll() is None
            if self._proc is not None and not running and self.mode == "wired":
                err_text = ""
                if self._proc.stderr is not None:
                    try:
                        err_text = self._proc.stderr.read().strip()
                    except Exception:
                        err_text = ""
                if err_text:
                    self.last_error = err_text.splitlines()[-1]
                elif self._proc.returncode not in (None, 0):
                    self.last_error = f"Serial bridge exited with code {self._proc.returncode}"
                self._proc = None

            port = int(os.environ.get("PONDPROOF_PORT", "8000"))
            lan_ip = _get_lan_ip()
            return {
                "ok": True,
                "mode": self.mode,
                "port": self.port,
                "running": running,
                "pid": self._proc.pid if running and self._proc is not None else None,
                "last_error": self.last_error,
                "telemetry_url": f"http://{lan_ip}:{port}/api/telemetry",
            }


class BaseAPIHandler(tornado.web.RequestHandler):
    def set_default_headers(self) -> None:
        self.set_header("Content-Type", "application/json; charset=utf-8")
        self.set_header("Access-Control-Allow-Origin", "*")
        self.set_header("Access-Control-Allow-Headers", "Content-Type")
        self.set_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")

    def options(self, *_args: Any) -> None:
        self.set_status(204)
        self.finish()

    def read_json(self) -> dict[str, Any]:
        if not self.request.body:
            return {}
        return json.loads(self.request.body.decode("utf-8"))

    def write_json(self, payload: Any, status: int = 200) -> None:
        self.set_status(status)
        self.write(json.dumps(payload))


class HealthHandler(BaseAPIHandler):
    def get(self) -> None:
        port = int(os.environ.get("PONDPROOF_PORT", "8000"))
        lan_ip = _get_lan_ip()
        self.write_json(
            {
                "status": "ok",
                "service": "PONDPROOF AI",
                "lan_ip": lan_ip,
                "port": port,
                "mobile_url": f"http://{lan_ip}:{port}/mobile",
            }
        )


class StateHandler(BaseAPIHandler):
    def initialize(
        self,
        engine: PondProofEngine,
        pond_doctor: PondDoctorAnalyzer | None = None,
        bio_acoustic: BioAcousticAnalyzer | None = None,
        radar: FederatedOutbreakRadar | None = None,
    ) -> None:
        self.engine = engine
        self.pond_doctor = pond_doctor
        self.bio_acoustic = bio_acoustic
        self.radar = radar

    def get(self) -> None:
        port = int(os.environ.get("PONDPROOF_PORT", "8000"))
        lan_ip = _get_lan_ip()
        state = self.engine.get_state()
        state["server_info"] = {
            "lan_ip": lan_ip,
            "port": port,
            "mobile_url": f"http://{lan_ip}:{port}/mobile",
        }
        if self.bio_acoustic is not None:
            state["bio_acoustic"] = self.bio_acoustic.get_state()
        if self.pond_doctor is not None:
            state["pond_doctor_latest"] = self.pond_doctor.get_latest()
        if self.radar is not None:
            state["radar"] = self.radar.get_radar_state()
        state["r1_ponds"] = self.engine.get_r1_dual_pond_state()
        state["r2_state"] = self.engine.get_r2_state()
        state["r3_state"] = self.engine.get_r3_state()
        state["voice_languages"] = SUPPORTED_VOICE_LANGUAGES
        self.write_json(state)


class TelemetryHandler(BaseAPIHandler):
    def initialize(
        self,
        engine: PondProofEngine,
        notifier: MetaWhatsAppNotifier | None = None,
        telegram_notifier: TelegramNotifier | None = None,
    ) -> None:
        self.engine = engine
        self.notifier = notifier
        self.telegram_notifier = telegram_notifier

    def post(self) -> None:
        try:
            payload = self.read_json()
            snapshot = self.engine.ingest_reading(payload)
            if self.notifier is not None:
                self.notifier.maybe_notify_async(snapshot)
            if self.telegram_notifier is not None:
                self.telegram_notifier.maybe_notify_async(snapshot)
            meta = self.engine.get_channel_meta()
            safe_min = [meta[ch]["safe"][0] for ch in CHANNELS]
            safe_max = [meta[ch]["safe"][1] for ch in CHANNELS]
            if payload.get("compact"):
                self.write_json(
                    {
                        "ok": True,
                        "led_states": snapshot["led_states"],
                        "safe_min": safe_min,
                        "safe_max": safe_max,
                    }
                )
            else:
                self.write_json(
                    {
                        "ok": True,
                        "led_states": snapshot["led_states"],
                        "safe_min": safe_min,
                        "safe_max": safe_max,
                        "snapshot": snapshot,
                    }
                )
        except (ValueError, KeyError, json.JSONDecodeError) as exc:
            self.write_json({"ok": False, "error": str(exc)}, status=400)


class ManualControlsHandler(BaseAPIHandler):
    def initialize(self, engine: PondProofEngine) -> None:
        self.engine = engine

    def post(self) -> None:
        try:
            payload = self.read_json()
            snapshot = self.engine.update_manual_controls(payload)
            self.write_json({"ok": True, "snapshot": snapshot})
        except (ValueError, KeyError, json.JSONDecodeError) as exc:
            self.write_json({"ok": False, "error": str(exc)}, status=400)


class ScenarioHandler(BaseAPIHandler):
    def initialize(self, engine: PondProofEngine) -> None:
        self.engine = engine

    def post(self, scenario_id: str) -> None:
        valid = {
            "scenario_1_normal",
            "scenario_2_sensor_fault",
            "scenario_3_incident",
            "scenario_4_digital_twin",
        }
        if scenario_id not in valid:
            self.write_json({"ok": False, "error": f"Unknown scenario: {scenario_id}"}, status=404)
            return
        snapshot = self.engine.run_scenario(scenario_id)
        self.write_json({"ok": True, "snapshot": snapshot, "state": self.engine.get_state()})


class DigitalTwinHandler(BaseAPIHandler):
    def initialize(self, engine: PondProofEngine) -> None:
        self.engine = engine

    def post(self) -> None:
        try:
            payload = self.read_json()
            result = self.engine.simulate_digital_twin(payload)
            self.write_json({"ok": True, **result})
        except (ValueError, KeyError, json.JSONDecodeError) as exc:
            self.write_json({"ok": False, "error": str(exc)}, status=400)


class ReportHandler(BaseAPIHandler):
    def initialize(self, engine: PondProofEngine) -> None:
        self.engine = engine

    def get(self) -> None:
        self.write_json(self.engine.get_incident_report())


class ResetReadingsHandler(BaseAPIHandler):
    def initialize(self, engine: PondProofEngine) -> None:
        self.engine = engine

    def post(self) -> None:
        state = self.engine.reset_live_readings()
        self.write_json({"ok": True, "snapshot": state})


class WhatsAppConfigHandler(BaseAPIHandler):
    def initialize(self, notifier: MetaWhatsAppNotifier) -> None:
        self.notifier = notifier

    def get(self) -> None:
        self.write_json({"ok": True, "config": self.notifier.get_config(mask_token=True)})

    def post(self) -> None:
        try:
            payload = self.read_json()
            cfg = self.notifier.update_config(payload)
            self.write_json({"ok": True, "config": cfg})
        except (ValueError, KeyError, json.JSONDecodeError) as exc:
            self.write_json({"ok": False, "error": str(exc)}, status=400)


class WhatsAppTestHandler(BaseAPIHandler):
    def initialize(self, engine: PondProofEngine, notifier: MetaWhatsAppNotifier) -> None:
        self.engine = engine
        self.notifier = notifier

    def post(self) -> None:
        try:
            payload = self.read_json()
            if payload:
                self.notifier.update_config(payload)
            latest = self.engine.latest_state
            if latest and latest.get("has_live_data") and latest.get("readings"):
                msg = self.notifier._format_alert_text(latest, ["Test Alert from PONDPROOF AI"])
            else:
                msg = (
                    "✅ *PONDPROOF AI WhatsApp Connected!*\n"
                    "Official Meta Cloud API is linked and ready to send live pond alerts."
                )
            result = self.notifier.send_message(msg, trigger="manual_test")
            status_code = 200 if result.get("ok") else 400
            self.write_json({**result, "last_delivery": self.notifier.last_delivery}, status=status_code)
        except (ValueError, KeyError, json.JSONDecodeError) as exc:
            self.write_json({"ok": False, "error": str(exc)}, status=400)


class SpeciesConfigHandler(BaseAPIHandler):
    def initialize(self, engine: PondProofEngine) -> None:
        self.engine = engine

    def get(self) -> None:
        self.write_json(
            {
                "ok": True,
                "config": self.engine.calibrator.get_config(mask_key=True),
                "presets": self.engine.calibrator.list_presets(),
                "channel_meta": self.engine.get_channel_meta(),
            }
        )


class SpeciesCalibrateHandler(BaseAPIHandler):
    def initialize(
        self,
        engine: PondProofEngine,
        notifier: MetaWhatsAppNotifier | None = None,
        telegram_notifier: TelegramNotifier | None = None,
    ) -> None:
        self.engine = engine
        self.notifier = notifier
        self.telegram_notifier = telegram_notifier

    def post(self) -> None:
        try:
            payload = self.read_json()
            cfg = self.engine.recalibrate_species(payload)
            if self.notifier is not None and cfg.get("recommended_thresholds"):
                self.notifier.update_config({"thresholds": cfg["recommended_thresholds"]})
            if self.telegram_notifier is not None and cfg.get("recommended_thresholds"):
                self.telegram_notifier.update_config({"thresholds": cfg["recommended_thresholds"]})
            self.write_json(
                {
                    "ok": True,
                    "config": cfg,
                    "channel_meta": self.engine.get_channel_meta(),
                    "state": self.engine.get_state(),
                }
            )
        except (ValueError, KeyError, json.JSONDecodeError) as exc:
            self.write_json({"ok": False, "error": str(exc)}, status=400)


class EnhanceRecommendationsHandler(BaseAPIHandler):
    def initialize(self, engine: PondProofEngine) -> None:
        self.engine = engine

    def post(self) -> None:
        try:
            enhanced = self.engine.enhance_recommendations_now()
            self.write_json(
                {
                    "ok": True,
                    "enhanced": enhanced,
                    "state": self.engine.get_state(),
                }
            )
        except Exception as exc:
            self.write_json({"ok": False, "error": str(exc)}, status=400)


class ThresholdsHandler(BaseAPIHandler):
    def initialize(
        self,
        engine: PondProofEngine,
        notifier: MetaWhatsAppNotifier | None = None,
        telegram_notifier: TelegramNotifier | None = None,
    ) -> None:
        self.engine = engine
        self.notifier = notifier
        self.telegram_notifier = telegram_notifier

    def post(self) -> None:
        try:
            payload = self.read_json()
            thresholds = payload.get("thresholds") or payload
            cfg = self.engine.update_thresholds(thresholds)
            if self.notifier is not None and cfg.get("recommended_thresholds"):
                self.notifier.update_config({"thresholds": cfg["recommended_thresholds"]})
            if self.telegram_notifier is not None and cfg.get("recommended_thresholds"):
                self.telegram_notifier.update_config({"thresholds": cfg["recommended_thresholds"]})
            self.write_json(
                {
                    "ok": True,
                    "config": cfg,
                    "channel_meta": self.engine.get_channel_meta(),
                    "state": self.engine.get_state(),
                }
            )
        except (ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
            self.write_json({"ok": False, "error": str(exc)}, status=400)


class TelegramConfigHandler(BaseAPIHandler):
    def initialize(self, telegram_notifier: TelegramNotifier) -> None:
        self.telegram_notifier = telegram_notifier

    def get(self) -> None:
        self.write_json({"ok": True, "config": self.telegram_notifier.get_config(mask_token=True)})

    def post(self) -> None:
        try:
            payload = self.read_json()
            cfg = self.telegram_notifier.update_config(payload)
            self.write_json({"ok": True, "config": cfg})
        except (ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
            self.write_json({"ok": False, "error": str(exc)}, status=400)


class TelegramDetectChatHandler(BaseAPIHandler):
    def initialize(self, telegram_notifier: TelegramNotifier) -> None:
        self.telegram_notifier = telegram_notifier

    def post(self) -> None:
        try:
            payload = self.read_json()
            token = str(payload.get("bot_token") or "").strip()
            result = self.telegram_notifier.detect_chat_id(override_token=token)
            status = 200 if result.get("ok") else 400
            self.write_json(
                {**result, "config": self.telegram_notifier.get_config(mask_token=True)},
                status=status,
            )
        except (ValueError, KeyError, json.JSONDecodeError) as exc:
            self.write_json({"ok": False, "error": str(exc)}, status=400)


class TelegramTestHandler(BaseAPIHandler):
    def initialize(self, engine: PondProofEngine, telegram_notifier: TelegramNotifier) -> None:
        self.engine = engine
        self.telegram_notifier = telegram_notifier

    def post(self) -> None:
        try:
            payload = self.read_json()
            if payload:
                self.telegram_notifier.update_config(payload)
            latest = self.engine.latest_state
            if latest and latest.get("has_live_data") and latest.get("readings"):
                msg = self.telegram_notifier._format_alert_html(latest, ["Test Alert from PONDPROOF AI"])
            else:
                msg = (
                    "✅ <b>PONDPROOF AI Telegram Connected!</b>\n"
                    "Free 24/7 pond alerts are active with no 24-hour expiration."
                )
            result = self.telegram_notifier.send_message(msg, trigger="manual_test")
            status_code = 200 if result.get("ok") else 400
            self.write_json(
                {**result, "last_delivery": self.telegram_notifier.last_delivery},
                status=status_code,
            )
        except (ValueError, KeyError, json.JSONDecodeError) as exc:
            self.write_json({"ok": False, "error": str(exc)}, status=400)


class LiveStaticFileHandler(tornado.web.StaticFileHandler):
    def set_extra_headers(self, path: str) -> None:
        if path.endswith(".html") or path == "" or path.endswith("index.html"):
            self.set_header("Cache-Control", "no-store, no-cache, must-revalidate, max-age=0")


class SensorConnectionHandler(BaseAPIHandler):
    def initialize(self, connection_manager: SensorConnectionManager) -> None:
        self.connection_manager = connection_manager

    def get(self) -> None:
        self.write_json(self.connection_manager.status())

    def post(self) -> None:
        try:
            payload = self.read_json()
            mode = str(payload.get("mode", "wireless"))
            port = payload.get("port")
            result = self.connection_manager.set_mode(mode, str(port) if port else None)
            self.write_json(result)
        except (ValueError, json.JSONDecodeError) as exc:
            self.write_json({"ok": False, "error": str(exc)}, status=400)


class MobilePageHandler(tornado.web.RequestHandler):
    def get(self) -> None:
        self.set_header("Content-Type", "text/html; charset=utf-8")
        self.set_header("Cache-Control", "no-store, no-cache, must-revalidate, max-age=0")
        self.write((FRONTEND_DIR / "mobile.html").read_text(encoding="utf-8"))


class PondDoctorAnalyzeHandler(BaseAPIHandler):
    def initialize(self, engine: PondProofEngine, pond_doctor: PondDoctorAnalyzer) -> None:
        self.engine = engine
        self.pond_doctor = pond_doctor

    def post(self) -> None:
        try:
            payload = self.read_json()
            raw_img_b64 = payload.get("image_base64")
            is_uploaded_photo = bool(raw_img_b64)
            img_b64 = raw_img_b64
            if not img_b64 and payload.get("specimen_type"):
                img_b64 = generate_sample_specimen(str(payload["specimen_type"]))

            pond_state = self.engine.get_state()
            gemini_result: dict[str, Any] | None = None
            gemini_error = ""
            if is_uploaded_photo and payload.get("use_gemini", True):
                try:
                    gemini_result = self.engine.calibrator.diagnose_fish_image(
                        str(raw_img_b64),
                        pond_state=pond_state,
                    )
                except Exception as exc:
                    gemini_error = str(exc)

            result = self.pond_doctor.analyze_image(
                image_input=img_b64,
                pond_state=pond_state,
                fish_species=str(payload.get("fish_species") or ""),
                notes=str(payload.get("notes") or ""),
                gemini_result=gemini_result,
                gemini_error=gemini_error,
            )
            self.write_json({"ok": True, "result": result})
        except (ValueError, KeyError, json.JSONDecodeError, OSError) as exc:
            self.write_json({"ok": False, "error": str(exc)}, status=400)


class PondDoctorHistoryHandler(BaseAPIHandler):
    def initialize(self, pond_doctor: PondDoctorAnalyzer) -> None:
        self.pond_doctor = pond_doctor

    def get(self) -> None:
        scans = self.pond_doctor.get_history(limit=10)
        self.write_json(
            {
                "ok": True,
                "latest": scans[0] if scans else None,
                "scans": scans,
                "model_info": self.pond_doctor.metadata,
            }
        )


class BioAcousticHandler(BaseAPIHandler):
    def initialize(self, bio_acoustic: BioAcousticAnalyzer) -> None:
        self.bio_acoustic = bio_acoustic

    def get(self) -> None:
        self.write_json({"ok": True, "bio_acoustic": self.bio_acoustic.get_state()})

    def post(self) -> None:
        try:
            payload = self.read_json()
            state = self.bio_acoustic.ingest(payload)
            self.write_json({"ok": True, "bio_acoustic": state})
        except (ValueError, TypeError, json.JSONDecodeError) as exc:
            self.write_json({"ok": False, "error": str(exc)}, status=400)


class RadarHandler(BaseAPIHandler):
    def initialize(self, radar: FederatedOutbreakRadar) -> None:
        self.radar = radar

    def get(self) -> None:
        self.write_json({"ok": True, "radar": self.radar.get_radar_state()})


class RadarBroadcastHandler(BaseAPIHandler):
    def initialize(
        self,
        engine: PondProofEngine,
        pond_doctor: PondDoctorAnalyzer,
        radar: FederatedOutbreakRadar,
    ) -> None:
        self.engine = engine
        self.pond_doctor = pond_doctor
        self.radar = radar

    def post(self) -> None:
        radar_state = self.radar.broadcast_local(
            self.engine.latest_state,
            self.pond_doctor.get_latest(),
        )
        self.write_json({"ok": True, "radar": radar_state})


class RadarSimulatePeerHandler(BaseAPIHandler):
    def initialize(self, radar: FederatedOutbreakRadar) -> None:
        self.radar = radar

    def post(self) -> None:
        try:
            payload = self.read_json()
            scenario = str(payload.get("scenario") or "upstream_bloom_crash")
            radar_state = self.radar.simulate_peer_outbreak(scenario)
            self.write_json({"ok": True, "radar": radar_state})
        except (ValueError, json.JSONDecodeError) as exc:
            self.write_json({"ok": False, "error": str(exc)}, status=400)


class VoiceAdvisoryHandler(BaseAPIHandler):
    def initialize(
        self,
        engine: PondProofEngine,
        pond_doctor: PondDoctorAnalyzer,
        radar: FederatedOutbreakRadar,
    ) -> None:
        self.engine = engine
        self.pond_doctor = pond_doctor
        self.radar = radar

    def get(self) -> None:
        lang = self.get_argument("lang", "en")
        advisory = build_voice_advisory(
            self.engine.get_state(),
            lang=lang,
            pond_doctor_latest=self.pond_doctor.get_latest(),
            radar_state=self.radar.get_radar_state(),
        )
        self.write_json({"ok": True, "languages": SUPPORTED_VOICE_LANGUAGES, **advisory})

    def post(self) -> None:
        try:
            payload = self.read_json()
            lang = str(payload.get("lang") or "en")
            advisory = build_voice_advisory(
                self.engine.get_state(),
                lang=lang,
                pond_doctor_latest=self.pond_doctor.get_latest(),
                radar_state=self.radar.get_radar_state(),
            )
            self.write_json({"ok": True, "languages": SUPPORTED_VOICE_LANGUAGES, **advisory})
        except (ValueError, json.JSONDecodeError) as exc:
            self.write_json({"ok": False, "error": str(exc)}, status=400)


class R2InjectHandler(BaseAPIHandler):
    def initialize(self, engine: PondProofEngine) -> None:
        self.engine = engine

    def post(self) -> None:
        try:
            payload = self.read_json()
            event_type = str(payload.get("event_type") or "reset")
            snapshot = self.engine.inject_r2_demo_event(event_type)
            self.write_json({"ok": True, "snapshot": snapshot, "r2_state": self.engine.get_r2_state()})
        except (ValueError, KeyError, json.JSONDecodeError) as exc:
            self.write_json({"ok": False, "error": str(exc)}, status=400)


class R2BenchmarkHandler(BaseAPIHandler):
    def initialize(self, engine: PondProofEngine) -> None:
        self.engine = engine

    def post(self) -> None:
        benchmark = self.engine.run_r2_benchmark()
        self.write_json({"ok": True, "benchmark": benchmark, "r2_state": self.engine.get_r2_state()})


class R2PredictDoHandler(BaseAPIHandler):
    def initialize(self, engine: PondProofEngine) -> None:
        self.engine = engine

    def post(self) -> None:
        try:
            payload = self.read_json()
        except json.JSONDecodeError:
            payload = {}
        mode = str((payload or {}).get("mode") or "auto")
        prediction = self.engine.predict_r2_nighttime_do_crash(mode=mode)
        self.write_json({"ok": True, "prediction": prediction, "r2_state": self.engine.get_r2_state()})


class R3InvestigateHandler(BaseAPIHandler):
    def initialize(self, engine: PondProofEngine) -> None:
        self.engine = engine

    def post(self) -> None:
        try:
            payload = self.read_json()
            out = self.engine.log_r3_investigation(payload)
            self.write_json({"ok": True, **out})
        except (ValueError, KeyError, json.JSONDecodeError) as exc:
            self.write_json({"ok": False, "error": str(exc)}, status=400)


class R3FollowupHandler(BaseAPIHandler):
    def initialize(self, engine: PondProofEngine) -> None:
        self.engine = engine

    def post(self) -> None:
        try:
            payload = self.read_json()
            out = self.engine.record_r3_followup(payload)
            self.write_json({"ok": True, **out})
        except (ValueError, KeyError, json.JSONDecodeError) as exc:
            self.write_json({"ok": False, "error": str(exc)}, status=400)


class R3WeeklyPdfHandler(tornado.web.RequestHandler):
    def initialize(self, engine: PondProofEngine) -> None:
        self.engine = engine

    def get(self) -> None:
        pdf_bytes = self.engine.generate_r3_weekly_pdf()
        self.set_header("Content-Type", "application/pdf")
        self.set_header("Content-Disposition", 'attachment; filename="pondproof_weekly_report.pdf"')
        self.set_header("Cache-Control", "no-store")
        self.write(pdf_bytes)


class EmergencyStatusHandler(BaseAPIHandler):
    def initialize(self, engine: PondProofEngine) -> None:
        self.engine = engine

    def get(self) -> None:
        self.write_json({"ok": True, **self.engine.get_emergency_status()})


class EmergencyAckHandler(BaseAPIHandler):
    def initialize(self, engine: PondProofEngine) -> None:
        self.engine = engine

    def post(self) -> None:
        try:
            payload = self.read_json() if self.request.body else {}
        except (ValueError, json.JSONDecodeError):
            payload = {}
        inc_id = payload.get("incident_id")
        status = self.engine.acknowledge_emergency(int(inc_id) if inc_id is not None else None)
        self.write_json({"ok": True, **status})


class EmergencyTestHandler(BaseAPIHandler):
    def initialize(self, engine: PondProofEngine) -> None:
        self.engine = engine

    def post(self) -> None:
        status = self.engine.trigger_test_emergency()
        self.write_json({"ok": True, **status})


PREDEFINED_ACCOUNTS = {
    "farmer": {"password": "farmer123", "role": "farmer", "display_name": "Farmer Account"},
    "farmer@pondproof.ai": {"password": "farmer123", "role": "farmer", "display_name": "Farmer Account"},
    "tech": {"password": "tech123", "role": "technician", "display_name": "Field Technician"},
    "technician": {"password": "tech123", "role": "technician", "display_name": "Field Technician"},
    "tech@pondproof.ai": {"password": "tech123", "role": "technician", "display_name": "Field Technician"},
}


class AuthLoginHandler(BaseAPIHandler):
    def post(self) -> None:
        try:
            payload = self.read_json()
        except (ValueError, json.JSONDecodeError):
            self.write_json({"ok": False, "error": "Invalid JSON body."}, status=400)
            return

        username = str(payload.get("username") or payload.get("email") or "").strip().lower()
        password = str(payload.get("password") or "")
        acct = PREDEFINED_ACCOUNTS.get(username)
        if not acct or acct["password"] != password:
            self.write_json(
                {
                    "ok": False,
                    "error": "Invalid credentials. Only predefined Farmer or Technician accounts are permitted.",
                },
                status=401,
            )
            return

        self.write_json(
            {
                "ok": True,
                "username": username,
                "role": acct["role"],
                "display_name": acct["display_name"],
            }
        )


def make_app(
    engine: PondProofEngine | None = None,
    notifier: MetaWhatsAppNotifier | None = None,
    connection_manager: SensorConnectionManager | None = None,
    telegram_notifier: TelegramNotifier | None = None,
    pond_doctor: PondDoctorAnalyzer | None = None,
    bio_acoustic: BioAcousticAnalyzer | None = None,
    radar: FederatedOutbreakRadar | None = None,
) -> tornado.web.Application:
    shared_engine = engine or PondProofEngine()
    db_path = shared_engine.calibrator.db_path
    shared_notifier = notifier or MetaWhatsAppNotifier(db_path=db_path)
    shared_telegram = telegram_notifier or TelegramNotifier(db_path=db_path)
    shared_conn_mgr = connection_manager or SensorConnectionManager()
    shared_doctor = pond_doctor or PondDoctorAnalyzer(db_path=db_path)
    shared_acoustic = bio_acoustic or BioAcousticAnalyzer(db_path=db_path)
    shared_radar = radar or FederatedOutbreakRadar(db_path=db_path)
    return tornado.web.Application(
        [
            (r"/api/health", HealthHandler),
            (
                r"/api/state",
                StateHandler,
                {
                    "engine": shared_engine,
                    "pond_doctor": shared_doctor,
                    "bio_acoustic": shared_acoustic,
                    "radar": shared_radar,
                },
            ),
            (
                r"/api/telemetry",
                TelemetryHandler,
                {"engine": shared_engine, "notifier": shared_notifier, "telegram_notifier": shared_telegram},
            ),
            (r"/api/manual-controls", ManualControlsHandler, {"engine": shared_engine}),
            (r"/api/sensor-connection", SensorConnectionHandler, {"connection_manager": shared_conn_mgr}),
            (r"/api/reset-readings", ResetReadingsHandler, {"engine": shared_engine}),
            (r"/api/species/config", SpeciesConfigHandler, {"engine": shared_engine}),
            (
                r"/api/species/calibrate",
                SpeciesCalibrateHandler,
                {"engine": shared_engine, "notifier": shared_notifier, "telegram_notifier": shared_telegram},
            ),
            (
                r"/api/thresholds",
                ThresholdsHandler,
                {"engine": shared_engine, "notifier": shared_notifier, "telegram_notifier": shared_telegram},
            ),
            (r"/api/recommendations/enhance", EnhanceRecommendationsHandler, {"engine": shared_engine}),
            (r"/api/pond-doctor/analyze", PondDoctorAnalyzeHandler, {"engine": shared_engine, "pond_doctor": shared_doctor}),
            (r"/api/pond-doctor/history", PondDoctorHistoryHandler, {"pond_doctor": shared_doctor}),
            (r"/api/bio-acoustic", BioAcousticHandler, {"bio_acoustic": shared_acoustic}),
            (r"/api/radar", RadarHandler, {"radar": shared_radar}),
            (
                r"/api/radar/broadcast",
                RadarBroadcastHandler,
                {"engine": shared_engine, "pond_doctor": shared_doctor, "radar": shared_radar},
            ),
            (r"/api/radar/simulate-peer", RadarSimulatePeerHandler, {"radar": shared_radar}),
            (
                r"/api/voice-advisory",
                VoiceAdvisoryHandler,
                {"engine": shared_engine, "pond_doctor": shared_doctor, "radar": shared_radar},
            ),
            (r"/api/telegram/config", TelegramConfigHandler, {"telegram_notifier": shared_telegram}),
            (r"/api/telegram/detect-chat", TelegramDetectChatHandler, {"telegram_notifier": shared_telegram}),
            (r"/api/telegram/test", TelegramTestHandler, {"engine": shared_engine, "telegram_notifier": shared_telegram}),
            (r"/api/whatsapp/config", WhatsAppConfigHandler, {"notifier": shared_notifier}),
            (r"/api/whatsapp/test", WhatsAppTestHandler, {"engine": shared_engine, "notifier": shared_notifier}),
            (r"/api/scenario/([^/]+)", ScenarioHandler, {"engine": shared_engine}),
            (r"/api/digital-twin/simulate", DigitalTwinHandler, {"engine": shared_engine}),
            (r"/api/requirements/r2/inject", R2InjectHandler, {"engine": shared_engine}),
            (r"/api/requirements/r2/benchmark", R2BenchmarkHandler, {"engine": shared_engine}),
            (r"/api/requirements/r2/predict-do", R2PredictDoHandler, {"engine": shared_engine}),
            (r"/api/requirements/r3/investigate", R3InvestigateHandler, {"engine": shared_engine}),
            (r"/api/requirements/r3/followup", R3FollowupHandler, {"engine": shared_engine}),
            (r"/api/requirements/r3/weekly-pdf", R3WeeklyPdfHandler, {"engine": shared_engine}),
            (r"/api/emergency/status", EmergencyStatusHandler, {"engine": shared_engine}),
            (r"/api/emergency/ack", EmergencyAckHandler, {"engine": shared_engine}),
            (r"/api/emergency/test", EmergencyTestHandler, {"engine": shared_engine}),
            (r"/api/auth/login", AuthLoginHandler),
            (r"/api/report", ReportHandler, {"engine": shared_engine}),
            (r"/mobile/?", MobilePageHandler),
            (
                r"/(.*)",
                LiveStaticFileHandler,
                {"path": str(FRONTEND_DIR), "default_filename": "index.html"},
            ),
        ],
        static_path=str(FRONTEND_DIR),
    )


def _get_lan_ip() -> str:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"


def main() -> None:
    parser = argparse.ArgumentParser(description="Start PONDPROOF AI server and optional ESP32 COM bridge.")
    parser.add_argument("--port", type=int, default=int(os.environ.get("PONDPROOF_PORT", "8000")), help="HTTP server port (default: 8000)")
    parser.add_argument("--wired", action="store_true", help="Auto-start the ESP32 USB-Serial bridge on startup")
    parser.add_argument("--com-port", default=os.environ.get("PONDPROOF_COM_PORT", "COM7"), help="ESP32 COM port for wired mode (default: COM7)")
    args = parser.parse_args()

    conn_mgr = SensorConnectionManager(default_port=args.com_port)
    if args.wired or os.environ.get("PONDPROOF_SENSOR_MODE", "").strip().lower() == "wired":
        status = conn_mgr.set_mode("wired", port=args.com_port)
        print(f"  ESP32  : Wired COM bridge on {status['port']} (running={status['running']}, pid={status['pid']})")

    app = make_app(connection_manager=conn_mgr)
    app.listen(args.port, address="0.0.0.0")
    lan_ip = _get_lan_ip()
    print("PONDPROOF AI running:")
    print(f"  Laptop : http://127.0.0.1:{args.port}")
    print(f"  Mobile : http://{lan_ip}:{args.port}  (on same Wi-Fi / hotspot)")
    tornado.ioloop.IOLoop.current().start()


if __name__ == "__main__":
    main()
