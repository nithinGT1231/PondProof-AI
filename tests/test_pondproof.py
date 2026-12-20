"""End-to-end verification tests for PONDPROOF AI engine, ML models, and HTTP API."""

from __future__ import annotations

import asyncio
import json
import os
import sys
import tempfile
import threading
import time
import warnings
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("PYTHONWARNINGS", "ignore::UserWarning:sklearn.utils.parallel")
warnings.filterwarnings("ignore", message=r".*sklearn\.utils\.parallel\.delayed.*", category=UserWarning)

import httpx

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from backend.gemini_calibrator import SpeciesCalibrationManager
from backend.pondproof_engine import PondProofEngine
from backend.server import make_app
from backend.telegram_notifier import TelegramNotifier
from backend.whatsapp_notifier import MetaWhatsAppNotifier


def test_engine_and_scenarios() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        engine = PondProofEngine(
            calibrator=SpeciesCalibrationManager(db_path=Path(tmpdir) / "scenario_test.db")
        )
        _run_engine_scenario_assertions(engine)


def _run_engine_scenario_assertions(engine: PondProofEngine) -> None:

    # Scenario 1: Normal Pond
    s1 = engine.run_scenario("scenario_1_normal")
    assert s1["trust"]["trust_status"] == "TRUSTED"
    assert s1["analysis"]["pond_nature"] == "balanced_productive"
    assert s1["led_states"]["do_mg_l"] == "GREEN"

    # Scenario 2: Sensor Fault (frozen DO) + Self-Healing Virtual Soft-Sensing
    s2 = engine.run_scenario("scenario_2_sensor_fault")
    assert s2["trust"]["trust_status"] == "UNRELIABLE"
    assert s2["led_states"]["do_mg_l"] == "BLINK_RED"
    assert s2["analysis"]["pond_nature"] == "sensor_reliability_fault"
    assert s2["soft_sensing"]["active"] is True
    assert "do_mg_l" in s2["soft_sensing"]["healed_channels"]
    do_est = s2["soft_sensing"]["estimates"]["do_mg_l"]
    assert do_est["ci_low"] <= do_est["value"] <= do_est["ci_high"]
    assert do_est["confidence_pct"] >= 50.0

    # Scenario 3: Nighttime DO Crash Incident
    s3 = engine.run_scenario("scenario_3_incident")
    assert s3["trust"]["trust_status"] == "TRUSTED"
    assert s3["analysis"]["pond_nature"] == "nighttime_respiration_depletion"
    assert s3["led_states"]["do_mg_l"] == "RED"
    assert len(s3["analysis"]["suggestions"]) >= 3

    # Manual Dry Probe Override blocks false pond emergency
    dry = engine.update_manual_controls({"submerged": False})
    assert dry["trust"]["trust_status"] == "UNRELIABLE"
    assert all(v == "BLINK_RED" for v in dry["led_states"].values())
    engine.update_manual_controls({"submerged": True})

    # Excessive Algal Bloom (High pH + High Turbidity + Peak Sun)
    engine.update_manual_controls({"light_preset": "peak_sun", "aerator_running": True})
    bloom = engine.ingest_reading(
        {
            "do_mg_l": 8.8,
            "temp_c": 30.5,
            "ph": 9.3,
            "tds_ppt": 19.0,
            "turbidity_ntu": 135.0,
            "source_type": "HIL_5_KNOB_RIG",
        }
    )
    assert bloom["analysis"]["pond_nature"] == "excessive_algal_bloom"

    # Digital Twin 6h simulation & Causal Counterfactual Optimal-Control check
    engine.run_scenario("scenario_4_digital_twin")
    twin = engine.simulate_digital_twin(
        {"extra_aerators": 3, "feed_reduction_pct": 50, "water_exchange_pct": 25, "temp_shift_c": -1.0}
    )
    assert twin["summary"]["projected_6h_do_mg_l"] > twin["summary"]["baseline_6h_do_mg_l"]
    assert "counterfactuals" in twin
    cf = twin["counterfactuals"]
    assert set(cf.keys()) >= {"do_nothing", "optimal_power_saving", "full_emergency"}
    assert cf["optimal_power_saving"]["recovery_achieved"] is True
    assert cf["optimal_power_saving"]["energy_kwh"] <= cf["full_emergency"]["energy_kwh"]
    print("Engine & scenario checks passed.")


