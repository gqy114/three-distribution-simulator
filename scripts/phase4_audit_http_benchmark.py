"""Independent loopback HTTP benchmark for a target checkout.

Measures full response read (including body), separate timing/memory concerns,
and cache miss/fill/hit on Windows. The target server runs in a separate process
started with the target repository on PYTHONPATH. No production files are modified.

Usage:
  <venv-python> -B scripts/phase4_audit_http_benchmark.py \
      --repo <checkout> --level summary|full|legacy --size 3000 --years 50 \
      --repeat 3 --out-json <file>
"""

import argparse
import ctypes
import json
import os
import random
import socket
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.request import Request, urlopen


GROUPS = ("low", "lower_mid", "mid", "upper_mid", "high")


def fixture_payload(size, years, level):
    rng = random.Random(42)
    households = []
    for i in range(size):
        households.append({
            "id": str(i), "group": GROUPS[i % 5], "people": i % 4 + 1,
            "weight": 1.0,
            "labor0": 30000 * (1 + i % 5) + rng.random() * 10000,
            "savings": rng.random() * 50000,
            "fixed_assets": rng.random() * 200000,
            "epsilon": 0.0,
        })
    baseline = {
        "thresholds": [30000, 60000, 100000, 200000],
        "wealth_basis": "net", "debt_half_width": 0,
        "tax_base": "primary_income", "deduction": "same_year_no_carry",
        "tax_schedule": "five_bracket", "medical_standard": 1500,
        "medical_scope": "low", "medical_surplus": "carry",
        "charity": "cash_equal_low", "spending_fraction": 0.6,
        "donation_funding": "liquid_before_deduction",
        "rates": [0.05, 0.1, 0.2, 0.3, 0.35],
        "intensity": 1.0, "donation_yuan": 500,
    }
    payload = {
        "years": years, "seed": 42, "households": households,
        "accounts": {"medical": 0, "government": 0, "charity": 0},
        "baseline": baseline,
        "grouping": {"mode": "fixed_initial", "income_measure": "annual_income",
                     "update_timing": "each_snapshot"},
        "policy": {"intensity": 2.0},
        "intervention_year": years * 3 // 10,
        "mode": "ordinary", "cache": False,
    }
    if level != "legacy":
        payload["output_level"] = level
    return payload


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def peak_rss_mib(pid):
    """PeakWorkingSetSize of another Windows process, or None if unavailable."""
    if sys.platform != "win32":
        return None
    try:
        class PMC(ctypes.Structure):
            _fields_ = [
                ("cb", ctypes.c_ulong), ("PageFaultCount", ctypes.c_ulong),
                ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
                ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t),
            ]
        PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
        PROCESS_VM_READ = 0x0010
        kernel32 = ctypes.windll.kernel32
        kernel32.OpenProcess.restype = ctypes.c_void_p
        handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION | PROCESS_VM_READ,
                                      False, pid)
        if not handle:
            return None
        try:
            counters = PMC()
            counters.cb = ctypes.sizeof(counters)
            psapi = ctypes.windll.psapi
            psapi.GetProcessMemoryInfo.argtypes = [
                ctypes.c_void_p, ctypes.POINTER(PMC), ctypes.c_ulong]
            psapi.GetProcessMemoryInfo.restype = ctypes.c_int
            if not psapi.GetProcessMemoryInfo(handle, ctypes.byref(counters), counters.cb):
                return None
            return counters.PeakWorkingSetSize / (1024 * 1024)
        finally:
            kernel32.CloseHandle(handle)
    except Exception:
        return None


