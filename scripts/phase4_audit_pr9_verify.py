"""Independent verification probes for Codex PR #9 (FastAPI phase4.2 branch).

Run against a disposable detached worktree checkout, NOT Codex's live worktree:

    <venv-python> -B scripts/phase4_audit_pr9_verify.py --repo <detached-worktree>

The script prints one JSON document with checks and informational findings. It does
not modify the target checkout. It uses examples/phase4-test.json and synthetic
requests only; no real household data.
"""

import argparse
import json
import sys
import tempfile
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", required=True)
    parser.add_argument("--out")
    args = parser.parse_args()
    repo = Path(args.repo).resolve()
    sys.path.insert(0, str(repo))
    from fastapi.testclient import TestClient
    from backend.api import app, cache, slot

    client = TestClient(app)
    checks = []
    findings = []

    def check(name, condition, detail=""):
        checks.append({"name": name, "passed": bool(condition), "detail": str(detail)[:500]})

    def post(path, payload, expected=200):
        response = client.post("/api/" + path, json=payload)
        try:
            body = response.json()
        except Exception:
            body = response.text
        return response.status_code, body

    def error_message(body):
        return body.get("error", {}).get("message") if isinstance(body, dict) else str(body)

    example_path = repo / "examples/phase4-test.json"
    data = json.loads(example_path.read_text(encoding="utf-8"))
    base = {key: value for key, value in data.items() if key not in ("policy", "intervention_year")}

    # 1. Metadata endpoints and unconfirmed defaults
    r = client.get("/api/health")
    health = r.json()
    check("health_200", r.status_code == 200 and health.get("status") == "ok", health)
    r = client.get("/api/parameters")
    meta = r.json()
    items = {item["key"]: item for item in meta.get("parameters", [])}
    check("parameters_200", r.status_code == 200 and len(items) >= 20, len(items))
    check("no_default_thresholds", items.get("baseline.thresholds", {}).get("defaultValue") is None)
    check("labor_growth_fixed", items.get("labor_growth", {}).get("editable") is False)
    check("rate_band_max", items.get("baseline.rates.4", {}).get("max") == 0.4)
    check("five_templates", len(meta.get("templates", [])) == 5)
    timing_meta = next((t for t in meta.get("templates", []) if t.get("id") == "timing"), {})
    check("timing_template_metadata",
          timing_meta.get("changes") == []
          and timing_meta.get("topLevel") == ["intervention_year"]
          and timing_meta.get("requiresPolicy") is True, timing_meta)
    caps_meta = meta.get("capabilities", {})
    check("capabilities_policy_fields",
          isinstance(caps_meta.get("policyFields"), list)
          and set(caps_meta["policyFields"]) == {
              "intensity", "charity", "rates", "thresholds",
              "tax_threshold_schedule", "medical_standard", "medical_surplus"},
          caps_meta.get("policyFields"))
    check("param_model_fields",
          all(items.get(key, {}).get("category") == "MODEL"
              and items.get(key, {}).get("supportsIntervention") is False
              for key in ("baseline.spending_fraction", "baseline.wealth_basis")),
          {key: items.get(key, {}).get("category")
           for key in ("baseline.spending_fraction", "baseline.wealth_basis")})

    # 2. Compare / reset / policy basics
    data_long = dict(base, years=10, intervention_year=3, policy={"intensity": 2.0})
    status, comp = post("compare", data_long)
    check("compare_200", status == 200, status)
    if status == 200:
        check("compare_frames", len(comp.get("baseline", [])) == 11 and len(comp.get("intervention", [])) == 11)
        check("compare_contract_version", comp.get("contractVersion") == "1.0")
        for year in range(0, 4):
            if comp["baseline"][year] != comp["intervention"][year]:
                check("compare_pre_policy_equal", False, f"year {year}")
                break
        else:
            check("compare_pre_policy_equal", True)
        check("capabilities_shape", isinstance(comp.get("capabilities", {}).get("supportedParameters"), list),
              comp.get("capabilities"))
        if "amount" not in comp.get("capabilities", {}).get("supportedParameters", []):
            findings.append({
                "id": "PR9-API-CAPS", "severity": "P2",
                "detail": "response capabilities.supportedParameters omits 'amount' though baseline accepts donation_yuan and frontend exposes amount",
                "actual": comp.get("capabilities"),
            })
    status, reset = post("compare", dict(base, years=3, intervention_year=0, policy={}, template="reset"))
    check("reset_200", status == 200, status)
    if status == 200:
        check("reset_identical", reset.get("baseline") == reset.get("intervention"))
        check("reset_zero_interpretation", all(
            item.get("difference") == 0 for item in reset.get("interpretation", {}).get("items", [])))

    # Policy levers exposed by Changes/parameters actually act; model assumptions only initialize
    for lever, value in (("rates", [0.05, 0.10, 0.20, 0.30, 0.40]),
                         ("thresholds", [30000, 60000, 100000, 250000]),
                         ("medical_standard", 3000.0),
                         ("intensity", 0.0)):
        status, body = post("compare", dict(base, years=3, intervention_year=1,
                                            policy={lever: value}))
        check(f"policy_{lever}", status == 200, (status, error_message(body)))
    for lever, value in (("spending_fraction", 0.5), ("wealth_basis", "assets")):
        status, body = post("compare", dict(base, years=3, intervention_year=1,
                                            policy={lever: value}))
        check(f"policy_{lever}_unsupported",
              status == 422
              and isinstance(body, dict)
              and body.get("error", {}).get("code") == "UNSUPPORTED_POLICY"
              and isinstance(body.get("error", {}).get("message"), str),
              (status, error_message(body)))
        status_base, body_base = post("compare", dict(
            base, years=3, intervention_year=1,
            baseline=dict(base["baseline"], **{lever: value}),
            policy={"intensity": 2.0}))
        check(f"baseline_{lever}_accepted", status_base == 200,
              (status_base, error_message(body_base)))

    # 3. Error handling and limits
    for name, payload, expected in (
        ("unknown_top_field", dict(data_long, unexpected=1), 422),
        ("years_51", dict(data_long, years=51), 422),
        ("years_bool", dict(data_long, years=True), 422),
        ("bad_rates", dict(data_long, policy={"rates": [0.05] * 5}), 422),
        ("negative_intensity", dict(data_long, policy={"intensity": -1}), 422),
        ("bad_track", dict(data_long, track=["missing"]), 422),
    ):
        status, body = post("compare", payload, expected)
        check(name, status == expected and isinstance(body, dict) and "error" in body,
              (status, error_message(body)))
    r = client.post("/api/compare", content="{}", headers={"content-type": "text/plain"})
    check("json_required", r.status_code == 415 and r.json().get("error", {}).get("code") == "JSON_REQUIRED",
          (r.status_code, r.text[:160]))
    r = client.post("/api/compare", content='{"years":NaN}',
                    headers={"content-type": "application/json"})
    check("nan_rejected", r.status_code == 422 and "Traceback" not in r.text, r.text[:160])
    # Policy model assumption is rejected with a specific stable Chinese error
    status, body = post("compare", dict(base, years=3, intervention_year=1,
                                        policy={"spending_fraction": 0.5}))
    check("model_policy_error",
          status == 422 and isinstance(body, dict)
          and body.get("error", {}).get("code") == "UNSUPPORTED_POLICY"
          and body.get("error", {}).get("field") in ("policy", "spending_fraction")
          and "模型假设" in body.get("error", {}).get("message", ""),
          (status, error_message(body)))
    check("no_exception_leak",
          all("Traceback" not in json.dumps(x, ensure_ascii=False)
              for x in (body,)) and "C:\\" not in json.dumps(body, ensure_ascii=False))

    # 4. Cache key / invalidation / eviction (using a multi-year sample)
    cache.paths.clear()
    cache_req = dict(base, years=10, intervention_year=3, policy={"intensity": 2.0}, cache=True)
    status, first = post("compare", cache_req)
    status2, second = post("compare", cache_req)
    check("cache_miss_then_hit", (first.get("cache"), second.get("cache")) == ("miss", "hit"),
          (first.get("cache"), second.get("cache")))
    check("cache_same_baseline", first.get("baseline") == second.get("baseline"))
    status, policy_changed = post("compare", dict(cache_req, policy={"intensity": 3.0}))
    check("cache_policy_change_still_hits_baseline", policy_changed.get("cache") == "hit",
          policy_changed.get("cache"))
    for label, override in (
        ("seed", {"seed": (cache_req.get("seed") or 0) + 1}),
        ("accounts", {"accounts": dict(cache_req["accounts"], medical=cache_req["accounts"]["medical"] + 1)}),
        ("years", {"years": 9}),
    ):
        status, body = post("compare", dict(cache_req, **override))
        check("cache_miss_" + label, status == 200 and body.get("cache") == "miss",
              (status, body.get("cache") if isinstance(body, dict) else body))
    check("cache_bounded", len(cache.paths) <= 2, len(cache.paths))

    # 5. Tracking, flow identity, interpretation
    ids = [str(h["id"]) for h in base["households"]]
    track_req = dict(base, years=4, intervention_year=1, policy={"intensity": 2.0},
                     track=ids)
    status, tracked = post("compare", track_req)
    check("tracking_200", status == 200 and "tracking" in tracked, status)
    if status == 200 and "tracking" in tracked:
        ok_wealth = True
        ok_surplus = True
        for scenario in ("baseline", "intervention"):
            for frame in tracked[scenario]:
                y = frame["year"]
                total = sum(tracked["tracking"][scenario][h["id"]][y]["netWealth"] * h["weight"]
                            for h in base["households"])
                if abs(total - frame["totalNetWealth"]["value"]) > 1e-6:
                    ok_wealth = False
                if y:
                    for h in base["households"]:
                        flows = tracked["tracking"][scenario][h["id"]][y]["flows"]
                        expected = (flows["income"] - flows["tax"] - flows["donation"]
                                    + flows["medical"] + flows["charity"] - flows["consumption"])
                        if abs(flows["surplus"] - expected) > 1e-6:
                            ok_surplus = False
        check("tracking_wealth_reconciles", ok_wealth)
        check("tracking_flow_surplus", ok_surplus)
        check("tracking_year0_flows_null",
              all(tracked["tracking"][s][h["id"]][0]["flows"] is None
                  for s in ("baseline", "intervention") for h in base["households"]))
        interp = tracked.get("interpretation", {})
        items = interp.get("items", [])
        check("interpretation_present", bool(items) and "note" in interp)
        # independent low-mean interpretation check
        if items:
            low_item = next((item for item in items if item.get("metric") == "low_mean"), None)
            if low_item:
                y = low_item["year"]
                bframe = tracked["baseline"][y]["groups"][0]
                iframe = tracked["intervention"][y]["groups"][0]
                expected = (iframe["disposableIncome"]["value"] / iframe["households"]
                            - bframe["disposableIncome"]["value"] / bframe["households"])
                check("interpretation_low_mean", abs(low_item["difference"] - expected) < 1e-6,
                      (low_item["difference"], expected))

    # 6. Ordinary vs professional mode uses the same calculation
    ordinary = post("compare", data_long)[1]
    professional = post("compare", dict(data_long, mode="professional"))[1]
    check("mode_same_result", ordinary == professional)

    # 7. Dynamic grouping identity and execution path
    dyn = dict(
        base, years=3, intervention_year=1, policy={"intensity": 2.0},
        grouping={"mode": "fixed_threshold", "income_measure": "annual_income",
                  "thresholds": [1, 2, 3, 4], "tie_method": "lower",
                  "update_timing": "each_snapshot"},
        initial_incomes={hid: 0 for hid in ids}, track=[ids[-1]],
    )
    status, dyn_result = post("compare", dyn)
    check("dynamic_grouping_200", status == 200 and "tracking" in dyn_result,
          (status, error_message(dyn_result)))
    if status == 200:
        track = dyn_result["tracking"]["baseline"][ids[-1]]
        check("dynamic_tracking_years", [row["year"] for row in track] == [0, 1, 2, 3],
              [row["year"] for row in track])
        check("dynamic_tracking_stable_id", all("initialGroup" in row and "group" in row for row in track))

    # 8. Template timing consistency with metadata
    status, timing_out = post("compare", dict(base, years=3, intervention_year=2,
                                              template="timing", policy={"intensity": 2.0}))
    check("timing_template_200", status == 200, (status, error_message(timing_out)))
    status_bad, body_bad = post("compare", dict(base, years=3, intervention_year=2,
                                                template="timing", policy={}))
    check("timing_empty_rejected", status_bad == 422, (status_bad, error_message(body_bad)))
    if status == 200:
        check("timing_policy_effective",
              any(timing_out["baseline"][i] != timing_out["intervention"][i]
                  for i in range(1, len(timing_out["baseline"]))),
              "timing template produced no policy effect")
        check("timing_metadata_consistent",
              timing_meta.get("changes") == []
              and timing_meta.get("topLevel") == ["intervention_year"]
              and timing_meta.get("requiresPolicy") is True,
              timing_meta)

    # 9. Busy / health while busy
    slot.acquire()
    try:
        status_busy, body_busy = post("compare", data_long)
        check("busy_429", status_busy == 429 and body_busy.get("error", {}).get("code") == "BUSY",
              (status_busy, body_busy))
        check("health_while_busy", client.get("/api/health").status_code == 200)
    finally:
        slot.release()

    result = {
        "repo": str(repo),
        "checks_total": len(checks),
        "checks_passed": sum(1 for item in checks if item["passed"]),
        "checks": checks,
        "findings": findings,
    }
    text = json.dumps(result, ensure_ascii=False, indent=2)
    if args.out:
        Path(args.out).write_text(text + "\n", encoding="utf-8")
    print(text)
    return 0 if result["checks_total"] == result["checks_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