def test_http_server_endpoints(engine: PondProofEngine | None = None) -> None:
    if hasattr(asyncio, "WindowsSelectorEventLoopPolicy"):
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_db = Path(tmpdir) / "http_test.db"
        tmp_calibrator = SpeciesCalibrationManager(db_path=tmp_db)
        tmp_notifier = MetaWhatsAppNotifier(db_path=tmp_db)
        tmp_telegram = TelegramNotifier(db_path=tmp_db)
        app = make_app(
            engine=engine or PondProofEngine(calibrator=tmp_calibrator),
            notifier=tmp_notifier,
            telegram_notifier=tmp_telegram,
        )
        port = 18765
        ready = threading.Event()
        holder: dict[str, object] = {}

        def _run_loop() -> None:
            async_loop = asyncio.new_event_loop()
            asyncio.set_event_loop(async_loop)
            http_server = app.listen(port, address="127.0.0.1")
            holder["loop"] = async_loop
            holder["server"] = http_server
            ready.set()
            async_loop.run_forever()
            http_server.stop()
            async_loop.close()

        thread = threading.Thread(target=_run_loop, daemon=True)
        thread.start()
        assert ready.wait(timeout=5.0)

        try:
            base = f"http://127.0.0.1:{port}"
            with httpx.Client(timeout=5.0, headers={"Connection": "close"}) as client:
                assert client.get(f"{base}/api/health").json()["status"] == "ok"
                html = client.get(f"{base}/").text
                assert "PONDPROOF AI" in html
                assert client.get(f"{base}/styles.css").status_code == 200
                assert client.get(f"{base}/app.js").status_code == 200
                assert client.get(f"{base}/assets/pond-hero-bg.jpg").status_code == 200
                assert client.get(f"{base}/assets/ai-mascot.jpg").status_code == 200
                assert client.get(f"{base}/assets/aerator-pond.jpg").status_code == 200
                assert client.get(f"{base}/assets/sidebar-koi.jpg").status_code == 200

                state = client.get(f"{base}/api/state").json()
                assert "latest" in state and "model_metadata" in state

                # Authenticate as Admin for protected config/threshold endpoints
                auth_res = client.post(
                    f"{base}/api/auth/login",
                    json={"username": "admin@pondproof.ai", "password": "admin123"},
                )
                assert auth_res.status_code == 200 and auth_res.json()["role"] == "admin"

                tel = client.post(
                    f"{base}/api/telemetry",
                    json={
                        "source_type": "HIL_5_KNOB_RIG",
                        "do_mg_l": 3.1,
                        "temp_c": 28.0,
                        "ph": 7.9,
                        "tds_ppt": 18.0,
                        "turbidity_ntu": 40.0,
                    },
                ).json()
                assert tel["ok"] is True
                assert tel["led_states"]["do_mg_l"] == "RED"

                rep = client.get(f"{base}/api/report").json()
                assert "recommended_farmer_actions" in rep

                sp_get = client.get(f"{base}/api/species/config").json()
                assert sp_get["ok"] is True
                assert sp_get["config"]["species_id"] == "shrimp"
                assert len(sp_get["presets"]) >= 7

                # Calibrate to freshwater tilapia via HTTP endpoint (offline fallback)
                sp_post = client.post(
                    f"{base}/api/species/calibrate",
                    json={"species_id": "tilapia", "use_gemini": False},
                ).json()
                assert sp_post["ok"] is True
                assert sp_post["config"]["species_id"] == "tilapia"
                assert sp_post["channel_meta"]["tds_ppt"]["safe"] == [0.0, 5.0]

                # Freshwater tilapia reading (0.6 ppt) should be GREEN & balanced_productive
                tilapia_tel = client.post(
                    f"{base}/api/telemetry",
                    json={
                        "source_type": "HIL_5_KNOB_RIG",
                        "do_mg_l": 6.2,
                        "temp_c": 28.0,
                        "ph": 7.4,
                        "tds_ppt": 0.6,
                        "turbidity_ntu": 28.0,
                    },
                ).json()
                assert tilapia_tel["ok"] is True
                assert tilapia_tel["led_states"]["tds_ppt"] == "GREEN"
                assert tilapia_tel["snapshot"]["analysis"]["pond_nature"] == "balanced_productive"

                # High salinity for tilapia (5.5 ppt > 5.0 ppt) must show RED immediately
                tilapia_high_tds = client.post(
                    f"{base}/api/telemetry",
                    json={
                        "source_type": "HIL_5_KNOB_RIG",
                        "compact": True,
                        "do_mg_l": 6.2,
                        "temp_c": 28.0,
                        "ph": 7.4,
                        "tds_ppt": 5.5,
                        "turbidity_ntu": 28.0,
                    },
                ).json()
                assert tilapia_high_tds["ok"] is True
                assert "snapshot" not in tilapia_high_tds
                assert tilapia_high_tds["led_states"]["tds_ppt"] == "RED"
                assert len(tilapia_high_tds["safe_min"]) == 5 and len(tilapia_high_tds["safe_max"]) == 5

                # Custom threshold update via /api/thresholds should recalibrate LEDs immediately
                th_res = client.post(
                    f"{base}/api/thresholds",
                    json={"thresholds": {"temp_max": 26.0}},
                ).json()
                assert th_res["ok"] is True
                assert th_res["state"]["latest"]["led_states"]["temp_c"] == "RED"

                # Verify CallMeBot free 24/7 WhatsApp provider configuration & test dispatch
                wa_cfg = client.post(
                    f"{base}/api/whatsapp/config",
                    json={
                        "enabled": True,
                        "provider": "callmebot",
                        "recipient_phone": "+919876543210",
                        "callmebot_apikey": "1234567",
                    },
                ).json()
                assert wa_cfg["ok"] is True
                assert wa_cfg["config"]["provider"] == "callmebot"
                assert wa_cfg["config"]["has_callmebot_key"] is True

                class _FakeResp:
                    status_code = 200
                    text = "Message queued for +919876543210"

                with patch("backend.whatsapp_notifier.httpx.Client.get", return_value=_FakeResp()) as mock_get:
                    wa_test = client.post(f"{base}/api/whatsapp/test", json={}).json()
                    assert wa_test["ok"] is True
                    assert wa_test["provider"] == "callmebot"
                    assert mock_get.called

                # Verify Telegram Bot configuration, auto-detect chat ID & test dispatch
                class _FakeTgResp:
                    def __init__(self, payload: dict) -> None:
                        self.status_code = 200
                        self.content = b"{}"
                        self._payload = payload

                    def json(self) -> dict:
                        return self._payload

                tg_updates = {
                    "ok": True,
                    "result": [{"message": {"chat": {"id": 987654321, "username": "pond_farmer"}}}],
                }
                with patch("backend.telegram_notifier.httpx.Client") as mock_tg_client:
                    mock_tg_client.return_value.__enter__.return_value.get.return_value = _FakeTgResp(tg_updates)
                    det = client.post(
                        f"{base}/api/telegram/detect-chat",
                        json={"bot_token": "123456:TEST_BOT_TOKEN"},
                    ).json()
                    assert det["ok"] is True
                    assert det["chat_id"] == "987654321"

                tg_send = {"ok": True, "result": {"message_id": 42}}
                with patch("backend.telegram_notifier.httpx.Client") as mock_tg_client:
                    mock_tg_client.return_value.__enter__.return_value.post.return_value = _FakeTgResp(tg_send)
                    tg_test = client.post(
                        f"{base}/api/telegram/test",
                        json={"enabled": True},
                    ).json()
                    assert tg_test["ok"] is True
                    assert tg_test["message_id"] == "42"
                    assert mock_tg_client.return_value.__enter__.return_value.post.called

                # Verify Pond Doctor Spatial-Spectral Patch Tokenization & Water-Stress Fusion
                doc_ulcer = client.post(
                    f"{base}/api/pond-doctor/analyze",
                    json={"specimen_type": "eus_ulcer_lesion"},
                ).json()
                assert doc_ulcer["ok"] is True
                assert doc_ulcer["result"]["primary_diagnosis"] == "eus_ulcer_lesion"
                assert len(doc_ulcer["result"]["token_heatmap"]) == 64
                assert doc_ulcer["result"]["model_info"]["affected_tokens"] >= 2

                doc_healthy = client.post(
                    f"{base}/api/pond-doctor/analyze",
                    json={"specimen_type": "healthy_tissue"},
                ).json()
                assert doc_healthy["ok"] is True
                assert doc_healthy["result"]["primary_diagnosis"] == "healthy_tissue"

                doc_hist = client.get(f"{base}/api/pond-doctor/history").json()
                assert doc_hist["ok"] is True and len(doc_hist["scans"]) >= 2

                # Verify Bio-Acoustic Edge AI endpoint
                ac_res = client.post(
                    f"{base}/api/bio-acoustic",
                    json={
                        "source": "EDGE_PIEZO_SIM",
                        "surface_gasp_index": 78.0,
                        "feed_click_rate_hz": 8.0,
                        "aerator_vib_rms": 7.5,
                    },
                ).json()
                assert ac_res["ok"] is True
                assert ac_res["bio_acoustic"]["status"] == "CRITICAL"
                assert "SURFACE_HYPOXIA_GASPING" in ac_res["bio_acoustic"]["flags"]

                # Verify Federated Pond-to-Pond Outbreak Radar
                rad_sim = client.post(
                    f"{base}/api/radar/simulate-peer",
                    json={"scenario": "upstream_bloom_crash"},
                ).json()
                assert rad_sim["ok"] is True
                assert rad_sim["radar"]["status"] == "WARNING"
                assert rad_sim["radar"]["upstream_alert_count"] >= 1

                rad_bcast = client.post(f"{base}/api/radar/broadcast", json={}).json()
                assert rad_bcast["ok"] is True

                # Verify Vernacular Voice Co-Pilot (Telugu & Hindi)
                v_te = client.get(f"{base}/api/voice-advisory?lang=te").json()
                assert v_te["ok"] is True and v_te["speech_lang"] == "te-IN" and len(v_te["script"]) > 20
                v_hi = client.get(f"{base}/api/voice-advisory?lang=hi").json()
                assert v_hi["ok"] is True and v_hi["speech_lang"] == "hi-IN" and len(v_hi["script"]) > 20

                # Verify Mobile endpoint & updated state payload
                assert client.get(f"{base}/mobile").status_code == 200
                full_state = client.get(f"{base}/api/state").json()
                assert "bio_acoustic" in full_state and "radar" in full_state and "pond_doctor_latest" in full_state
            print("HTTP API & frontend asset checks passed.")
        finally:
            async_loop = holder["loop"]
            async_loop.call_soon_threadsafe(async_loop.stop)
            thread.join(timeout=3.0)