def wait_health(base_url, timeout=90):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            with urlopen(base_url + "/api/health", timeout=1) as response:
                if response.status == 200:
                    return True
        except Exception:
            time.sleep(0.1)
    return False


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", required=True)
    parser.add_argument("--level", choices=("summary", "full", "legacy"), required=True)
    parser.add_argument("--size", type=int, default=3000)
    parser.add_argument("--years", type=int, default=50)
    parser.add_argument("--repeat", type=int, default=3)
    parser.add_argument("--out-json")
    parser.add_argument("--port", type=int)
    args = parser.parse_args()
    repo = Path(args.repo).resolve()
    port = args.port or free_port()
    base_url = f"http://127.0.0.1:{port}"
    payload = fixture_payload(args.size, args.years, args.level)
    payload_path = Path(tempfile.mkdtemp(prefix="phase41-http-")) / "payload.json"
    payload_path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    del payload
    env = dict(os.environ)
    env["PYTHONPATH"] = str(repo)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    log_path = payload_path.with_suffix(".log")
    peak_path = payload_path.with_suffix(".peak")
    server_code = r'''
import ctypes, sys, threading, time, uvicorn
from backend.api import app

def own_peak():
    if sys.platform != "win32":
        try:
            import resource
            return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.0
        except Exception:
            return 0.0
    class PMC(ctypes.Structure):
        _fields_ = [
            ("cb", ctypes.c_ulong), ("PageFaultCount", ctypes.c_ulong),
            ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
            ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t),
            ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t), ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
            ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t),
        ]
    counters = PMC(); counters.cb = ctypes.sizeof(counters)
    psapi = ctypes.windll.psapi; kernel32 = ctypes.windll.kernel32
    psapi.GetProcessMemoryInfo.argtypes = [ctypes.c_void_p, ctypes.POINTER(PMC), ctypes.c_ulong]
    psapi.GetProcessMemoryInfo.restype = ctypes.c_int
    kernel32.GetCurrentProcess.restype = ctypes.c_void_p
    psapi.GetProcessMemoryInfo(kernel32.GetCurrentProcess(), ctypes.byref(counters), counters.cb)
    return counters.PeakWorkingSetSize / (1024 * 1024)

def monitor(path):
    while True:
        try:
            open(path, "w").write(str(own_peak()))
        except Exception:
            pass
        time.sleep(0.2)

peak_path = sys.argv[2]
threading.Thread(target=monitor, args=(peak_path,), daemon=True).start()
uvicorn.run(app, host="127.0.0.1", port=int(sys.argv[1]), log_level="warning")
'''
    with log_path.open("wb") as log:
        started = time.perf_counter()
        server = subprocess.Popen(
            [sys.executable, "-B", "-c", server_code, str(port), str(peak_path)],
            cwd=str(repo), env=env, stdout=log, stderr=log,
        )
        try:
            if not wait_health(base_url):
                raise RuntimeError("server did not start; log tail: " +
                                   log_path.read_text(encoding="utf-8", errors="replace")[-1200:])
            startup_s = time.perf_counter() - started
            url = base_url + "/api/compare"
            loaded = json.loads(payload_path.read_text(encoding="utf-8"))
            body_false = json.dumps(dict(loaded, cache=False), ensure_ascii=False,
                                    separators=(",", ":")).encode()
            body_true = json.dumps(dict(loaded, cache=True), ensure_ascii=False,
                                   separators=(",", ":")).encode()

            def call(body):
                request = Request(url, data=body, headers={"Content-Type": "application/json"})
                start = time.perf_counter()
                with urlopen(request, timeout=180) as response:
                    raw = response.read()
                elapsed = time.perf_counter() - start
                parsed = json.loads(raw)
                return {
                    "seconds": round(elapsed, 6), "bytes": len(raw),
                    "cache": parsed.get("cache"), "frames": len(parsed.get("baseline", [])),
                    "outputLevel": parsed.get("outputLevel"),
                }

            # first request after server readiness is recorded separately (cold request)
            cold = call(body_false)
            disabled = [cold["seconds"]] + [call(body_false)["seconds"] for _ in range(args.repeat)]
            fill = call(body_true)  # first cache=True request: fills baseline/response caches
            hits = [call(body_true) for _ in range(args.repeat)]
            time.sleep(0.5)
            try:
                peak = float(peak_path.read_text(encoding="utf-8").strip())
            except Exception:
                peak = peak_rss_mib(server.pid)
            result = {
                "repo": str(repo), "level": args.level, "size": args.size,
                "years": args.years, "repeat": args.repeat,
                "python": sys.version.split()[0],
                "startup_to_health_seconds": round(startup_s, 6),
                "cold_first_request": cold,
                "cache_disabled_requests_seconds": disabled,
                "cache_disabled_median_seconds": statistics.median(disabled[1:] if len(disabled) > 1 else disabled),
                "first_cache_fill": fill,
                "cache_hit_requests": hits,
                "cache_hit_median_seconds": statistics.median(x["seconds"] for x in hits),
                "response_bytes": fill["bytes"],
                "server_peak_mib": round(peak, 2) if peak is not None else None,
            }
            text = json.dumps(result, ensure_ascii=False, indent=2)
            if args.out_json:
                Path(args.out_json).write_text(text + "\n", encoding="utf-8")
            print(text)
        finally:
            server.terminate()
            try:
                server.wait(timeout=15)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait(timeout=10)


if __name__ == "__main__":
    main()
