"""串行基准。用同一份脚本指定不同 --repo，禁止并行运行。"""

import argparse
import json
import platform
import socket
import statistics
import subprocess
import sys
import time
from dataclasses import asdict
from pathlib import Path
from threading import Thread
from urllib.request import Request, urlopen


def payload(root, n, years, candidate):
    from scripts.phase4_bench import fixture

    f = "phase42-test.json" if candidate else "phase4-test.json"
    data = json.loads((root / "examples" / f).read_bytes())
    data.update(
        years=years,
        intervention_year=years * 3 // 10,
        households=[asdict(h) for h in fixture(n, years)[0]],
    )
    return data


def http(args, root):
    import uvicorn

    from backend.api import app

    data = payload(root, args.size, args.years, args.candidate)
    data["output_level"] = args.job
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        url = f"http://127.0.0.1:{sock.getsockname()[1]}/api/compare"
        server = uvicorn.Server(uvicorn.Config(app, log_level="error"))
        thread = Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        try:
            for _ in range(400):
                if server.started:
                    break
                time.sleep(0.025)
            samples = []
            for cache in [False] * args.repeat + [True] * (1 + args.repeat):
                raw = json.dumps(dict(data, cache=cache)).encode()
                t = time.perf_counter()
                req = Request(url, raw, {"Content-Type": "application/json"})
                with urlopen(req, timeout=110) as resp:
                    headers = time.perf_counter()
                    body = resp.read()
                end = time.perf_counter()
                out = json.loads(body)
                assert len(out["baseline"]) == args.years + 1
                assert (
                    out["baseline"][: data["intervention_year"] + 1]
                    == out["intervention"][: data["intervention_year"] + 1]
                )
                samples.append(
                    [out["cache"], end - t, len(raw), len(body), end - headers]
                )
                del out
            assert [s[0] for s in samples] == ["off"] * args.repeat + ["miss"] + [
                "hit"
            ] * args.repeat
            return samples
        finally:
            server.should_exit = True
            thread.join(10)


def worker(args, root):
    from scripts.phase4_bench import jobs, peak

    if args.job in ("summary", "full"):
        samples = http(args, root)
    else:
        job = jobs(args.size, args.years, args.job, args.candidate)
        samples = []
        for _ in range(args.repeat):
            start = time.perf_counter()
            result = job()
            samples.append(["off", time.perf_counter() - start])
            del result
    print(json.dumps({"samples": samples, "peak": peak() if args.memory else None}))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", default=".")
    parser.add_argument("--out")
    parser.add_argument("--repeat", type=int, default=3)
    parser.add_argument("--size", type=int)
    parser.add_argument("--years", type=int)
    parser.add_argument("--job")
    parser.add_argument("--candidate", action="store_true")
    parser.add_argument("--memory", action="store_true")
    args = parser.parse_args()
    root = Path(args.repo).resolve()
    sys.path.insert(0, str(root))
    if args.job:
        worker(args, root)
        return
    dest = Path(args.out)
    data = {
        "python": platform.python_version(),
        "platform": platform.system(),
        "seed": 42,
        "base": subprocess.check_output(
            ["git", "-C", str(root), "rev-parse", "HEAD"], text=True
        ).strip(),
        "rows": [],
    }
    for n, y in ((3000, 50), (100, 10), (500, 50), (1000, 50)):
        for candidate in (True, False):
            names = (
                (
                    "single",
                    "compare",
                    "interaction",
                    "batch",
                    "stats",
                    "json",
                    "summary",
                    "full",
                )
                if n == 3000
                else ("single", "compare", "summary")
            )
            for name in names:
                cmd = [
                    sys.executable,
                    "-B",
                    str(Path(__file__).resolve()),
                    "--repo",
                    str(root),
                    "--job",
                    name,
                    "--size",
                    str(n),
                    "--years",
                    str(y),
                ]
                if candidate:
                    cmd.append("--candidate")
                runs = args.repeat if n == 3000 else 1
                samples = json.loads(
                    subprocess.check_output(cmd + ["--repeat", str(runs)])
                )["samples"]
                peak = json.loads(
                    subprocess.check_output(cmd + ["--repeat", "1", "--memory"])
                )["peak"]
                summary = {}
                for state in ("off", "miss", "hit"):
                    times = [v[1] for v in samples if v[0] == state]
                    if times:
                        summary[state] = [statistics.median(times), max(times)]
                row = dict(
                    n=n,
                    years=y,
                    candidate=candidate,
                    job=name,
                    samples=samples,
                    seconds=summary,
                    peakMiB=peak,
                )
                data["rows"].append(row)
                dest.write_text(
                    json.dumps(data, ensure_ascii=False, indent=1), encoding="utf8"
                )
                print(n, candidate, name, summary, flush=True)


if __name__ == "__main__":
    main()
