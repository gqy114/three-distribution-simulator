"""第四阶段独立性能基线（main 原始版本可重复测量）。

固定虚拟样本与参数，与 Codex 第四阶段 `scripts/phase4_bench.py` 的
`fixture`/`jobs` 口径保持一致，便于基线版与优化版直接比较：
- seed=42；五组循环；户权重 1；人数 1～4；扰动 0；虚拟数据，非现实分布；
- 净财富基数、消费比例 0.6、社保结转 1500、公益等额直达；
- 劳动收入基期 30000/60000/90000/120000/150000 + 随机 0~10000；
  储蓄 0~50000；固定资产 0~200000；捐赠基准额 500，强度 1（政策/第三情景 2）；
- 默认 50 年，政策实施年 = years * 3 // 10（默认 15）。
- 六类负载：single / compare / interaction / batch / stats / json。
  - stats 预建仿真路径后只计 `statistics_timeline`（与 Codex 口径一致）；
  - json 为 `serialize_comparison`（比较 + 契约序列化，与 Codex 口径一致）。

计时与内存分开：计时 worker 不开 tracemalloc；内存 worker 单独进程跑一次并记录
进程峰值 RSS（GetProcessMemoryInfo，Windows x64）。每个规模×负载先记录首次运行
（cold），再重复 N 次（默认 3）取中位数。支持 `--repo` 在任意版本（例如 PR #9
detached worktree）上运行同一脚本，使用同一 fixture 与参数。

用法（仓库根目录或任意目录）：
    python -B scripts/phase4_audit_benchmark.py --sizes 100,500,1000,3000
    python -B scripts/phase4_audit_benchmark.py --repo <codex-worktree> --out-csv ...
    python -B scripts/phase4_audit_benchmark.py --profile-size 1000 --profile-job compare \
        --profile-out docs/phase4-audit-profile.json
"""

import argparse
import cProfile
import csv
import ctypes
import json
import os
import platform
import random
import statistics
import subprocess
import sys
import time
from dataclasses import replace
from pathlib import Path

DEFAULT_JOBS = ("single", "compare", "interaction", "batch", "stats", "json")


def _load_backend(repo: Path):
    repo = str(repo.resolve())
    if repo not in sys.path:
        sys.path.insert(0, repo)
    from backend.experiments import ExperimentSpec, run_experiments
    from backend.grouping import GroupingConfig
    from backend.interaction_analysis import analyze_interaction
    from backend.serialization import serialize_comparison
    from backend.simulation import (
        Accounts, HouseholdAgent, Rules, Scenario, compare, simulate,
    )
    from backend.statistics import statistics_timeline
    from reference.model import GROUPS
    return {
        "ExperimentSpec": ExperimentSpec, "run_experiments": run_experiments,
        "GroupingConfig": GroupingConfig, "analyze_interaction": analyze_interaction,
        "serialize_comparison": serialize_comparison, "Accounts": Accounts,
        "HouseholdAgent": HouseholdAgent, "Rules": Rules, "Scenario": Scenario,
        "compare": compare, "simulate": simulate,
        "statistics_timeline": statistics_timeline, "GROUPS": GROUPS,
    }


def fixture(n, years, api=None):
    api = api or _load_backend(Path.cwd())
    Accounts, HouseholdAgent = api["Accounts"], api["HouseholdAgent"]
    Rules, Scenario, GROUPS = api["Rules"], api["Scenario"], api["GROUPS"]
    rng = random.Random(42)
    sample = tuple(
        HouseholdAgent(
            str(i), GROUPS[i % 5], i % 4 + 1, 1.0,
            30000 * (1 + i % 5) + rng.random() * 10000,
            rng.random() * 50000, rng.random() * 200000, 0.0,
        )
        for i in range(n)
    )
    rules = Rules(
        (30000, 60000, 100000, 200000), "net", 0, "primary_income",
        "same_year_no_carry", "five_bracket", 1500, "low", "carry",
        "cash_equal_low", 0.6, "liquid_before_deduction",
    )
    base = Scenario(years, rules, (0.05, 0.1, 0.2, 0.3, 0.35), 1.0, lambda h, t: 500.0)
    return sample, Accounts(0, 0, 0), base


