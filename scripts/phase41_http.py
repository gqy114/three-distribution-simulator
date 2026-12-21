"""同一虚拟样本，本机回环。每个版本/输出级别单独启动进程。"""

import json
import socket
import statistics
import sys
import time
from collections import Counter
from contextlib import ExitStack
from dataclasses import asdict
from pathlib import Path
from threading import Thread
from unittest.mock import patch
from urllib.request import Request, urlopen

import uvicorn


def main():
    root = Path(sys.argv[1]).resolve()
    sys.path.insert(0, str(root))
    from backend import api, policy_analysis, serialization, service, teaching
    from backend.requests import Comparison
    from scripts.phase4_bench import fixture, peak

    level = sys.argv[2]
    fixture_name = (
        "phase42-test.json" if "--candidate" in sys.argv else "phase4-test.json"
    )
    data = json.loads((root / "examples" / fixture_name).read_bytes())
    data.update(
        years=50,
        intervention_year=15,
        households=[asdict(h) for h in fixture(3000, 50)[0]],
    )
    if level != "legacy":
        data["output_level"] = level
    timings = Counter()

    def timed(fn, key):
        def wrapper(*a, **kw):
            t = time.perf_counter()
            out = fn(*a, **kw)
            timings[key] += time.perf_counter() - t
            return out

        return wrapper

    raw = json.dumps(data).encode()
    parsed = timed(json.loads, "parse")(raw)
    req = timed(Comparison.model_validate, "validate")(parsed)
    if level != "legacy":
        timed(api.validate_request, "domainValidation")(req)
    with ExitStack() as stack:
        for mod, name, key in [
            (Comparison, "inputs", "init"),
            (service, "simulate", "baseline"),
            (service, "_policy_path", "policy"),
            (policy_analysis, "aggregate_snapshot", "stats"),
            (teaching, "compute_inequality", "inequality"),
            (policy_analysis, "_diagnose", "diagnostics"),
            (policy_analysis, "_group_effects", "effects"),
            (teaching, "build_group_history", "grouping"),
            (serialization, "build_group_history", "grouping"),
            (policy_analysis, "build_group_history", "grouping"),
            (service, "interpret", "interpret"),
            (serialization, "_snapshot_payload", "frames"),
            (serialization, "_policy_effects_payload", "effectObjects"),
            (teaching, "asdict", "asdict"),
        ]:
            if hasattr(mod, name):
                stack.enter_context(
                    patch.object(mod, name, timed(getattr(mod, name), key))
                )
        result = service.calculate(req, service.Baselines())
        timed(json.dumps, "json")(
            result, ensure_ascii=False, allow_nan=False, separators=(",", ":")
        )
        del result
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        url = f"http://127.0.0.1:{sock.getsockname()[1]}/api/compare"
        server = uvicorn.Server(uvicorn.Config(api.app, log_level="warning"))
        thread = Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        try:
            for _ in range(200):
                if server.started:
                    break
                time.sleep(0.05)

            def call(cached):
                request = Request(
                    url,
                    json.dumps(dict(data, cache=cached)).encode(),
                    {"Content-Type": "application/json"},
                )
                start = time.perf_counter()
                with urlopen(request, timeout=100) as r:
                    response = r.read()
                took = time.perf_counter() - start
                body = json.loads(response)
                assert (
                    len(body["intervention"]) == 51
                    and body["baseline"][:16] == body["intervention"][:16]
                )
                return took, len(response), body["cache"]

            runs = [call(flag) for flag in [False] * 4 + [True] * 4]
            print(
                json.dumps(
                    {
                        "level": level,
                        "peakMiB": peak(),
                        "stages": timings,
                        "requests": runs,
                        "median": statistics.median(x[0] for x in runs[1:4]),
                        "hit": statistics.median(x[0] for x in runs[5:]),
                    }
                ),
                flush=True,
            )
        finally:
            server.should_exit = True
            thread.join(10)


if __name__ == "__main__":
    main()
