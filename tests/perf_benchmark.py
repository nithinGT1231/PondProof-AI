"""
PondProof AI — NFR Performance & Alert Latency Benchmark Script.

Proves NFR-1 ("Alert under 1 minute"), API burst throughput, and ML benchmark timing
against a clean local server instance.
"""

from __future__ import annotations

import asyncio
import math
import statistics
import sys
import tempfile
import threading
import time
from pathlib import Path

import httpx

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from backend.gemini_calibrator import SpeciesCalibrationManager
from backend.pondproof_engine import PondProofEngine
from backend.security_r4 import SecurityManager
from backend.server import make_app


def percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = min(len(ordered) - 1, max(0, math.ceil((pct / 100.0) * len(ordered)) - 1))
    return ordered[idx]


def run_benchmark() -> None:
    if hasattr(asyncio, "WindowsSelectorEventLoopPolicy"):
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmpdir:
        tmp_db = Path(tmpdir) / "perf.db"
        calibrator = SpeciesCalibrationManager(db_path=tmp_db)
        engine = PondProofEngine(calibrator=calibrator)
        app = make_app(engine=engine)
        port = 18790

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
        base = f"http://127.0.0.1:{port}"

        try:
            with httpx.Client(timeout=15.0, headers={"Connection": "close"}) as client:
                login_res = client.post(
                    f"{base}/api/auth/login",
                    json={"username": "tech@pondproof.ai", "password": "tech123"},
                )
                assert login_res.status_code == 200 and login_res.json().get("ok") is True

                # 1. Alert-Under-1-Minute End-to-End Latency (Telemetry -> Emergency/Alert Status)
                alert_latencies_ms: list[float] = []
                for idx in range(20):
                    client.post(
                        f"{base}/api/telemetry",
                        json={
                            "do_mg_l": 6.8,
                            "temp_c": 28.0,
                            "ph": 7.8,
                            "tds_ppt": 18.0,
                            "turbidity_ntu": 32.0,
                        },
                    )
                    t0 = time.perf_counter()
                    post_res = client.post(
                        f"{base}/api/telemetry",
                        json={
                            "do_mg_l": round(3.4 + (idx % 4) * 0.15, 2),
                            "temp_c": 29.0,
                            "ph": 7.7,
                            "tds_ppt": 18.0,
                            "turbidity_ntu": 34.0,
                        },
                    )
                    em_res = client.get(f"{base}/api/emergency/status")
                    elapsed_ms = (time.perf_counter() - t0) * 1000.0
                    assert post_res.status_code == 200
                    assert em_res.status_code == 200 and em_res.json().get("emergency_active") is True
                    alert_latencies_ms.append(elapsed_ms)

                # 2. Read Burst Throughput (100 requests across /api/state and /api/emergency/status)
                read_latencies_ms: list[float] = []
                burst_t0 = time.perf_counter()
                for idx in range(100):
                    t0 = time.perf_counter()
                    endpoint = "/api/state" if idx % 2 == 0 else "/api/emergency/status"
                    res = client.get(f"{base}{endpoint}")
                    assert res.status_code == 200
                    read_latencies_ms.append((time.perf_counter() - t0) * 1000.0)
                burst_total_s = time.perf_counter() - burst_t0
                throughput_rps = 100.0 / max(burst_total_s, 1e-6)

                # 3. R2 20+20 ML Benchmark Latency
                t0 = time.perf_counter()
                bench_res = client.post(f"{base}/api/requirements/r2/benchmark", json={})
                bench_ms = (time.perf_counter() - t0) * 1000.0
                bench_data = bench_res.json().get("benchmark", {})
                assert bench_res.status_code == 200 and bench_data.get("all_classes_pass_80") is True

                max_alert_ms = max(alert_latencies_ms)
                p50_alert_ms = statistics.median(alert_latencies_ms)
                p95_alert_ms = percentile(alert_latencies_ms, 95)
                p95_read_ms = percentile(read_latencies_ms, 95)

                assert max_alert_ms < 60_000.0, f"Alert exceeded 60s budget: {max_alert_ms:.2f} ms"
                assert p95_read_ms < 1_000.0, f"Read p95 too high: {p95_read_ms:.2f} ms"

                print("=== PONDPROOF AI NFR PERFORMANCE REPORT ===")
                print(
                    f"Alert E2E Latency (20 cycles) : min={min(alert_latencies_ms):.2f} ms | "
                    f"p50={p50_alert_ms:.2f} ms | p95={p95_alert_ms:.2f} ms | max={max_alert_ms:.2f} ms "
                    f"(Target < 60000 ms -> PASS)"
                )
                print(
                    f"Read Burst (100 requests)     : p95={p95_read_ms:.2f} ms | "
                    f"throughput={throughput_rps:.1f} req/s (Errors: 0 -> PASS)"
                )
                print(
                    f"R2 20+20 ML Benchmark         : {bench_ms:.2f} ms | "
                    f"80% Rule PASS ({bench_data.get('binary_accuracy_pct')}% binary / "
                    f"{bench_data.get('detailed_accuracy_pct')}% 4-class)"
                )
        finally:
            async_loop = holder["loop"]
            async_loop.call_soon_threadsafe(async_loop.stop)
            thread.join(timeout=3.0)


if __name__ == "__main__":
    run_benchmark()
