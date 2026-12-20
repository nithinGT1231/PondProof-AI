# PondProof AI — Automated Test, Coverage & NFR Performance Evidence

Measured on Windows 11 (`Python 3.12.10`) using `pytest 9.2.0`, `coverage 7.18.0` (`pytest-cov 7.1.0`), and `tests/perf_benchmark.py`.

---

## 1. End-to-End & Unit Test Suite + Code Coverage (`>= 60%` Required)

**Command:**
```bash
python -m pytest tests/test_pondproof.py -v --cov=backend --cov-report=term-missing --cov-fail-under=60
```

**Observed Output:**
```text
============================= test session starts =============================
platform win32 -- Python 3.12.10, pytest-9.2.0, pluggy-1.7.0
collected 9 items

tests/test_pondproof.py::test_engine_and_scenarios PASSED                [ 11%]
tests/test_pondproof.py::test_http_server_endpoints PASSED               [ 22%]
tests/test_pondproof.py::test_gemini_species_calibration PASSED          [ 33%]
tests/test_pondproof.py::test_r1_dual_pond_and_requirements_ui PASSED    [ 44%]
tests/test_pondproof.py::test_r2_fault_vs_anomaly_and_do_prediction PASSED [ 55%]
tests/test_pondproof.py::test_r3_guided_investigation_telugu_and_pdf PASSED [ 66%]
tests/test_pondproof.py::test_emergency_alarm_and_android_companion PASSED [ 77%]
tests/test_pondproof.py::test_r4_rbac_validation_ratelimit_audit PASSED  [ 88%]
tests/test_pondproof.py::test_r5_i18n_voice_onboarding_mobile_and_a11y PASSED [100%]

=============================== tests coverage ================================
Name                           Stmts   Miss  Cover
--------------------------------------------------
backend/frontier_features.py     429    106    75%
backend/gemini_calibrator.py     457    124    73%
backend/pond_doctor.py           289     45    84%
backend/pondproof_engine.py     1311     95    93%
backend/security_r4.py           267     52    81%
backend/server.py                941    369    61%
backend/telegram_notifier.py     164     46    72%
backend/whatsapp_notifier.py     204     84    59%
--------------------------------------------------
TOTAL                           4062    921    77%
Required test coverage of 60% reached. Total coverage: 77.33%
======================== 9 passed in 60.93s (0:01:00) =========================
```

---

## 2. NFR Performance & Alert-Under-1-Minute Benchmark

**Command:**
```bash
python -u tests/perf_benchmark.py
```

**Observed Output:**
```text
=== PONDPROOF AI NFR PERFORMANCE REPORT ===
Alert E2E Latency (20 cycles) : min=73.48 ms | p50=95.31 ms | p95=113.96 ms | max=115.08 ms (Target < 60000 ms -> PASS)
Read Burst (100 requests)     : p95=42.18 ms | throughput=44.5 req/s (Errors: 0 -> PASS)
R2 20+20 ML Benchmark         : 1941.25 ms | 80% Rule PASS (100.0% binary / 100.0% 4-class)
```

- **Alert-Under-1-Minute Target:** Worst-case telemetry-to-emergency-alert latency was **115.08 ms (~0.12 s)** vs. the 60,000 ms (1 minute) threshold.
- **20+20 Fault vs. Anomaly ML Benchmark:** Completed in **1.94 s** with **100.0%** binary accuracy and **100.0%** 4-class accuracy (`all_classes_pass_80 = True`).

---

## 3. Standalone One-Command Verification Runner

**Command:**
```bash
python -u tests/test_pondproof.py
```
- Verified **R1** dual-pond telemetry & threshold alerting, **R2** fault isolation (`Stuck`/`Drift`/`Spike`) + DO crash lead-time prediction, **R3** Telugu checklist + `+30m` follow-up + ReportLab PDF generation, **R4** RBAC (`403`), input validation (`400`), rate limiting (`429`), PBKDF2-SHA256 hashing & Admin audit trail, **R5** EN/TE/HI/TA/KN/ML/BN localization, HD TTS audio endpoints, `360px` zero-scroll layout & onboarding, plus **Android Companion APK (`PondProof-AI.apk` v1.5)** structure and emergency alarm sync.