def test_gemini_species_calibration() -> None:
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmpdir:
        tmp_db = Path(tmpdir) / "test_species.db"
        calibrator = SpeciesCalibrationManager(db_path=tmp_db)
        engine = PondProofEngine(calibrator=calibrator)

        captured_prompts: list[str] = []

        def fake_query_gemini(prompt: str, api_key: str, model_name: str) -> dict:
            captured_prompts.append(prompt)
            assert api_key == "test-gemini-key"
            assert model_name == "gemini-3.5-flash-lite"
            return {
                "species_name": "Mud Crab",
                "water_type": "brackish",
                "ecosystem_label": "Brackish Mud Crab Culture Pond",
                "safe_ranges": {
                    "do_mg_l": [4.5, 9.0],
                    "temp_c": [24.0, 32.0],
                    "ph": [7.5, 8.5],
                    "tds_ppt": [12.0, 28.0],
                    "turbidity_ntu": [15.0, 65.0],
                },
                "optimal_targets": {
                    "do_mg_l": 6.5,
                    "temp_c": 28.0,
                    "ph": 8.0,
                    "tds_ppt": 20.0,
                    "turbidity_ntu": 35.0,
                },
                "recommended_thresholds": {
                    "do_min": 4.5,
                    "temp_max": 32.0,
                    "turb_max": 65.0,
                    "tds_max": 28.0,
                },
                "advisory_notes": "Mud crabs require steady brackish salinity and shelters during molting.",
            }

        with patch.object(calibrator, "_query_gemini", side_effect=fake_query_gemini):
            cfg = engine.recalibrate_species(
                {
                    "species_id": "custom",
                    "custom_species": "Mud Crab",
                    "gemini_api_key": "test-gemini-key",
                    "gemini_model": "gemini-3.5-flash-lite",
                }
            )

        assert cfg["calibration_source"] == "gemini_api"
        assert cfg["species_name"] == "Mud Crab"
        assert len(captured_prompts) == 1
        # Verify ML model context was included in the prompt sent to Gemini
        assert "RandomForestClassifier" in captured_prompts[0]
        assert "Engineered features:" in captured_prompts[0]
        assert "do_sat_mg_l" in captured_prompts[0]
        assert "ML baseline shrimp safe ranges" in captured_prompts[0]

        # Test coldwater trout calibration shifts temperature & salinity evaluation
        engine.recalibrate_species({"species_id": "trout", "use_gemini": False})
        trout_ok = engine.ingest_reading(
            {
                "do_mg_l": 9.0,
                "temp_c": 13.0,
                "ph": 7.3,
                "tds_ppt": 0.3,
                "turbidity_ntu": 8.0,
                "light_lux": 18000.0,
                "source_type": "HIL_5_KNOB_RIG",
            },
            reset_history=True,
            persist=False,
        )
        assert trout_ok["analysis"]["pond_nature"] == "balanced_productive"
        assert trout_ok["led_states"]["temp_c"] == "GREEN"
        assert trout_ok["led_states"]["tds_ppt"] == "GREEN"

        trout_hot = engine.ingest_reading(
            {
                "do_mg_l": 7.0,
                "temp_c": 22.0,
                "ph": 7.3,
                "tds_ppt": 0.3,
                "turbidity_ntu": 8.0,
                "light_lux": 24000.0,
                "source_type": "HIL_5_KNOB_RIG",
            },
            persist=False,
        )
        assert trout_hot["analysis"]["pond_nature"] == "thermal_oxygen_stress"
        assert trout_hot["led_states"]["temp_c"] == "RED"

        # Test Gemini-enhanced recommendations on live reading
        def fake_rec_gemini(prompt: str, api_key: str, model_name: str) -> dict:
            assert api_key == "test-gemini-key"
            assert "Rainbow Trout" in prompt
            assert "22.0" in prompt
            return {
                "pond_summary": "Water at 22.0 °C exceeds Rainbow Trout coldwater ceiling (10–16 °C), elevating oxygen stress.",
                "suggestions": [
                    "Run full aeration immediately to keep DO above 6.5 mg/L.",
                    "Blend in cool spring or chilled inflow water to drop temperature toward 15 °C.",
                    "Pause feeding until water cools below 18 °C.",
                ],
                "card_insights": {
                    "aeration": "Maintain maximum aeration while water sits above 16 °C.",
                    "feeding": "Hold feed ration to 0% during thermal spike above 20 °C.",
                    "salinity": "Freshwater TDS at 0.3 ppt is optimal; focus on cool inflow exchange.",
                    "ph": "pH 7.30 is ideal for Rainbow Trout; no buffering needed.",
                },
            }

        with patch.object(calibrator, "_query_gemini", side_effect=fake_rec_gemini):
            enhanced = engine.enhance_recommendations_now()

        assert enhanced["suggestions"][0].startswith("Run full aeration immediately")
        assert enhanced["card_insights"]["feeding"].startswith("Hold feed ration")
        latest_an = engine.get_state()["latest"]["analysis"]
        assert latest_an["gemini_enhanced"] is True
        assert latest_an["card_insights"]["ph"].startswith("pH 7.30")
        assert latest_an["suggestions"] == enhanced["suggestions"]

        # Verify uploaded photo goes directly to Gemini with exact prompt & inline_data
        from backend.pond_doctor import generate_sample_specimen

        sample_b64 = generate_sample_specimen("eus_ulcer_lesion")
        captured_parts: list[list[dict]] = []

        def fake_vision_parts(parts: list[dict], api_key: str, model_name: str, timeout: float = 25.0) -> dict:
            captured_parts.append(parts)
            assert api_key == "test-gemini-key"
            assert any(
                "Tell me the species and disease of the fish so we can get accurate results." in str(p.get("text", ""))
                for p in parts
            )
            assert any(isinstance(p.get("inline_data"), dict) and p["inline_data"].get("data") for p in parts)
            return {
                "species": "Rohu (Labeo rohita)",
                "disease": "Epizootic Ulcerative Syndrome (EUS)",
                "disease_category": "eus_ulcer_lesion",
                "severity": "HIGH",
                "visual_disease_score": 82.0,
                "confidence_pct": 93.0,
                "reply": "Species: Rohu (Labeo rohita). Disease: Epizootic Ulcerative Syndrome (EUS) red ulcer lesions on the flank.",
                "observations": "Deep red hemorrhagic ulcer lesions visible on mid-body scales.",
                "treatments": [
                    "Isolate affected Rohu and maintain dissolved oxygen above 5.5 mg/L.",
                    "Check pond pH/alkalinity and apply agricultural lime if below 7.2.",
                ],
            }

        # Verify HTTP /api/recommendations/enhance and /api/pond-doctor/analyze endpoints with mock
        app = make_app(engine=engine)
        if hasattr(asyncio, "WindowsSelectorEventLoopPolicy"):
            asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
        ready = threading.Event()
        holder: dict[str, object] = {}

        def _run_enh_loop() -> None:
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            srv = app.listen(18766, address="127.0.0.1")
            holder["loop"] = loop
            holder["srv"] = srv
            ready.set()
            loop.run_forever()
            srv.stop()
            loop.close()

        t = threading.Thread(target=_run_enh_loop, daemon=True)
        t.start()
        assert ready.wait(timeout=5.0)
        try:
            with patch.object(calibrator, "_query_gemini", side_effect=fake_rec_gemini):
                with httpx.Client(timeout=5.0, headers={"Connection": "close"}) as client:
                    res = client.post("http://127.0.0.1:18766/api/recommendations/enhance").json()
                    assert res["ok"] is True
                    assert res["state"]["latest"]["analysis"]["gemini_enhanced"] is True

            with patch.object(calibrator, "_query_gemini_parts", side_effect=fake_vision_parts):
                with httpx.Client(timeout=5.0, headers={"Connection": "close"}) as client:
                    doc_res = client.post(
                        "http://127.0.0.1:18766/api/pond-doctor/analyze",
                        json={"image_base64": sample_b64},
                    ).json()
                    assert doc_res["ok"] is True
                    g_out = doc_res["result"]
                    assert g_out["fish_species"] == "Rohu (Labeo rohita)"
                    assert g_out["diagnosis_label"] == "Epizootic Ulcerative Syndrome (EUS)"
                    assert g_out["gemini_analysis"]["used"] is True
                    assert "Tell me the species and disease of the fish so we can get accurate results." in g_out["gemini_analysis"]["prompt"]
                    assert len(captured_parts) == 1
        finally:
            holder["loop"].call_soon_threadsafe(holder["loop"].stop)
            t.join(timeout=3.0)

        print("Gemini & species calibration checks passed.")


