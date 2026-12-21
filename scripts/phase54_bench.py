"""Local HTTP measurement only. Never import these probes from production."""

import csv
import json
import os
import sys
import time
from time import perf_counter as clock


def serve():
    import uvicorn

    from backend import api, service

    probe = {}

    def wrap(module, name, label):
        original = getattr(module, name)

        def timed(*a, **kw):
            start = clock()
            result = original(*a, **kw)
            probe[label] = probe.get(label, 0) + (clock() - start) * 1000
            if label == "simulation":
                probe["calls"] = probe.get("calls", 0) + 1
            if label == "lookup":
                probe["hit"] = int(result[1] is not None)
            return result

        setattr(module, name, timed)

    for module, name, key in [
        (api, "_join", "join"),
        (api, "validate_request", "validate"),
        (api, "calculate", "calc"),
        (api, "expand_request", "load"),
        (service, "_policy_path", "simulation"),
        (service, "observe", "observe"),
        (service, "comparison_from_paths", "summary"),
        (api.cache, "response", "lookup"),
    ]:
        wrap(module, name, key)

    # Isolate only the API module's result encoder.
    class Encoder:
        @staticmethod
        def dumps(*a, **kw):
            t = clock()
            raw = json.dumps(*a, **kw)
            probe["dump"] = (clock() - t) * 1000
            return raw

    api.json = Encoder
    orig = api.execute

    async def execute(*a, **kw):
        probe["parse"] = (clock() - probe["start"]) * 1000 - probe.get("load", 0)
        return await orig(*a, **kw)

    api.execute = execute

    @api.app.middleware("http")
    async def instrument(request, call_next):
        probe.clear()
        probe["start"] = clock()
        resp = await call_next(request)
        probe["server"] = (clock() - probe.pop("start")) * 1000
        probe["peakMiB"] = memory(os.getpid())
        resp.headers["x-profile"] = json.dumps(probe)
        return resp

    uvicorn.run(api.app, host="127.0.0.1", port=18543, log_level="error")


def memory(pid):
    if sys.platform != "win32":
        return 0
    import ctypes as c
    from ctypes import wintypes as w

    class Mem(c.Structure):
        _fields_ = [
            ("cb", w.DWORD),
            ("fault", w.DWORD),
            ("peak", c.c_size_t),
            ("rest", c.c_size_t * 7),
        ]

    k = c.windll.kernel32
    k.OpenProcess.restype = w.HANDLE
    h = w.HANDLE(k.OpenProcess(0x410, False, pid))
    m = Mem()
    try:
        assert c.windll.psapi.GetProcessMemoryInfo(h, c.byref(m), c.sizeof(m))
        return m.peak / 1048576
    finally:
        k.CloseHandle(h)


def main():
    import subprocess

    import httpx

    from backend.presets import B2, VERSION, payload

    with (
        open(sys.argv[1], "x", newline="") as fp,
        httpx.Client(timeout=100, trust_env=False) as client,
    ):
        cols = [
            "sample",
            "mode",
            "case",
            "build",
            "stringify",
            "startup",
            "request",
            "response",
            "http",
            "read",
            "parse",
            "load",
            "join",
            "validate",
            "lookup",
            "hit",
            "calls",
            "simulation",
            "calc",
            "summary",
            "observe",
            "dump",
            "server",
            "peakMiB",
        ]
        writer = csv.DictWriter(fp, fieldnames=cols)
        writer.writeheader()
        for key in [B2, "classroom_1000", "classroom_5000"]:
            for mode in ["full_input", "preset"]:
                start = clock()
                proc = subprocess.Popen(
                    [sys.executable, "-B", "-m", "scripts.phase54_bench", "serve"]
                )
                try:
                    url = "http://127.0.0.1:18543/api/"
                    for _ in range(200):
                        if proc.poll() is not None:
                            raise RuntimeError("startup")
                        try:
                            client.get(url + "health").raise_for_status()
                            break
                        except httpx.ConnectError:
                            time.sleep(0.04)
                    startup = (clock() - start) * 1000
                    for case in ["cold", "off", "fill", "hit", "gift", "tax", "year"]:
                        for i in range(
                            1 if case in ["cold", "fill"] or key.endswith("5000") else 3
                        ):
                            t = clock()
                            req = (
                                payload(key)
                                if mode == "full_input"
                                else {"preset_id": key, "preset_version": VERSION}
                            )
                            req.update(
                                years=50,
                                output_level="summary",
                                cache=case not in ("cold", "off"),
                                intervention_year=10 + i if case == "year" else 15,
                                policy={
                                    "rates": [0.05, 0.10, 0.20, 0.30, 0.38 + 0.01 * i]
                                }
                                if case == "tax"
                                else {
                                    "intensity": 1.4 + i * 0.1 if case == "gift" else 2
                                },
                            )
                            t1 = clock()
                            raw = json.dumps(req, separators=(",", ":")).encode()
                            t2 = clock()
                            with client.stream(
                                "POST",
                                url
                                + "compare"
                                + ("/preset" if mode == "preset" else ""),
                                content=raw,
                                headers={"Content-Type": "application/json"},
                            ) as resp:
                                t3 = clock()
                                content = resp.read()
                                t4 = clock()
                                assert resp.status_code == 200, content[:300]
                                values = json.loads(resp.headers["x-profile"])
                            writer.writerow(
                                dict(
                                    sample=key,
                                    mode=mode,
                                    case=case,
                                    build=(t1 - t) * 1000,
                                    stringify=(t2 - t1) * 1000,
                                    startup=startup,
                                    request=len(raw),
                                    response=len(content),
                                    http=(t4 - t2) * 1000,
                                    read=(t4 - t3) * 1000,
                                    **values,
                                )
                            )
                            fp.flush()
                    print(key, mode, flush=True)
                finally:
                    proc.terminate()
                    proc.wait()


if __name__ == "__main__":
    serve() if sys.argv[1] == "serve" else main()
