"""Read-only classroom views of an already computed path."""

from collections import Counter
from dataclasses import asdict
from math import fsum

from .formulas import initial_debt
from .inequality import compute_inequality
from .simulation import tax_thresholds_for
from .statistics import Metric
from .units import PERCENT_SCALE


def observe(req, sample, base, policy, switch, path, frames, history, shared=None):
    tracks = {key: [] for key in req.track}
    previous = {h.id: h for h in sample}
    for key, timeline in tracks.items():
        h = previous[key]
        debt = initial_debt(
            h.group,
            h.fixed_assets,
            epsilon=h.epsilon,
            half_width=base.rules.debt_half_width,
        )
        timeline.append(
            {
                "year": 0,
                "group": history[0].current_by_id[key],
                "initialGroup": h.group,
                "savings": h.savings,
                "fixedAssets": h.fixed_assets,
                "debt": debt,
                "netWealth": h.savings + h.fixed_assets - debt,
                "flows": None,
            }
        )
    frames[0]["inequality"] = asdict(
        Metric.unavailable("ratio", "初始快照没有年度收入")
    )
    for frame in frames:
        frame["grouping"]["emptyGroups"] = [
            g["id"] for g in frame["groups"] if not g["sampleHouseholds"]
        ]
        for g in frame["groups"]:
            g["empty"] = not g["sampleHouseholds"]
    if req.initial_incomes is not None:
        tie_info(frames[0], req.initial_incomes.values())
    for result in path:
        y = result.year
        if shared is not None and y <= switch and not tracks:
            frames[y] = dict(shared[y])
            continue
        scenario = base if y <= switch else policy
        active = scenario.rules.tax_schedule == "five_bracket"
        mapping = history[y].current_by_id
        inequality = compute_inequality(
            result,
            group_of=mapping,
            core_only=req.output_level == "summary",
            rates=scenario.rates if active else None,
            thresholds=tax_thresholds_for(scenario, y) if active else None,
        )
        frame = frames[y]
        if frame["grouping"]["mode"] != "fixed_initial":
            if frame["grouping"]["updateTiming"] == "initial_only":
                frame["grouping"]["ties"] = frames[0]["grouping"]["ties"]
            else:
                tie_info(frame, (row.income for row in result.households))
        frame["inequality"] = asdict(inequality)
        if req.output_level == "summary":
            del frame["inequality"]["effective_tax_rate_by_group"]
        groups = {g["id"]: [] for g in frame["groups"]}
        for row in result.households:
            h = row.household
            groups[mapping[h.id]].append(row)
            if h.id in tracks:
                labor = h.labor0 * 1.05 ** (y - 1)
                tracks[h.id].append(
                    {
                        "year": y,
                        "group": mapping[h.id],
                        "initialGroup": h.group,
                        "savings": h.savings,
                        "fixedAssets": h.fixed_assets,
                        "debt": tracks[h.id][0]["debt"],
                        "netWealth": row.wealth,
                        "flows": {
                            "labor": labor,
                            "propertyIncome": row.income - labor,
                            "income": row.income,
                            "tax": row.tax,
                            "donation": row.donation,
                            "medical": row.medical,
                            "charity": row.charity,
                            "consumption": row.consumption,
                            "surplus": h.savings - previous[h.id].savings,
                        },
                    }
                )
                previous[h.id] = h
        for g, rate in zip(frame["groups"], inequality.effective_tax_rate_by_group):
            rows = groups[g["id"]]
            disposable = fsum(
                r.household.weight
                * (r.income - r.tax - r.donation + r.charity + r.medical)
                for r in rows
            )
            g["disposableIncome"] = asdict(Metric(disposable, "CNY/year"))
            g["effectiveTaxRate"] = asdict(rate)
            g["taxPaid"] = g["taxTotal"]
            g["socialSecurityIncome"] = g["medicalTransferTotal"]
            g["propertyIncome"] = asdict(
                Metric(
                    fsum(
                        r.household.weight
                        * (r.income - r.household.labor0 * 1.05 ** (y - 1))
                        for r in rows
                    ),
                    "CNY/year",
                )
            )
            g["taxableIncome"] = asdict(
                Metric(
                    fsum(
                        r.household.weight * max(0, r.income - r.donation) for r in rows
                    ),
                    "CNY/year",
                )
                if active
                else Metric.unavailable("CNY/year", "未启用所得税")
            )
        frame["disposableIncome"] = asdict(
            Metric(
                fsum(g["disposableIncome"]["value"] for g in frame["groups"]),
                "CNY/year",
            )
        )
    for frame in frames:
        for g in frame["groups"]:
            for key in ("socialSecurityFund", "socialSecurityUse"):
                g[key] = asdict(
                    Metric.unavailable("CNY/year", "专项收支见 funding，未按统计组分摊")
                )
    for g in frames[0]["groups"]:
        for key in (
            "disposableIncome",
            "taxPaid",
            "taxableIncome",
            "socialSecurityIncome",
            "propertyIncome",
        ):
            g[key] = frames[0]["totalIncome"]
        g["effectiveTaxRate"] = asdict(Metric.unavailable("ratio", "初始快照无税负"))
    frames[0]["disposableIncome"] = frames[0]["totalIncome"]
    return tracks