def test_r1_dual_pond_and_requirements_ui() -> None:
    import gc
    import backend.pondproof_engine as pe_mod

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmpdir:
        tmp_db = Path(tmpdir) / "r1_test.db"
        with patch.object(pe_mod, "DB_PATH", tmp_db):
            engine = PondProofEngine(
                calibrator=SpeciesCalibrationManager(db_path=tmp_db)
            )
            # Initial state: Pond 1 awaiting, Pond 2 simulated healthy
            r1_init = engine.get_r1_dual_pond_state()
            assert r1_init["pond_1"]["status"] == "WAITING"
            assert r1_init["pond_2"]["status"] == "OPTIMAL"
            assert r1_init["pond_2"]["source_type"] == "SIMULATED_NORMAL_POND"
            assert all(v == "GREEN" for v in r1_init["pond_2"]["led_states"].values())

            # ESP32 knob lowers pH below safe band (simulating vinegar drop) -> Pond 1 ALERT, Pond 2 OPTIMAL
            engine.ingest_reading(
                {
                    "do_mg_l": 7.0,
                    "temp_c": 28.5,
                    "ph": 6.4,
                    "tds_ppt": 18.0,
                    "turbidity_ntu": 35.0,
                    "source_type": "HIL_5_KNOB_RIG",
                }
            )
            r1_after = engine.get_r1_dual_pond_state()
            assert r1_after["pond_1"]["has_live_data"] is True
            assert r1_after["pond_1"]["status"] == "ALERT"
            assert any(a["channel"] == "ph" and a["direction"] == "LOW" for a in r1_after["pond_1"]["alerts"])
            assert len(r1_after["alert_log"]) >= 1
            assert r1_after["pond_2"]["status"] == "OPTIMAL"
            assert r1_after["pond_2"]["timestamp"]

            # Verify /api/state exposes r1_ponds feeding both Dashboard and Requirements -> R1
            app = make_app(engine=engine)
            if hasattr(asyncio, "WindowsSelectorEventLoopPolicy"):
                asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
            ready = threading.Event()
            holder: dict[str, object] = {}

            def _run_r1_loop() -> None:
                loop = asyncio.new_event_loop()
                asyncio.set_event_loop(loop)
                srv = app.listen(18767, address="127.0.0.1")
                holder["loop"] = loop
                ready.set()
                loop.run_forever()
                srv.stop()
                loop.close()

            t = threading.Thread(target=_run_r1_loop, daemon=True)
            t.start()
            assert ready.wait(timeout=5.0)
            try:
                with httpx.Client(timeout=5.0, headers={"Connection": "close"}) as client:
                    state_res = client.get("http://127.0.0.1:18767/api/state").json()
                    assert state_res["latest"]["readings"]["ph"] == 6.4
                    assert state_res["r1_ponds"]["pond_1"]["status"] == "ALERT"
                    assert state_res["r1_ponds"]["pond_2"]["status"] == "OPTIMAL"
            finally:
                holder["loop"].call_soon_threadsafe(holder["loop"].stop)
                t.join(timeout=3.0)

            html = (ROOT_DIR / "frontend" / "index.html").read_text(encoding="utf-8")
            assert 'data-nav="Requirements"' not in html
            assert 'id="view-requirements"' not in html
            assert 'id="r2StatusBox"' not in html
            assert 'id="reqPanel-R2"' in html
            assert "bottom-card-water-wrap" in html
            del engine
            gc.collect()
            print("R1 dual-pond API & R2 Analytics layout checks passed.")


def test_r2_fault_vs_anomaly_and_do_prediction() -> None:
    import gc
    import backend.pondproof_engine as pe_mod

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmpdir:
        tmp_db = Path(tmpdir) / "r2_test.db"
        with patch.object(pe_mod, "DB_PATH", tmp_db):
            engine = PondProofEngine(
                calibrator=SpeciesCalibrationManager(db_path=tmp_db)
            )

            # 1) Stuck, drifting, spiking vs real pond anomaly via HTTP endpoints
            app = make_app(engine=engine)
            if hasattr(asyncio, "WindowsSelectorEventLoopPolicy"):
                asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
            ready = threading.Event()
            holder: dict[str, object] = {}

            def _run_r2_loop() -> None:
                loop = asyncio.new_event_loop()
                asyncio.set_event_loop(loop)
                srv = app.listen(18768, address="127.0.0.1")
                holder["loop"] = loop
                ready.set()
                loop.run_forever()
                srv.stop()
                loop.close()

            t = threading.Thread(target=_run_r2_loop, daemon=True)
            t.start()
            assert ready.wait(timeout=5.0)
            try:
                with httpx.Client(timeout=10.0, headers={"Connection": "close"}) as client:
                    assert client.post(
                        "http://127.0.0.1:18768/api/auth/login",
                        json={"username": "tech@pondproof.ai", "password": "tech123"},
                    ).status_code == 200
                    for ev, expected_sub in [
                        ("stuck", "STUCK_SENSOR"),
                        ("drifting", "DRIFTING_SENSOR"),
                        ("spiking", "SPIKING_SENSOR"),
                    ]:
                        res = client.post(
                            "http://127.0.0.1:18768/api/requirements/r2/inject",
                            json={"event_type": ev},
                        ).json()
                        assert res["ok"] is True
                        cls = res["r2_state"]["classification"]
                        assert cls["category"] == "SENSOR_FAULT", f"{ev}: {cls}"
                        assert cls["subtype"] == expected_sub, f"{ev}: {cls}"
                        assert "SENSOR FAULT" in cls["reason"]

                    pond_res = client.post(
                        "http://127.0.0.1:18768/api/requirements/r2/inject",
                        json={"event_type": "night_do_crash"},
                    ).json()
                    assert pond_res["ok"] is True
                    p_cls = pond_res["r2_state"]["classification"]
                    assert p_cls["category"] == "POND_PROBLEM", p_cls
                    assert "POND PROBLEM" in p_cls["reason"]

                    # 2) 20 faults + 20 real anomalies benchmark >= 80% per class
                    bench_res = client.post("http://127.0.0.1:18768/api/requirements/r2/benchmark").json()
                    assert bench_res["ok"] is True
                    b = bench_res["benchmark"]
                    assert b["injected_faults"] == 20
                    assert b["real_anomalies"] == 20
                    assert b["all_classes_pass_80"] is True, b["detailed_per_class_accuracy"]
                    for lbl, acc in b["binary_per_class_accuracy"].items():
                        assert acc >= 80.0, f"{lbl}: {acc}"
                    for lbl, acc in b["detailed_per_class_accuracy"].items():
                        assert acc >= 80.0, f"{lbl}: {acc}"

                    # 3a) Live real-time DO telemetry updates the DO crash forecast immediately
                    client.post(
                        "http://127.0.0.1:18768/api/telemetry",
                        json={
                            "source_type": "HIL_5_KNOB_RIG",
                            "do_mg_l": 6.3,
                            "temp_c": 28.5,
                            "ph": 7.95,
                            "tds_ppt": 18.0,
                            "turbidity_ntu": 36.0,
                        },
                    )
                    st1 = client.get("http://127.0.0.1:18768/api/state").json()
                    live1 = st1["r2_state"]["live_do_prediction"]
                    assert live1["mode"] == "LIVE_REALTIME_TELEMETRY"
                    assert live1["current_do_mg_l"] == 6.3

                    client.post(
                        "http://127.0.0.1:18768/api/telemetry",
                        json={
                            "source_type": "HIL_5_KNOB_RIG",
                            "do_mg_l": 5.4,
                            "temp_c": 28.5,
                            "ph": 7.95,
                            "tds_ppt": 18.0,
                            "turbidity_ntu": 36.0,
                        },
                    )
                    st2 = client.get("http://127.0.0.1:18768/api/state").json()
                    live2 = st2["r2_state"]["live_do_prediction"]
                    assert live2["current_do_mg_l"] == 5.4
                    assert live2["lead_time_hours"] < live1["lead_time_hours"]

                    # 3b) Nighttime DO crash predicted 1-2 hours ahead with lead time
                    pred_res = client.post(
                        "http://127.0.0.1:18768/api/requirements/r2/predict-do",
                        json={"mode": "simulated_night"},
                    ).json()
                    assert pred_res["ok"] is True
                    p = pred_res["prediction"]
                    assert p["crash_predicted"] is True
                    assert 1.0 <= p["lead_time_hours"] <= 2.0, p["lead_time_hours"]
                    assert len(p["trajectory"]) >= 10
            finally:
                holder["loop"].call_soon_threadsafe(holder["loop"].stop)
                t.join(timeout=3.0)

            html = (ROOT_DIR / "frontend" / "index.html").read_text(encoding="utf-8")
            assert 'id="r2RunBenchmarkBtn"' in html
            assert 'id="r2PredictDoBtn"' in html
            assert 'id="r2DoChart"' in html
            del engine
            gc.collect()
            print("R2 fault vs anomaly, 20+20 benchmark & DO prediction checks passed.")


