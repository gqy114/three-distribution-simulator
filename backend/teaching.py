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
    previous = {h.id: h for h in sample if h.id in tracks}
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
        frame["behaviorAvailable"] = bool(base.rules.candidate and frame["year"])
        frame["behaviorReason"] = (
            None
            if frame["behaviorAvailable"]
            else ("第 0 年无流量" if not frame["year"] else "未启用候选行为")
        )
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
        from .simulation import check_cancelled

        check_cancelled()
        from .vector import Columns

        if isinstance(result.households, Columns):
            _column_frame(frames[y], result, scenario)
            continue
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
        if scenario.rules.candidate:
            bases = dict(result.donor_bases)
            frame["behavior"] = behavior(result.households, bases, scenario, y)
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
                            "propertyIncome": getattr(
                                row, "property_income", row.income - labor
                            ),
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
                if scenario.rules.candidate and req.output_level == "full":
                    tracks[h.id][-1]["flows"].update(individual(row, bases, scenario))
                previous[h.id] = h
        growth = 1.05 ** (y - 1)
        candidate = scenario.rules.candidate
        for g, rate in zip(frame["groups"], inequality.effective_tax_rate_by_group):
            rows = groups[g["id"]]
            if candidate:
                g["behavior"] = behavior(
                    rows, bases, scenario, y, compact=req.output_level == "summary"
                )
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
                        * (
                            r.property_income
                            if candidate
                            else r.income - r.household.labor0 * growth
                        )
                        for r in rows
                    ),
                    "CNY/year",
                )
            )
            g["taxableIncome"] = asdict(
                Metric(
                    fsum(
                        r.household.weight
                        * (
                            max(0, (r.pre_base if candidate else r.income) - r.donation)
                            if r.donation
                            else (r.pre_base if candidate else r.income)
                        )
                        for r in rows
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


def individual(r, bases, scenario):
    amount = bases.get(r.household.id, 0)
    desired = amount * scenario.intensity
    return dict(
        targetConsumption=r.target,
        actualConsumption=r.consumption,
        savingsDrawdown=r.drawdown,
        consumptionShortfall=r.target - r.consumption,
        savingsChange=r.savings_change,
        donationBase=amount,
        desiredDonation=desired,
        actualDonation=r.donation,
        unpaidDonation=desired - r.donation,
        deductibleDonation=min(r.pre_base, r.donation),
        taxSaving=r.tax_saving,
        capitalTax=r.capital_tax,
        progressiveTax=r.tax - r.capital_tax,
        preDeductionBase=r.pre_base,
        postDeductionBase=max(0, r.pre_base - r.donation),
    )


def behavior(rows, bases, scenario, year, compact=False):
    total = fsum(r.household.weight for r in rows)
    short = fsum(r.household.weight for r in rows if r.target > r.consumption)
    empty = fsum(
        r.household.weight
        for r in rows
        if r.opening_savings > 0 and r.household.savings == 0
    )
    # 对各项独立精确求和，不为每户创建展示字典。仅捐赠户需要查表。
    donors = [r for r in rows if r.household.id in bases]

    amounts = dict(
        targetConsumption=fsum(r.target * r.household.weight for r in rows),
        actualConsumption=fsum(r.consumption * r.household.weight for r in rows),
        savingsDrawdown=fsum(r.drawdown * r.household.weight for r in rows),
        charityReceived=fsum(r.charity * r.household.weight for r in rows),
        consumptionShortfall=fsum(
            (r.target - r.consumption) * r.household.weight for r in rows
        ),
        donationBase=fsum(bases[r.household.id] * r.household.weight for r in donors),
        desiredDonation=fsum(
            bases[r.household.id] * scenario.intensity * r.household.weight
            for r in donors
        ),
        actualDonation=fsum(r.donation * r.household.weight for r in rows),
        taxSaving=fsum(r.tax_saving * r.household.weight for r in rows),
    )
    if not compact:
        amounts.update(
            savingsChange=fsum(r.savings_change * r.household.weight for r in rows),
            unpaidDonation=fsum(
                (bases[r.household.id] * scenario.intensity - r.donation)
                * r.household.weight
                for r in donors
            ),
            deductibleDonation=fsum(
                min(r.pre_base, r.donation) * r.household.weight for r in donors
            ),
            capitalTax=fsum(r.capital_tax * r.household.weight for r in rows),
            progressiveTax=fsum(
                (r.tax - r.capital_tax) * r.household.weight for r in rows
            ),
            preDeductionBase=fsum(r.pre_base * r.household.weight for r in rows),
            postDeductionBase=fsum(
                (max(0, r.pre_base - r.donation) if r.donation else r.pre_base)
                * r.household.weight
                for r in rows
            ),
        )
    out = {k: asdict(Metric(v, "CNY/year")) for k, v in amounts.items()}
    out["shortfallHouseholds"] = asdict(Metric(short, "household"))
    out["exhaustedHouseholds"] = asdict(Metric(empty, "household"))
    if not compact:
        out["exemption"] = asdict(
            Metric(scenario.rules.candidate.allowance(year - 1), "CNY/household/year")
        )
        out["shortfallShare"] = asdict(
            Metric(short / total, "ratio")
            if total
            else Metric.unavailable("ratio", "空组")
        )
    return out


def _column_frame(frame, result, scenario):
    """固定初始组摘要，复用年度列及已算的分组总额，不构造逐户展示记录。"""
    import numpy as np
    from .inequality import _gini, _ratio
    from .vector import total

    rows = result.households
    f = rows.fields
    s = rows.sample
    w = s.weight
    weight = w.tolist()
    n = fsum(weight)
    disposable = f["income"] - f["tax"] - f["donation"]
    post = disposable + f["medical"] + f["charity"]
    frame["inequality"] = {
        k: asdict(_gini(x.tolist(), weight, n))
        for k, x in (
            ("income_gini_pretax", f["income"]),
            ("income_gini_posttax", post),
            ("wealth_gini", f["wealth"]),
        )
    }
    taxable = np.maximum(0, f.get("pre_base", f["income"]) - f["donation"])
    prop = (
        f["property_income"]
        if "property_income" in f
        else f["income"] - s.labor * (1.05 ** (result.year - 1))
    )

    def metric(x, unit="CNY/year"):
        return asdict(Metric(x, unit))

    c = scenario.rules.candidate
    if c:
        base = np.zeros_like(w)
        base[s.high] = [amount for _, amount in result.donor_bases]
        desired = base * scenario.intensity
        shortfall = f["target"] - f["consumption"]
        weighted = {
            k: v * w
            for k, v in {
                "targetConsumption": f["target"],
                "savingsDrawdown": f["drawdown"],
                "consumptionShortfall": shortfall,
                "donationBase": base,
                "desiredDonation": desired,
                "taxSaving": f["tax_saving"],
                "shortfallHouseholds": shortfall > 0,
                "exhaustedHouseholds": (f["opening_savings"] > 0) & (f["savings"] == 0),
            }.items()
        }

        def aggregate(idx, consumption, donation, charity):
            out = {
                k: metric(
                    total(v[idx]),
                    "household" if k.endswith("Households") else "CNY/year",
                )
                for k, v in weighted.items()
            }
            out.update(
                actualConsumption=consumption,
                actualDonation=donation,
                charityReceived=charity,
            )
            return out

        behavior = aggregate(
            slice(None),
            frame["consumption"],
            frame["donation"],
            frame["charityTransfer"],
        )
        for k, v in {
            "savingsChange": f["savings_change"],
            "unpaidDonation": desired - f["donation"],
            "deductibleDonation": np.minimum(f["pre_base"], f["donation"]),
            "capitalTax": f["capital_tax"],
            "progressiveTax": f["tax"] - f["capital_tax"],
            "preDeductionBase": f["pre_base"],
            "postDeductionBase": taxable,
        }.items():
            behavior[k] = metric(total(w * v))
        behavior["shortfallShare"] = metric(
            behavior["shortfallHouseholds"]["value"] / n, "ratio"
        )
        behavior["exemption"] = metric(
            c.allowance(result.year - 1), "CNY/household/year"
        )
        frame["behavior"] = behavior
    cash = w * (disposable + f["charity"] + f["medical"])
    for g in frame["groups"]:
        idx = s.groups[g["id"]]

        # 保持原有效税率逐项累加的舍入顺序，金额仍用 fsum。
        def cumulative(name):
            return float(np.cumsum(w[idx] * f[name][idx])[-1]) if len(idx) else 0.0

        g["effectiveTaxRate"] = asdict(
            _ratio(
                cumulative("tax"),
                cumulative("income"),
                "ratio",
                "该组初次分配收入非正，有效税率不可用",
            )
        )
        g["taxPaid"] = g["taxTotal"]
        g["socialSecurityIncome"] = g["medicalTransferTotal"]
        g["propertyIncome"] = metric(total(w[idx] * prop[idx]))
        g["disposableIncome"] = metric(total(cash[idx]))
        g["taxableIncome"] = metric(total(w[idx] * taxable[idx]))
        if c:
            g["behavior"] = aggregate(
                idx,
                metric(total(w[idx] * f["consumption"][idx])),
                g["donationTotal"],
                g["charityTransferTotal"],
            )
    frame["disposableIncome"] = metric(
        fsum(g["disposableIncome"]["value"] for g in frame["groups"])
    )