def differences(base, policy):
    out = {}
    for key, rows in base.items():
        pairs = []
        for a, b in zip(rows, policy[key], strict=True):
            delta = {
                k: b[k] - a[k] for k in ("savings", "fixedAssets", "debt", "netWealth")
            }
            delta["year"] = a["year"]
            delta["flows"] = (
                {k: b["flows"][k] - v for k, v in a["flows"].items()}
                if a["flows"]
                else None
            )
            pairs.append(delta)
        out[key] = pairs
    return out


def interpret(before, after, dynamic, *, terminal_only=False):
    """Report absolute differences only, including for zero and negative bases."""
    messages = []
    start = max(1, len(before) - 1) if terminal_only else 1
    for a, b in zip(before[start:], after[start:], strict=True):
        year = a["year"]

        def add(key, label, x, y, unit, scale=1, year=year):
            if x is None or y is None:
                return
            delta = (y - x) * scale
            messages.append(
                {
                    "year": year,
                    "metric": key,
                    "baseline": x * scale,
                    "policy": y * scale,
                    "difference": delta,
                    "unit": unit,
                    "text": f"第{year}年模拟中，{label}较基准变化{delta:+.4g}{unit}。",
                }
            )

        low, other = a["groups"][0], b["groups"][0]
        if low["households"] and other["households"]:
            add(
                "low_mean",
                "低收入组户均可支配资源",
                low["disposableIncome"]["value"] / low["households"],
                other["disposableIncome"]["value"] / other["households"],
                "元/户",
            )
        for i, key, label in (
            (0, "wealthShare", "低收入组净财富占比"),
            (-1, "effectiveTaxRate", "高收入组有效税率"),
        ):

            def read(frame, i=i, key=key):
                val = frame["groups"][i][key]
                return val["value"] if isinstance(val, dict) else val

            add(key, label, read(a), read(b), "个百分点", PERCENT_SCALE)
        add(
            "posttax_gini",
            "税后资源基尼系数",
            a["inequality"]["income_gini_posttax"]["value"],
            b["inequality"]["income_gini_posttax"]["value"],
            "",
        )
        for key, label in (
            ("medicalTransfer", "社保医保给付"),
            ("donation", "捐赠总额"),
            ("tax", "所得税总额"),
        ):
            add(key, label, a[key]["value"], b[key]["value"], "元")
    return {
        "basis": "current_group",
        "note": "教学模拟，不作现实预测。"
        + (
            "动态分组时成员可能变化，组间差异不等于同一批家庭的变化。"
            if dynamic
            else "按初始组追踪。"
        ),
        "items": messages,
    }


def tie_info(frame, incomes):
    counts = Counter(incomes)
    group = frame["grouping"]
    group["ties"] = {
        "maxBlock": max(counts.values(), default=0),
        "atThresholds": [counts[x] for x in group["thresholds"] or []],
        "targetSharesOnly": group["mode"] == "weighted_quantile",
    }