def test_r3_guided_investigation_telugu_and_pdf() -> None:
    import gc
    import backend.pondproof_engine as pe_mod

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmpdir:
        tmp_db = Path(tmpdir) / "r3_test.db"
        with patch.object(pe_mod, "DB_PATH", tmp_db):
            engine = PondProofEngine(
                calibrator=SpeciesCalibrationManager(db_path=tmp_db)
            )
            r3 = engine.get_r3_state()
            assert len(r3["checklists"]) >= 5
            for key, tpl in r3["checklists"].items():
                assert len(tpl["steps"]) >= 4, f"{key} must have >=4 steps"
                step_ids = {s["id"] for s in tpl["steps"]}
                assert {"aerator", "feeding", "water_exchange"}.issubset(step_ids)
                assert tpl["title_te"] and tpl["alert_te"]
                assert all(s.get("te") for s in tpl["steps"])

            app = make_app(engine=engine)
            if hasattr(asyncio, "WindowsSelectorEventLoopPolicy"):
                asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
            ready = threading.Event()
            holder: dict[str, object] = {}

            def _run_r3_loop() -> None:
                loop = asyncio.new_event_loop()
                asyncio.set_event_loop(loop)
                srv = app.listen(18769, address="127.0.0.1")
                holder["loop"] = loop
                ready.set()
                loop.run_forever()
                srv.stop()
                loop.close()

            t = threading.Thread(target=_run_r3_loop, daemon=True)
            t.start()
            assert ready.wait(timeout=5.0)
            try:
                with httpx.Client(timeout=10.0, headers={"Connection": "close"}) as client:
                    assert client.post(
                        "http://127.0.0.1:18769/api/auth/login",
                        json={"username": "tech@pondproof.ai", "password": "tech123"},
                    ).status_code == 200
                    # 1) Live low-DO ESP32 reading triggers Low-DO recommendation
                    client.post(
                        "http://127.0.0.1:18769/api/telemetry",
                        json={
                            "source_type": "HIL_5_KNOB_RIG",
                            "do_mg_l": 3.4,
                            "temp_c": 29.0,
                            "ph": 7.8,
                            "tds_ppt": 18.0,
                            "turbidity_ntu": 45.0,
                        },
                    )
                    inv_res = client.post(
                        "http://127.0.0.1:18769/api/requirements/r3/investigate",
                        json={
                            "pond_id": "pond_1",
                            "anomaly_type": "nighttime_respiration_depletion",
                            "completed_steps": ["aerator", "feeding", "water_exchange", "verify"],
                        },
                    ).json()
                    assert inv_res["ok"] is True
                    inv_id = inv_res["investigation_id"]

                    # 2) Recovered ESP32 DO reading -> +30m follow-up marks RECOVERED
                    client.post(
                        "http://127.0.0.1:18769/api/telemetry",
                        json={
                            "source_type": "HIL_5_KNOB_RIG",
                            "do_mg_l": 6.6,
                            "temp_c": 28.5,
                            "ph": 7.9,
                            "tds_ppt": 18.0,
                            "turbidity_ntu": 40.0,
                        },
                    )
                    fu_res = client.post(
                        "http://127.0.0.1:18769/api/requirements/r3/followup",
                        json={"investigation_id": inv_id},
                    ).json()
                    assert fu_res["ok"] is True
                    assert fu_res["status"] == "RECOVERED"
                    assert fu_res["reading_30m"]["do_mg_l"] == 6.6

                    # 3) Weekly 7-Day Analytics PDF (EN & Telugu, 3-line farmer summary, no alert/log clutter)
                    en_summary = engine.get_weekly_analytics_summary(lang="en")
                    assert len(en_summary["three_line_summary"]) == 3
                    assert len(en_summary["channel_stats"]) == 5
                    assert len(en_summary["daily_breakdown"]) >= 1
                    te_summary = engine.get_weekly_analytics_summary(lang="te")
                    assert te_summary["lang"] == "te"
                    assert len(te_summary["three_line_summary"]) == 3
                    assert any("\u0c00" <= ch <= "\u0c7f" for ch in "".join(te_summary["three_line_summary"]))

                    pdf_res = client.get("http://127.0.0.1:18769/api/requirements/r3/weekly-pdf")
                    assert pdf_res.status_code == 200
                    assert "application/pdf" in pdf_res.headers.get("content-type", "")
                    assert pdf_res.content.startswith(b"%PDF-")
                    assert len(pdf_res.content) > 1000
                    assert b"Logged Alerts" not in pdf_res.content

                    pdf_te_res = client.get("http://127.0.0.1:18769/api/requirements/r3/weekly-pdf?lang=te")
                    assert pdf_te_res.status_code == 200
                    assert "application/pdf" in pdf_te_res.headers.get("content-type", "")
                    assert "pondproof_weekly_report_te.pdf" in pdf_te_res.headers.get("content-disposition", "")
                    assert pdf_te_res.content.startswith(b"%PDF-")
                    assert len(pdf_te_res.content) > 1000
            finally:
                holder["loop"].call_soon_threadsafe(holder["loop"].stop)
                t.join(timeout=3.0)

            html = (ROOT_DIR / "frontend" / "index.html").read_text(encoding="utf-8")
            assert 'id="r3AnalyticsHub"' in html
            assert 'id="r3StepsList"' in html
            assert 'id="r3DownloadPdfBtn"' in html
            assert 'id="analyticsWeeklyPdfBtn"' in html
            assert 'id="reqPanel-R3"' not in html
            i18n_js = (ROOT_DIR / "frontend" / "i18n_r5.js").read_text(encoding="utf-8")
            assert "/api/requirements/r3/weekly-pdf?lang=" in i18n_js
            app_js = (ROOT_DIR / "frontend" / "app.js").read_text(encoding="utf-8")
            assert "analyticsWeeklyPdfBtn" in app_js and "r3DownloadPdfBtn" in app_js
            del engine
            gc.collect()
            print("R3 guided investigation, +30m recovery, Telugu & ReportLab PDF checks passed.")


