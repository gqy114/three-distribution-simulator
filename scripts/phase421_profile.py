"""summary 热点与分阶段探针。各包含时间有交叠，不能相加。"""

import cProfile
import inspect
import json
import pstats
import sys
from collections import defaultdict
from contextlib import ExitStack
from pathlib import Path
from time import perf_counter as now
from types import SimpleNamespace
from unittest.mock import patch

from phase421_bench import http, payload


def top(source):
    s = pstats.Stats(source).strip_dirs()
    return dict(
        seconds=s.total_tt,
        calls=s.total_calls,
        top=[
            [f"{file}:{line} {name}", n, cum, t, 100 * t / s.total_tt]
            for (file, line, name), (_, n, t, cum, _) in sorted(
                s.stats.items(), key=lambda pair: -pair[1][2]
            )[:15]
        ],
    )


def main():
    root = Path.cwd()
    sys.path.insert(0, str(root))
    from backend import (
        api,
        inequality,
        policy_analysis,
        requests,
        serialization,
        service,
        teaching,
        vector,
    )

    data = payload(root, 3000, 50, True)
    data.update(output_level="summary", cache=False)
    raw = json.dumps(data).encode()
    times = defaultdict(float)

    def measure(name, func, *args, **kwargs):
        t = now()
        try:
            return func(*args, **kwargs)
        finally:
            times[name] += now() - t

    obj = measure("02 JSON解析", json.loads, raw)
    req = measure("03 输入校验", requests.Comparison.model_validate, obj)
    pr = cProfile.Profile()
    pr.runcall(api.encode, req)
    report = {"after": top(pr)}
    if len(sys.argv) > 1:
        report["before"] = top(sys.argv[1])
    original = api.app

    async def observed(scope, receive, send):
        start = now()

        async def stream():
            msg = await receive()
            if (
                scope["type"] == "http"
                and msg["type"] == "http.request"
                and not msg.get("more_body")
            ):
                times.setdefault("01 接收", now() - start)
            return msg

        await original(scope, stream, send)

    with patch.object(api, "app", observed):
        samples = http(
            SimpleNamespace(
                size=3000, years=50, candidate=True, job="summary", repeat=1
            ),
            root,
        )
    times["20 客户端读响应体"] = samples[0][4]

    def wrap(fn, key):
        def instrumented(*args, **kwargs):
            tag = key or ("06 基准" if args[2] is args[3] else "07 政策")
            return measure(tag, fn, *args, **kwargs)

        return instrumented

    with ExitStack() as stack:
        for mod, attr, key in [
            (requests, "HouseholdAgent", "05 家庭构造"),
            (requests.Settings, "scenario", "04 规则构造"),
            (api, "validate_request", "04 参数检查"),
            (service, "_policy_path", None),
            (vector, "property_flow", "08 财产收益"),
            (vector, "donation", "10 捐赠含税"),
            (vector, "consumption", "11 消费储蓄"),
            (vector, "settle", "12 结算"),
            (serialization, "build_group_history", "13 固定分组"),
            (policy_analysis, "aggregate_snapshot", "14 年度聚合"),
            (inequality, "_gini", "15 基尼"),
            (policy_analysis, "_group_effects", "16 政策效果"),
            (service, "interpret", "16 解读"),
            (vector, "audit", "17 复核"),
            (serialization, "_snapshot_payload", "18 快照转换"),
            (teaching, "asdict", "18 教学转字典"),
        ]:
            stack.enter_context(patch.object(mod, attr, wrap(getattr(mod, attr), key)))
        table = vector.table
        stack.enter_context(
            patch.object(vector, "table", lambda *a: wrap(table(*a), "09 累进税"))
        )
        api.validate_request(req)
        result = service.calculate(req, service.Baselines())
        measure(
            "19 编码",
            lambda: json.dumps(
                result, ensure_ascii=False, allow_nan=False, separators=(",", ":")
            ).encode(),
        )
    # 单独探测内联资本税与总账行，避免行跟踪干扰上面的计时。
    fn = inspect.unwrap(vector.run)
    lines, start = inspect.getsourcelines(fn)
    tags = {
        start + i: label
        for i, l in enumerate(lines)
        for prefix, label in [
            ("capital =", "09 资本税"),
            ("change =", "17 总账变动"),
            ("expected =", "17 收支净额"),
        ]
        if l.strip().startswith(prefix)
    }

    def trace(frame, event, arg):
        if frame.f_code != fn.__code__:
            return None
        previous = None

        def step(frame, event, arg):
            nonlocal previous
            if previous:
                times[previous[0]] += now() - previous[1]
            previous = (tags[frame.f_lineno], now()) if frame.f_lineno in tags else None
            return step

        return step

    sys.settrace(trace)
    try:
        service.calculate(req, service.Baselines())
    finally:
        sys.settrace(None)
    data["grouping"].update(
        mode="fixed_threshold",
        tie_method="upper",
        thresholds=[50000, 85000, 120000, 160000],
    )
    data["initial_incomes"] = {h["id"]: h["labor0"] for h in data["households"]}
    with patch.object(
        serialization,
        "build_group_history",
        wrap(serialization.build_group_history, "13 动态分组另测"),
    ):
        service.calculate(requests.Comparison.model_validate(data), service.Baselines())
    report["stages"] = dict(sorted(times.items()))
    Path("docs/phase421-profile.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf8"
    )


if __name__ == "__main__":
    main()