def make_job(name, n, years, api=None):
    api = api or _load_backend(Path.cwd())
    h, a, b = fixture(n, years, api)
    p = replace(b, intensity=2.0)
    k = {"intervention_year": years * 3 // 10}
    g = api["GroupingConfig"]("fixed_initial", "annual_income", "each_snapshot")
    secondary = {"rates": (0.05, 0.1, 0.2, 0.3, 0.4)}
    third = {"intensity": 2.0}
    specs = [
        api["ExperimentSpec"]("2", "tax", secondary),
        api["ExperimentSpec"]("3", "gift", third),
    ]
    if name == "stats":
        path = api["simulate"](h, a, b)
        return lambda: api["statistics_timeline"](h, path, debt_half_width=0)
    if name == "single":
        return lambda: api["simulate"](h, a, b)
    if name == "compare":
        return lambda: api["compare"](h, a, b, p, **k)
    if name == "interaction":
        return lambda: api["analyze_interaction"](
            h, a, b, secondary_changes=secondary, third_changes=third, **k)
    if name == "batch":
        return lambda: api["run_experiments"](h, a, b, specs, **k)
    if name == "json":
        return lambda: api["serialize_comparison"](h, a, b, p, grouping=g, **k)
    raise ValueError("unknown workload: " + name)


def peak_rss_mib():
    if sys.platform == "win32":
        class PROCESS_MEMORY_COUNTERS(ctypes.Structure):
            _fields_ = [
                ("cb", ctypes.c_ulong), ("PageFaultCount", ctypes.c_ulong),
                ("PeakWorkingSetSize", ctypes.c_size_t),
                ("WorkingSetSize", ctypes.c_size_t),
                ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                ("PagefileUsage", ctypes.c_size_t),
                ("PeakPagefileUsage", ctypes.c_size_t),
            ]
        counters = PROCESS_MEMORY_COUNTERS()
        counters.cb = ctypes.sizeof(counters)
        psapi = ctypes.windll.psapi
        kernel32 = ctypes.windll.kernel32
        kernel32.GetCurrentProcess.restype = ctypes.c_void_p
        psapi.GetProcessMemoryInfo.argtypes = [
            ctypes.c_void_p, ctypes.POINTER(PROCESS_MEMORY_COUNTERS), ctypes.c_ulong,
        ]
        psapi.GetProcessMemoryInfo.restype = ctypes.c_int
        handle = kernel32.GetCurrentProcess()
        if not psapi.GetProcessMemoryInfo(handle, ctypes.byref(counters), counters.cb):
            raise OSError("GetProcessMemoryInfo failed")
        return counters.PeakWorkingSetSize / (1024 * 1024)
    import resource
    value = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return value / (1024 * 1024 if sys.platform == "darwin" else 1024)


def hardware():
    info = {
        "platform": platform.platform(),
        "system": platform.system(),
        "release": platform.release(),
        "machine": platform.machine(),
        "processor": platform.processor(),
        "cpu_count": os.cpu_count(),
        "python": sys.version.replace("\n", " "),
        "python_executable": sys.executable,
    }
    if sys.platform == "win32":
        class MEMORYSTATUSEX(ctypes.Structure):
            _fields_ = [
                ("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                ("ullTotalPhys", ctypes.c_ulonglong),
                ("ullAvailPhys", ctypes.c_ulonglong),
                ("ullTotalPageFile", ctypes.c_ulonglong),
                ("ullAvailPageFile", ctypes.c_ulonglong),
                ("ullTotalVirtual", ctypes.c_ulonglong),
                ("ullAvailVirtual", ctypes.c_ulonglong),
                ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
            ]
        status = MEMORYSTATUSEX()
        status.dwLength = ctypes.sizeof(status)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
            info["total_ram_gib"] = round(status.ullTotalPhys / (1024 ** 3), 2)
    try:
        import importlib.metadata as md
        for package in ("numpy", "fastapi", "pydantic", "uvicorn", "httpx"):
            try:
                info[package] = md.version(package)
            except md.PackageNotFoundError:
                pass
    except Exception:
        pass
    return info


def worker(args):
    repo = Path(args.repo).resolve()
    api = _load_backend(repo)
    if args.worker_mode == "profile":
        job = make_job(args.jobs, int(args.sizes), int(args.years), api)
        profiler = cProfile.Profile()
        profiler.enable()
        result = job()
        profiler.disable()
        del result
        rows = []
        for entry in profiler.getstats():
            func, ncalls, ccalls = entry[0], entry[1], entry[2]
            # CPython 3.14 Profile.getstats(): (func, ncalls, ccalls, cumtime, tottime, callers)
            cumtime, tottime = entry[3], entry[4]
            rows.append({
                "function": str(func), "call_count": ncalls, "primitive_calls": ccalls,
                "tottime": round(tottime, 6), "cumtime": round(cumtime, 6),
            })
        rows.sort(key=lambda item: item["cumtime"], reverse=True)
        print(json.dumps({
            "repo": str(repo), "size": int(args.sizes), "years": int(args.years),
            "job": args.jobs, "peak_rss_mib": round(peak_rss_mib(), 2),
            "top_cumulative": rows[:30],
        }, ensure_ascii=False))
        return
    job = make_job(args.jobs, int(args.sizes), int(args.years), api)
    if args.worker_mode == "memory":
        result = job()
        del result
        print(json.dumps({
            "repo": str(repo), "size": int(args.sizes), "years": int(args.years),
            "job": args.jobs, "peak_rss_mib": round(peak_rss_mib(), 2),
        }, ensure_ascii=False))
        return
    times = []
    for _ in range(max(1, args.repeat)):
        start = time.perf_counter()
        result = job()
        elapsed = time.perf_counter() - start
        times.append(elapsed)
        del result
    print(json.dumps({
        "repo": str(repo), "size": int(args.sizes), "years": int(args.years),
        "job": args.jobs, "times": [round(value, 6) for value in times],
        "first": round(times[0], 6),
        "median": round(statistics.median(times), 6),
        "mean": round(statistics.fmean(times), 6),
        "min": round(min(times), 6), "max": round(max(times), 6),
        "repeat": len(times),
    }, ensure_ascii=False))


def run_child(args, extra):
    command = [
        sys.executable, "-B", str(Path(__file__).resolve()),
        "--worker", "--worker-mode", extra["mode"],
        "--repo", str(Path(args.repo).resolve()),
        "--sizes", str(extra["size"]), "--years", str(args.years),
        "--jobs", extra["job"], "--repeat", str(extra.get("repeat", args.repeat)),
    ]
    completed = subprocess.run(command, capture_output=True, text=True, cwd=extra.get(
        "cwd", str(Path(__file__).resolve().parents[1])))
    if completed.returncode != 0:
        raise RuntimeError(
            f"worker failed ({extra['mode']} {extra['job']} size={extra['size']}): "
            + (completed.stderr or completed.stdout)[-1200:])
    return json.loads(completed.stdout.strip().splitlines()[-1])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", default=str(Path(__file__).resolve().parents[1]))
    parser.add_argument("--sizes", default="100,500,1000,3000")
    parser.add_argument("--years", type=int, default=50)
    parser.add_argument("--jobs", default=",".join(DEFAULT_JOBS))
    parser.add_argument("--repeat", type=int, default=3)
    parser.add_argument("--out-json", default="docs/phase4-audit-baseline.json")
    parser.add_argument("--out-csv", default="docs/phase4-audit-baseline.csv")
    parser.add_argument("--profile-size", type=int)
    parser.add_argument("--profile-job", default="compare")
    parser.add_argument("--profile-out", default="docs/phase4-audit-profile.json")
    parser.add_argument("--worker", action="store_true")
    parser.add_argument("--worker-mode", default="timing",
                        choices=("timing", "memory", "profile"))
    args = parser.parse_args()
    if args.worker:
        worker(args)
        return 0
    sizes = [int(value) for value in args.sizes.split(",") if value.strip()]
    jobs = [value for value in args.jobs.split(",") if value.strip()]
    root = Path(__file__).resolve().parents[1]
    out_json = Path(args.out_json)
    out_csv = Path(args.out_csv)
    if not out_json.is_absolute():
        out_json = root / out_json
    if not out_csv.is_absolute():
        out_csv = root / out_csv
    env = hardware()
    env["repo"] = str(Path(args.repo).resolve())
    env["years"] = args.years
    env["repeat"] = args.repeat
    env["sizes"] = sizes
    env["jobs"] = jobs
    env["started_local"] = time.strftime("%Y-%m-%d %H:%M:%S")
    print("environment:", json.dumps({k: env[k] for k in ("platform", "python", "cpu_count")}, ensure_ascii=False), flush=True)
    records = []
    errors = []
    for size in sizes:
        for job in jobs:
            print(f"[timing] {size} households {job} ...", flush=True)
            try:
                timing = run_child(args, {"mode": "timing", "size": size, "job": job,
                                          "repeat": args.repeat,
                                          "cwd": str(Path(args.repo).resolve())})
            except Exception as error:
                errors.append({"size": size, "job": job, "mode": "timing", "error": str(error)})
                print("  ERROR:", error, flush=True)
                continue
            print(f"  first={timing['first']:.3f}s median={timing['median']:.3f}s", flush=True)
            print(f"[memory] {size} households {job} ...", flush=True)
            try:
                memory = run_child(args, {"mode": "memory", "size": size, "job": job,
                                          "repeat": 1,
                                          "cwd": str(Path(args.repo).resolve())})
            except Exception as error:
                errors.append({"size": size, "job": job, "mode": "memory", "error": str(error)})
                print("  ERROR:", error, flush=True)
                memory = {"peak_rss_mib": None}
            records.append({
                "size": size, "years": args.years, "job": job,
                "first_s": timing["first"], "median_s": timing["median"],
                "mean_s": timing["mean"], "min_s": timing["min"], "max_s": timing["max"],
                "repeat": timing["repeat"], "times_s": timing["times"],
                "peak_rss_mib": memory.get("peak_rss_mib"),
            })
            with out_json.open("w", encoding="utf-8") as handle:
                json.dump({"environment": env, "records": records, "errors": errors},
                          handle, ensure_ascii=False, indent=2)
            with out_csv.open("w", encoding="utf-8-sig", newline="") as handle:
                fields = ["size", "years", "job", "first_s", "median_s", "mean_s",
                          "min_s", "max_s", "repeat", "peak_rss_mib"]
                writer = csv.DictWriter(handle, fieldnames=fields)
                writer.writeheader()
                for row in records:
                    writer.writerow({key: row.get(key) for key in fields})
            print(f"  peak_rss={memory.get('peak_rss_mib')} MiB", flush=True)
    if args.profile_size is not None:
        print(f"[profile] {args.profile_size} households {args.profile_job} ...", flush=True)
        profile = run_child(args, {"mode": "profile", "size": args.profile_size,
                                   "job": args.profile_job, "repeat": 1,
                                   "cwd": str(Path(args.repo).resolve())})
        profile["environment"] = env
        out_profile = Path(args.profile_out)
        if not out_profile.is_absolute():
            out_profile = root / out_profile
        out_profile.write_text(json.dumps(profile, ensure_ascii=False, indent=2) + "\n",
                               encoding="utf-8")
    print("done; records:", len(records), "errors:", len(errors), flush=True)
    return 0 if not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