def test_emergency_alarm_and_android_companion() -> None:
    import gc
    import backend.pondproof_engine as pe_mod

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmpdir:
        tmp_db = Path(tmpdir) / "emergency_test.db"
        with patch.object(pe_mod, "DB_PATH", tmp_db):
            engine = PondProofEngine(
                calibrator=SpeciesCalibrationManager(db_path=tmp_db)
            )
            app = make_app(engine=engine)
            if hasattr(asyncio, "WindowsSelectorEventLoopPolicy"):
                asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
            ready = threading.Event()
            holder: dict[str, object] = {}

            def _run_em_loop() -> None:
                loop = asyncio.new_event_loop()
                asyncio.set_event_loop(loop)
                srv = app.listen(18770, address="127.0.0.1")
                holder["loop"] = loop
                ready.set()
                loop.run_forever()
                srv.stop()
                loop.close()

            t = threading.Thread(target=_run_em_loop, daemon=True)
            t.start()
            assert ready.wait(timeout=5.0)
            try:
                with httpx.Client(timeout=10.0, headers={"Connection": "close"}) as client:
                    assert client.post(
                        "http://127.0.0.1:18770/api/auth/login",
                        json={"username": "tech@pondproof.ai", "password": "tech123"},
                    ).status_code == 200
                    s0 = client.get("http://127.0.0.1:18770/api/emergency/status").json()
                    assert s0["ok"] is True
                    assert s0["emergency_active"] is False

                    # 1) Test alarm endpoint
                    t1 = client.post("http://127.0.0.1:18770/api/emergency/test").json()
                    assert t1["emergency_active"] is True
                    assert t1["is_test"] is True
                    ack1 = client.post(
                        "http://127.0.0.1:18770/api/emergency/ack",
                        json={"incident_id": t1["incident_id"]},
                    ).json()
                    assert ack1["emergency_active"] is False

                    # 2) Live low DO triggers emergency -> ack silences -> recover & drop re-arms
                    client.post(
                        "http://127.0.0.1:18770/api/telemetry",
                        json={
                            "source_type": "HIL_5_KNOB_RIG",
                            "do_mg_l": 3.2,
                            "temp_c": 29.0,
                            "ph": 7.7,
                            "tds_ppt": 18.0,
                            "turbidity_ntu": 40.0,
                        },
                    )
                    s1 = client.get("http://127.0.0.1:18770/api/emergency/status").json()
                    assert s1["emergency_active"] is True
                    assert "3.20" in s1["sensor_value"]
                    first_id = s1["incident_id"]

                    client.post(
                        "http://127.0.0.1:18770/api/emergency/ack",
                        json={"incident_id": first_id},
                    )
                    s2 = client.get("http://127.0.0.1:18770/api/emergency/status").json()
                    assert s2["emergency_active"] is False
                    assert s2["acknowledged"] is True

                    # Recover DO -> drop again -> new incident_id triggers again
                    client.post(
                        "http://127.0.0.1:18770/api/telemetry",
                        json={
                            "source_type": "HIL_5_KNOB_RIG",
                            "do_mg_l": 6.6,
                            "temp_c": 28.5,
                            "ph": 7.8,
                            "tds_ppt": 18.0,
                            "turbidity_ntu": 35.0,
                        },
                    )
                    client.get("http://127.0.0.1:18770/api/emergency/status")
                    client.post(
                        "http://127.0.0.1:18770/api/telemetry",
                        json={
                            "source_type": "HIL_5_KNOB_RIG",
                            "do_mg_l": 3.1,
                            "temp_c": 29.0,
                            "ph": 7.8,
                            "tds_ppt": 18.0,
                            "turbidity_ntu": 40.0,
                        },
                    )
                    s3 = client.get("http://127.0.0.1:18770/api/emergency/status").json()
                    assert s3["emergency_active"] is True
                    assert s3["incident_id"] > first_id

                    # 3) Predefined Farmer / Technician Login endpoint
                    bad_login = client.post(
                        "http://127.0.0.1:18770/api/auth/login",
                        json={"username": "stranger@pondproof.ai", "password": "wrong"},
                    )
                    assert bad_login.status_code == 401
                    f_login = client.post(
                        "http://127.0.0.1:18770/api/auth/login",
                        json={"username": "farmer@pondproof.ai", "password": "farmer123"},
                    ).json()
                    assert f_login["ok"] is True and f_login["role"] == "farmer"
                    t_login = client.post(
                        "http://127.0.0.1:18770/api/auth/login",
                        json={"username": "tech@pondproof.ai", "password": "tech123"},
                    ).json()
                    assert t_login["ok"] is True and t_login["role"] == "technician"

                    # 4) Gemini + Google Voice Pond Assistant Q&A HTTP endpoint
                    ask_res = client.post(
                        "http://127.0.0.1:18770/api/assistant/ask",
                        json={"question": "How is my pond right now?", "lang": "en"},
                    ).json()
                    assert ask_res["ok"] is True and ask_res["readings"]["do_mg_l"] == 3.1
                    assert "3.1" in ask_res["answer"] or "oxygen" in ask_res["answer"].lower()
                    assert client.post(
                        "http://127.0.0.1:18770/api/assistant/ask",
                        json={"question": "", "lang": "en"},
                    ).status_code == 400
            finally:
                holder["loop"].call_soon_threadsafe(holder["loop"].stop)
                t.join(timeout=3.0)

            html = (ROOT_DIR / "frontend" / "index.html").read_text(encoding="utf-8")
            assert 'id="pondLoginGate"' in html
            assert 'id="pondLoginForm"' in html
            assert 'id="loginPresetFarmer"' in html
            assert 'id="loginPresetTech"' in html
            assert 'id="loginPresetAdmin"' not in html
            assert 'pp-lang-login' not in html
            assert 'id="view-r4-security"' in html
            assert 'id="view-ar-lens"' not in html
            assert "sign-up-container" not in html
            assert 'id="emergencyTakeoverOverlay"' in html
            assert 'id="emAckBtn"' in html
            assert 'id="emergencyTestBtn"' in html
            js = (ROOT_DIR / "frontend" / "app.js").read_text(encoding="utf-8")
            assert "window.setPondRole = setPondRole" in js
            assert "android-embed" in js
            assert "allowedMobileViews" in js
            assert "loadR4AuditLogs" in js
            # Guard against duplicate top-level let/const/class/function declarations breaking app.js
            import re
            for js_rel in ("frontend/app.js", "frontend/i18n_r5.js"):
                seen_decls: dict[str, int] = {}
                for line_idx, js_line in enumerate((ROOT_DIR / js_rel).read_text(encoding="utf-8").splitlines(), 1):
                    m_decl = re.match(r"^(let|const|class|function)\s+([A-Za-z_$][A-Za-z0-9_$]*)", js_line)
                    if m_decl:
                        sym = m_decl.group(2)
                        assert sym not in seen_decls, f"Duplicate top-level '{sym}' in {js_rel} at line {line_idx} (first at {seen_decls[sym]})"
                        seen_decls[sym] = line_idx
            css = (ROOT_DIR / "frontend" / "styles.css").read_text(encoding="utf-8")
            assert 'body[data-pond-role="farmer"] .role-tech-only' in css
            assert "body.android-embed .hero-top-bar" in css
            assert "body.android-embed .sidebar" in css
            assert "body.android-embed #view-r4-security" in css
            nav_menu = (ROOT_DIR / "android_app" / "app" / "src" / "main" / "res" / "menu" / "bottom_nav_menu.xml").read_text(encoding="utf-8")
            assert "nav_dashboard" in nav_menu and "nav_analytics" in nav_menu and "nav_recommendations" in nav_menu and "nav_doctor" in nav_menu and "nav_alerts" in nav_menu
            assert "R1/R2" not in nav_menu
            activity_xml = (ROOT_DIR / "android_app/app/src/main/res/layout/activity_main.xml").read_text(encoding="utf-8")
            assert "menuDrawerBtn" not in activity_xml
            for rel in (
                "android_app/app/src/main/AndroidManifest.xml",
                "android_app/app/src/main/res/layout/activity_main.xml",
                "android_app/app/src/main/res/layout/dialog_server_settings.xml",
                "android_app/app/src/main/res/layout/activity_emergency_alert.xml",
                "android_app/app/src/main/res/menu/bottom_nav_menu.xml",
                "android_app/app/src/main/res/drawable/bg_app_header.xml",
                "android_app/app/src/main/res/drawable/ic_tab_doctor.xml",
                "android_app/app/src/main/res/drawable/ic_tab_ai.xml",
                "android_app/app/src/main/java/com/pondproof/companion/MainActivity.kt",
                "android_app/app/src/main/java/com/pondproof/companion/PondGuardService.kt",
                "android_app/app/src/main/java/com/pondproof/companion/EmergencyAlertActivity.kt",
            ):
                assert (ROOT_DIR / rel).exists(), f"Missing {rel}"

            # Check Google Assistant + Gemini Voice Q&A files & web integration
            for rel_assistant in (
                "android_app/app/src/main/res/xml/shortcuts.xml",
                "android_app/app/src/main/res/layout/dialog_pond_assistant.xml",
                "android_app/app/src/main/res/drawable/ic_mic_assistant.xml",
                "android_app/app/src/main/res/drawable/bg_assistant_fab.xml",
                "android_app/app/src/main/res/drawable/ic_pond_logo.xml",
                "android_app/app/src/main/res/drawable/bg_bottom_nav.xml",
                "android_app/app/src/main/res/drawable/bg_dialog_surface.xml",
            ):
                assert (ROOT_DIR / rel_assistant).exists(), f"Missing {rel_assistant}"
            assert "webLoadingOverlay" in activity_xml and "v1.6" in activity_xml
            app_gradle = (ROOT_DIR / "android_app/app/build.gradle.kts").read_text(encoding="utf-8")
            assert 'versionName = "1.6"' in app_gradle
            manifest_txt = (ROOT_DIR / "android_app/app/src/main/AndroidManifest.xml").read_text(encoding="utf-8")
            assert 'android:scheme="pondproof"' in manifest_txt and 'android.app.shortcuts' in manifest_txt
            main_kt = (ROOT_DIR / "android_app/app/src/main/java/com/pondproof/companion/MainActivity.kt").read_text(encoding="utf-8")
            assert "RecognizerIntent.ACTION_RECOGNIZE_SPEECH" in main_kt and "/api/assistant/ask" in main_kt and "TextToSpeech" in main_kt
            assert "mediaPlaybackRequiresUserGesture = false" in main_kt and "onShowFileChooser" in main_kt and "PondAndroidBridge" in main_kt
            assert "setDownloadListener" in main_kt and "webLoadingOverlay" in main_kt
            guard_kt = (ROOT_DIR / "android_app/app/src/main/java/com/pondproof/companion/PondGuardService.kt").read_text(encoding="utf-8")
            assert "CHANNEL_WARNING_ID" in guard_kt and "WARN_NOTIF_ID" in guard_kt and "ACTION_EMERGENCY_ALERT" in guard_kt and "ACTION_EMERGENCY_DISMISSED" in guard_kt
            em_status = engine.get_emergency_status()
            assert "status_summary" in em_status and "pond_status_label" in em_status and "recommended_action" in em_status
            assert 'id="aquaAuthTransition"' in html
            assert 'id="loginBgVideo"' in html and 'assets/login-pond-bg.mp4' in html
            assert (ROOT_DIR / "frontend" / "assets" / "login-pond-bg.mp4").exists()
            assert 'id="pondAssistantBox"' not in html
            # Test answer_pond_question live analysis + Telugu reply
            ans_en = engine.calibrator.answer_pond_question("How is my pond right now?", engine.get_state(), lang="en")
            assert ans_en["answer"] and ans_en["speech_lang"] == "en-IN"
            ans_te = engine.calibrator.answer_pond_question("How is my pond right now?", engine.get_state(), lang="te")
            assert ans_te["speech_lang"] == "te-IN" and ans_te["spoken_answer"]
            del engine
            gc.collect()
            print("Emergency alarm sync & Android companion checks passed.")


