"""End-to-end verification tests for PONDPROOF AI engine, ML models, and HTTP API."""

from __future__ import annotations

import asyncio
import json
import sys
import tempfile
import threading
import time
from pathlib import Path
from unittest.mock import patch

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
    with tempfile.TemporaryDirectory() as tmpdir:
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
            assert 'data-nav="Requirements"' in html
            assert 'id="view-requirements"' in html
            assert 'id="reqPanel-R1"' in html
            del engine
            gc.collect()
            print("R1 dual-pond & Requirements UI checks passed.")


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

                    # 3) Weekly ReportLab PDF returns valid PDF bytes
                    pdf_res = client.get("http://127.0.0.1:18769/api/requirements/r3/weekly-pdf")
                    assert pdf_res.status_code == 200
                    assert "application/pdf" in pdf_res.headers.get("content-type", "")
                    assert pdf_res.content.startswith(b"%PDF-")
                    assert len(pdf_res.content) > 1000
            finally:
                holder["loop"].call_soon_threadsafe(holder["loop"].stop)
                t.join(timeout=3.0)

            html = (ROOT_DIR / "frontend" / "index.html").read_text(encoding="utf-8")
            assert 'id="r3AnalyticsHub"' in html
            assert 'id="r3StepsList"' in html
            assert 'id="r3DownloadPdfBtn"' in html
            assert 'id="reqPanel-R3"' not in html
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
            finally:
                holder["loop"].call_soon_threadsafe(holder["loop"].stop)
                t.join(timeout=3.0)

            html = (ROOT_DIR / "frontend" / "index.html").read_text(encoding="utf-8")
            assert 'id="pondLoginGate"' in html
            assert 'id="pondLoginForm"' in html
            assert 'id="loginPresetFarmer"' in html
            assert 'id="loginPresetTech"' in html
            assert "sign-up-container" not in html
            assert 'id="emergencyTakeoverOverlay"' in html
            assert 'id="emAckBtn"' in html
            assert 'id="emergencyTestBtn"' in html
            js = (ROOT_DIR / "frontend" / "app.js").read_text(encoding="utf-8")
            assert "window.setPondRole = setPondRole" in js
            assert "android-embed" in js
            assert "allowedMobileViews" in js
            css = (ROOT_DIR / "frontend" / "styles.css").read_text(encoding="utf-8")
            assert "body.android-embed #view-requirements" in css
            nav_menu = (ROOT_DIR / "android_app" / "app" / "src" / "main" / "res" / "menu" / "bottom_nav_menu.xml").read_text(encoding="utf-8")
            assert "nav_dashboard" in nav_menu and "nav_analytics" in nav_menu and "nav_doctor" in nav_menu and "nav_alerts" in nav_menu
            assert "R1/R2" not in nav_menu
            for rel in (
                "android_app/app/src/main/AndroidManifest.xml",
                "android_app/app/src/main/res/layout/activity_main.xml",
                "android_app/app/src/main/res/layout/dialog_server_settings.xml",
                "android_app/app/src/main/res/layout/activity_emergency_alert.xml",
                "android_app/app/src/main/res/menu/bottom_nav_menu.xml",
                "android_app/app/src/main/res/drawable/bg_app_header.xml",
                "android_app/app/src/main/res/drawable/ic_tab_doctor.xml",
                "android_app/app/src/main/java/com/pondproof/companion/MainActivity.kt",
                "android_app/app/src/main/java/com/pondproof/companion/PondGuardService.kt",
                "android_app/app/src/main/java/com/pondproof/companion/EmergencyAlertActivity.kt",
            ):
                assert (ROOT_DIR / rel).exists(), f"Missing {rel}"
            del engine
            gc.collect()
            print("Emergency alarm sync & Android companion checks passed.")


if __name__ == "__main__":
    test_engine_and_scenarios()
    test_gemini_species_calibration()
    test_http_server_endpoints()
    test_r1_dual_pond_and_requirements_ui()
    test_r2_fault_vs_anomaly_and_do_prediction()
    test_r3_guided_investigation_telugu_and_pdf()
    test_emergency_alarm_and_android_companion()