def test_r4_rbac_validation_ratelimit_audit() -> None:
    import gc
    import sqlite3
    import backend.pondproof_engine as pe_mod

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmpdir:
        tmp_db = Path(tmpdir) / "r4_sec_test.db"
        with patch.object(pe_mod, "DB_PATH", tmp_db):
            engine = PondProofEngine(
                calibrator=SpeciesCalibrationManager(db_path=tmp_db)
            )
            app = make_app(engine=engine)
            if hasattr(asyncio, "WindowsSelectorEventLoopPolicy"):
                asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
            ready = threading.Event()
            holder: dict[str, object] = {}

            def _run_r4_loop() -> None:
                loop = asyncio.new_event_loop()
                asyncio.set_event_loop(loop)
                srv = app.listen(18771, address="127.0.0.1")
                holder["loop"] = loop
                ready.set()
                loop.run_forever()
                srv.stop()
                loop.close()

            t = threading.Thread(target=_run_r4_loop, daemon=True)
            t.start()
            assert ready.wait(timeout=5.0)
            base = "http://127.0.0.1:18771"
            try:
                # 1) Unauthenticated protected endpoints -> 401
                with httpx.Client(timeout=10.0, headers={"Connection": "close"}) as anon:
                    assert anon.get(f"{base}/api/r4/audit-log").status_code == 401
                    assert anon.post(f"{base}/api/thresholds", json={"thresholds": {"do_min": 5.0}}).status_code == 401
                    assert anon.post(f"{base}/api/manual-controls", json={"aerator_running": True}).status_code == 401

                # 2) Farmer role -> allowed R3 log & emergency ack, 403 on Tech & Admin actions
                with httpx.Client(timeout=10.0, headers={"Connection": "close"}) as farmer_cli:
                    fl = farmer_cli.post(
                        f"{base}/api/auth/login",
                        json={"username": "farmer@pondproof.ai", "password": "farmer123"},
                    )
                    assert fl.status_code == 200 and fl.json()["role"] == "farmer"
                    assert farmer_cli.post(f"{base}/api/requirements/r2/inject", json={"event_type": "stuck"}).status_code == 403
                    assert farmer_cli.post(f"{base}/api/manual-controls", json={"aerator_running": False}).status_code == 403
                    assert farmer_cli.post(f"{base}/api/thresholds", json={"thresholds": {"do_min": 5.0}}).status_code == 403
                    assert farmer_cli.get(f"{base}/api/r4/audit-log").status_code == 403
                    assert farmer_cli.post(f"{base}/api/emergency/ack", json={}).status_code == 200

                # 3) Technician role -> allowed R2 inject & controls, 403 on Admin actions
                with httpx.Client(timeout=10.0, headers={"Connection": "close"}) as tech_cli:
                    tl = tech_cli.post(
                        f"{base}/api/auth/login",
                        json={"username": "tech@pondproof.ai", "password": "tech123"},
                    )
                    assert tl.status_code == 200 and tl.json()["role"] == "technician"
                    assert tech_cli.post(f"{base}/api/requirements/r2/inject", json={"event_type": "stuck"}).status_code == 200
                    assert tech_cli.post(f"{base}/api/manual-controls", json={"aerator_running": True}).status_code == 200
                    assert tech_cli.post(f"{base}/api/thresholds", json={"thresholds": {"do_min": 5.0}}).status_code == 403
                    assert tech_cli.get(f"{base}/api/r4/audit-log").status_code == 403

                # 4) Admin role -> allowed thresholds & audit-log, + Input validation + Rate limit 429
                with httpx.Client(timeout=10.0, headers={"Connection": "close"}) as admin_cli:
                    al = admin_cli.post(
                        f"{base}/api/auth/login",
                        json={"username": "admin@pondproof.ai", "password": "admin123"},
                    )
                    assert al.status_code == 200 and al.json()["role"] == "admin"
                    assert "password" not in al.text.lower()
                    assert admin_cli.post(f"{base}/api/thresholds", json={"thresholds": {"do_min": 5.2}}).status_code == 200

                    # Input validation returns 400 cleanly
                    assert admin_cli.post(f"{base}/api/telemetry", json={"do_mg_l": "bad_value"}).status_code == 400
                    assert admin_cli.post(f"{base}/api/telemetry", json={"do_mg_l": 999.0}).status_code == 400
                    assert admin_cli.post(f"{base}/api/thresholds", json={"thresholds": {"do_min": -5}}).status_code == 400

                    # Trigger sliding-window rate limiter -> 429
                    statuses = [
                        admin_cli.post(f"{base}/api/r4/rate-limit-probe", json={}).status_code
                        for _ in range(8)
                    ]
                    assert statuses[:6] == [200] * 6
                    assert 429 in statuses[6:], f"Expected 429 in {statuses}"

                    # Admin audit log contains logins, 403 denials, 429 throttling, threshold update
                    audit = admin_cli.get(f"{base}/api/r4/audit-log?limit=50").json()
                    assert audit["ok"] is True
                    actions = {entry["action"] for entry in audit["logs"]}
                    assert "LOGIN_SUCCESS" in actions
                    assert "RBAC_DENIED_403" in actions
                    assert "RATE_LIMIT_429" in actions
                    assert "THRESHOLDS_UPDATED" in actions
                    assert "farmer123" not in str(audit) and "admin123" not in str(audit)
            finally:
                holder["loop"].call_soon_threadsafe(holder["loop"].stop)
                t.join(timeout=3.0)

            # 5) Verify salted PBKDF2 hashes in SQLite users table (no plaintext passwords)
            conn = sqlite3.connect(tmp_db)
            rows = conn.execute("SELECT username, role, password_hash FROM users").fetchall()
            conn.close()
            assert {r[1] for r in rows} == {"farmer", "technician", "admin"}
            for _, _, ph in rows:
                assert ph.startswith("pbkdf2_sha256$")
                assert len(ph.split("$")) == 4
                assert "farmer123" not in ph and "tech123" not in ph and "admin123" not in ph
            del engine
            gc.collect()
            print("R4 RBAC (403), validation (400), rate limit (429), password hashing & audit log checks passed.")


def test_r5_i18n_voice_onboarding_mobile_and_a11y() -> None:
    html = (ROOT_DIR / "frontend" / "index.html").read_text(encoding="utf-8")
    css = (ROOT_DIR / "frontend" / "styles.css").read_text(encoding="utf-8")
    i18n_js = (ROOT_DIR / "frontend" / "i18n_r5.js").read_text(encoding="utf-8")

    # 1) Language switch + EN/Telugu/Hindi dictionaries + TTS
    assert 'id="globalLangBar"' in html
    assert 'data-global-lang="en"' in html
    assert 'data-global-lang="te"' in html
    assert 'data-global-lang="hi"' in html
    assert 'data-global-lang="ta"' in html
    assert 'data-global-lang="kn"' in html
    assert 'data-global-lang="ml"' in html
    assert 'data-global-lang="bn"' in html
    assert 'i18n_r5.js' in html
    for token in ("te-IN", "hi-IN", "ta-IN", "kn-IN", "ml-IN", "bn-IN", "en-IN", "/api/voice-tts", "speechSynthesis", "TRANSLATIONS", "ONBOARDING_STEPS"):
        assert token in i18n_js, f"Missing {token} in i18n_r5.js"
    assert "డాష్‌బోర్డ్" in i18n_js and "डैशबोर्ड" in i18n_js
    assert "டாஷ்போர்டு" in i18n_js and "ಡ್ಯಾಶ್‌ಬೋರ್ಡ್" in i18n_js
    mobile_html = (ROOT_DIR / "frontend" / "mobile.html").read_text(encoding="utf-8")
    assert 'value="kn"' in mobile_html and 'value="ml"' in mobile_html and '/api/voice-tts' in mobile_html

    # 2) Voice output & Alert reader controls
    assert 'id="speakAdvisoryBtn"' in html
    assert 'id="speakLatestAlertBtn"' in html
    assert 'id="r5AutoSpeakToggle"' in html
    assert 'id="r5SpeechCaption"' in html

    # 3) Onboarding <= 5 steps + Replay button
    assert 'id="r5OnboardingModal"' in html
    assert 'id="replayOnboardingBtn"' in html
    assert 'id="r5OnboardSpeakBtn"' in html
    assert "STEP 4 OF 4" in i18n_js and "STEP 6" not in i18n_js

    # 4) Accessibility landmarks & 360px responsive zero-overflow rules
    assert 'name="description"' in html
    assert 'class="skip-to-content"' in html
    assert 'id="mainContent"' in html
    assert 'aria-label="User ID or Email"' in html
    assert "overflow-x: hidden;" in css
    assert ":focus-visible" in css
    assert "@media (max-width: 480px)" in css

    # Verify all <img> tags in index.html carry an alt attribute
    import re
    for img_tag in re.findall(r"<img\b[^>]*>", html):
        assert "alt=" in img_tag, f"Missing alt attribute on {img_tag}"

    # 5) Multilingual backend voice script endpoints + Neural/Google TTS synthesis check
    from backend.frontier_features import build_voice_advisory, prepare_tts_text, synthesize_crisp_tts_audio
    for lcode, bcp in [("te", "te-IN"), ("hi", "hi-IN"), ("ta", "ta-IN"), ("kn", "kn-IN"), ("ml", "ml-IN"), ("bn", "bn-IN")]:
        v = build_voice_advisory({"latest": {"has_live_data": False}}, lang=lcode)
        assert v["speech_lang"] == bcp and v["script"]
    assert "milligrams per liter" in prepare_tts_text("DO is 6.2 mg/L", "en")
    with patch("backend.frontier_features._synthesize_gtts_sync", return_value=b"ID3_MOCK_GTTS_AUDIO"):
        audio, eng_used = synthesize_crisp_tts_audio("Pond is healthy. DO is 6.2 mg/L", lang="kn", engine_pref="auto")
        assert audio == b"ID3_MOCK_GTTS_AUDIO" and eng_used == "google-tts"
    with patch("backend.frontier_features._synthesize_gtts_sync", side_effect=RuntimeError("offline")), \
         patch("backend.frontier_features._synthesize_edge_tts_sync", return_value=b"ID3_MOCK_EDGE_AUDIO"):
        audio2, eng_used2 = synthesize_crisp_tts_audio("Fresh neural check. DO is 6.2 mg/L", lang="ta", engine_pref="auto")
        assert audio2 == b"ID3_MOCK_EDGE_AUDIO" and eng_used2 == "neural-hd"
    print("R5 Multilingual (EN/TE/HI/TA/KN/ML/BN) i18n, HD TTS, 360px layout, accessibility & onboarding checks passed.")


if __name__ == "__main__":
    test_engine_and_scenarios()
    test_gemini_species_calibration()
    test_http_server_endpoints()
    test_r1_dual_pond_and_requirements_ui()
    test_r2_fault_vs_anomaly_and_do_prediction()
    test_r3_guided_investigation_telugu_and_pdf()
    test_emergency_alarm_and_android_companion()
    test_r4_rbac_validation_ratelimit_audit()
    test_r5_i18n_voice_onboarding_mobile_and_a11y()
