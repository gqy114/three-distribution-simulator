"""实验配置的保存、加载与复现（第三阶段任务 12）。

约定：

- 标准 JSON 文本（UTF-8），``schemaVersion = "1.0"``；只保存样本标识与校验摘要，
  **不保存、不上传逐户明细**。
- ``Scenario.donation_amount`` 是可调用对象，无法直接 JSON 序列化：保存时仅接受
  内置的 ``DonationPolicy``（按策略 ID + 可序列化参数重建纯函数）；任意 Python 回调
  抛出 ``UnreproducibleExperimentError``，明确标记为不可复现，不伪造可复现状态。
- 加载时不使用 ``eval``/``exec`` 或任意反序列化，只接受白名单策略 ID 与显式字段；
  未知字段、缺失字段、错误类型、摘要不符一律拒绝。
"""

import hashlib
import json
from collections.abc import Mapping
from dataclasses import asdict, dataclass
from math import fsum, isfinite
from pathlib import Path

from reference.model import GROUPS

from .candidate import Candidate
from .consumption import ConsumptionPolicy
from .grouping import GroupingConfig
from .simulation import (
    Accounts,
    CandidateRules,
    HouseholdAgent,
    Rules,
    Scenario,
    validate_scenario,
)

SCHEMA_VERSION = "1.0"
DEFAULT_STATISTICS_DEFINITION = "phase3-v1"


class UnreproducibleExperimentError(ValueError):
    """情景包含无法通过标准 JSON 复现的配置（如任意 Python 回调函数）。"""


def _validate_constant_amount(params: dict) -> dict:
    unknown = set(params) - {"amount"}
    if unknown:
        raise ValueError(
            "constant_amount policy does not accept parameter: " + ", ".join(sorted(unknown)))
    if "amount" not in params:
        raise ValueError("constant_amount policy requires 'amount'")
    amount = params["amount"]
    if isinstance(amount, bool) or not isinstance(amount, (int, float)):
        raise ValueError("constant_amount amount must be a finite non-negative number")
    if not isfinite(amount) or amount < 0:
        raise ValueError("constant_amount amount must be a finite non-negative number")
    return {"amount": float(amount)}


def _validate_dynamic(params):
    if params:
        raise ValueError("动态基准率只从候选规则读取")
    return {}


DONATION_POLICIES = {
    "taxable_base": _validate_dynamic,
    "constant_amount": _validate_constant_amount,
}


@dataclass(frozen=True)
class DonationPolicy:
    """可序列化的逐户捐赠基准金额策略（实现 ``donation_amount(h, t)`` 协议）。"""

    policy_id: str
    params: Mapping[str, object] | tuple

    def __post_init__(self):
        if not isinstance(self.policy_id, str) or not self.policy_id:
            raise ValueError("donation policy id must be a non-empty string")
        if self.policy_id not in DONATION_POLICIES:
            raise ValueError("unsupported donation policy: " + self.policy_id)
        if isinstance(self.params, Mapping):
            raw = dict(self.params)
        else:
            if isinstance(self.params, (str, bytes)):
                raise ValueError("donation policy params must be a mapping or (name, value) pairs")
            try:
                raw = dict(self.params)
            except (TypeError, ValueError):
                raise ValueError(
                    "donation policy params must be a mapping or (name, value) pairs") from None
        normalized = DONATION_POLICIES[self.policy_id](raw)
        object.__setattr__(self, "params", tuple(sorted(normalized.items())))

    def __call__(self, household, t) -> float:  # noqa: ARG002 - 纯函数协议
        params = dict(self.params)
        if self.policy_id == "constant_amount":
            return float(params["amount"])
        raise ValueError("unsupported donation policy: " + self.policy_id)

    def to_dict(self) -> dict:
        return {"policyId": self.policy_id, "params": dict(self.params)}

    @classmethod
    def from_dict(cls, data) -> "DonationPolicy":
        if not isinstance(data, Mapping):
            raise ValueError("donationPolicy must be an object")
        unknown = set(data) - {"policyId", "params"}
        if unknown:
            raise ValueError(
                "donationPolicy contains unknown field: " + ", ".join(sorted(unknown)))
        if "policyId" not in data:
            raise ValueError("donationPolicy requires policyId")
        params = data.get("params", {})
        if not isinstance(params, Mapping):
            raise ValueError("donationPolicy params must be an object")
        return cls(data["policyId"], params)


def _serialize_consumption(value) -> dict:
    if isinstance(value, ConsumptionPolicy):
        return value.as_dict()
    if isinstance(value, float) or (isinstance(value, int) and not isinstance(value, bool)):
        return {"mode": "uniform_fraction", "fraction": float(value)}
    raise UnreproducibleExperimentError(
        "spending_fraction must be a float or ConsumptionPolicy to be reproducible")


def _deserialize_consumption(data) -> float | ConsumptionPolicy:
    if not isinstance(data, Mapping):
        raise ValueError("rules.consumption must be an object")
    mode = data.get("mode")
    if mode == "uniform_fraction":
        if set(data) - {"mode", "fraction"}:
            raise ValueError("uniform_fraction consumption has unknown fields")
        if "fraction" not in data:
            raise ValueError("uniform_fraction consumption requires fraction")
        return float(data["fraction"])
    if mode == "group_fraction":
        if set(data) - {"mode", "fractions"}:
            raise ValueError("group_fraction consumption has unknown fields")
        return ConsumptionPolicy("group_fraction", fractions=data.get("fractions"))
    raise ValueError("unsupported consumption mode in saved experiment: " + str(mode))


def _serialize_grouping(config: GroupingConfig | None) -> dict | None:
    if config is None:
        return None
    config.check()
    schedule = None
    if config.threshold_schedule is not None:
        from .thresholds import normalise_income_schedule, validate_income_thresholds

        resolved = normalise_income_schedule(
            config.threshold_schedule, validate_income_thresholds)
        schedule = {str(year): list(resolved[year]) for year in sorted(resolved)}
    return {
        "mode": config.mode,
        "incomeMeasure": config.income_measure,
        "updateTiming": config.update_timing,
        "thresholds": list(config.thresholds) if config.thresholds is not None else None,
        "thresholdSchedule": schedule,
        "targetShares": (
            list(config.target_shares) if config.target_shares is not None else None),
        "quantileWeight": config.quantile_weight,
        "tieMethod": config.tie_method,
    }


def _deserialize_grouping(data, required: bool) -> GroupingConfig | None:
    if data is None:
        if required:
            raise ValueError("grouping is required")
        return None
    if not isinstance(data, Mapping):
        raise ValueError("grouping must be an object or null")
    expected = {
        "mode", "incomeMeasure", "updateTiming", "thresholds",
        "thresholdSchedule", "targetShares", "quantileWeight", "tieMethod",
    }
    if set(data) != expected:
        missing = sorted(expected - set(data))
        extra = sorted(set(data) - expected)
        raise ValueError(
            "grouping fields mismatch; missing=" + ",".join(missing)
            + " extra=" + ",".join(extra))
    schedule = data["thresholdSchedule"]
    if schedule is not None:
        if not isinstance(schedule, Mapping):
            raise ValueError("grouping.thresholdSchedule must be an object or null")
        schedule = {
            int(year): tuple(float(v) for v in thresholds)
            for year, thresholds in schedule.items()
        }
    thresholds = data["thresholds"]
    target_shares = data["targetShares"]
    if target_shares is not None:
        if not isinstance(target_shares, (list, tuple)) or len(target_shares) != 5:
            raise ValueError("grouping.targetShares must contain five numbers or null")
        target_shares = tuple(_require_number(v, "grouping.targetShares") for v in target_shares)
    config = GroupingConfig(
        mode=data["mode"],
        income_measure=data["incomeMeasure"],
        update_timing=data["updateTiming"],
        thresholds=tuple(float(v) for v in thresholds) if thresholds is not None else None,
        target_shares=target_shares,
        quantile_weight=data["quantileWeight"],
        tie_method=data["tieMethod"],
        threshold_schedule=schedule,
    )
    config.check()
    return config


def sample_checksum(households, accounts) -> str:
    """初始样本与账户的规范化 SHA-256 摘要（不包含可识别个人身份的信息）。"""
    payload = {
        "accounts": {
            "medical": float(accounts.medical),
            "government": float(accounts.government),
            "charity": float(accounts.charity),
        },
        "households": sorted(
            (
                {
                    "id": household.id,
                    "group": household.group,
                    "people": household.people,
                    "weight": float(household.weight),
                    "labor0": float(household.labor0),
                    "savings": float(household.savings),
                    "fixedAssets": float(household.fixed_assets),
                    "epsilon": float(household.epsilon),
                }
                for household in households
            ),
            key=lambda item: item["id"],
        ),
    }
    text = json.dumps(
        payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class ExperimentRecord:
    experiment_id: str
    name: str
    contract_version: str
    model_version: str
    statistics_definition: str
    schema_version: str
    years: int
    intervention_year: int
    rates: tuple[float, ...]
    rules: dict
    donation_policy: DonationPolicy
    tax_threshold_schedule: tuple[tuple[int, tuple[float, ...]], ...] | None
    grouping: dict | None
    initial_sample_id: str
    initial_sample_checksum: str
    household_count: int
    seed: int | None
    initial_accounts: dict
    output_summary: dict

    def to_dict(self) -> dict:
        return {
            "schemaVersion": self.schema_version,
            "experimentId": self.experiment_id,
            "name": self.name,
            "contractVersion": self.contract_version,
            "modelVersion": self.model_version,
            "statisticsDefinition": self.statistics_definition,
            "years": self.years,
            "interventionYear": self.intervention_year,
            "rates": list(self.rates),
            "rules": self.rules,
            "donationPolicy": self.donation_policy.to_dict(),
            "taxThresholdSchedule": (
                {str(year): list(thresholds)
                 for year, thresholds in self.tax_threshold_schedule}
                if self.tax_threshold_schedule is not None else None
            ),
            "grouping": self.grouping,
            "initialSample": {
                "id": self.initial_sample_id,
                "checksum": self.initial_sample_checksum,
                "householdCount": self.household_count,
            },
            "seed": self.seed,
            "initialAccounts": dict(self.initial_accounts),
            "outputSummary": self.output_summary,
        }

    def _rules_checksum(self):
        # 与样本摘要分离。旧 JSON 的整数金额在加载时可能规范化为浮点数。
        data = self.to_dict()
        data.pop("outputSummary")
        # 仅规范化可由加载器转换为浮点的金额；保留种子的整数精度。
        normalized = json.loads(json.dumps(data, allow_nan=False), parse_int=float)
        normalized["seed"] = self.seed
        return hashlib.sha256(
            json.dumps(normalized, sort_keys=True, allow_nan=False).encode()
        ).hexdigest()

    def build_scenario(self) -> Scenario:
        """按保存的配置重建基准 Scenario（捐赠金额为策略对象，不是任意回调）。"""
        checksum = self.output_summary.get("configurationChecksum")
        if (
            checksum is not None
            or self.output_summary.get("implementationVersion") == "phase4.2.1"
        ) and checksum != self._rules_checksum():
            raise ValueError("实验配置摘要不匹配，请重新保存修改后的实验")
        rules_data = self.rules
        options = rules_data.get("candidate")
        factory=CandidateRules if options is not None else Rules
        rules = factory(
            **({"candidate":Candidate(**options)} if options is not None else {}),
            thresholds=tuple(rules_data["thresholds"]) if rules_data["thresholds"] is not None
            else None,
            wealth_basis=rules_data["wealthBasis"],
            debt_half_width=rules_data["debtHalfWidth"],
            tax_base=rules_data["taxBase"],
            deduction=rules_data["deduction"],
            tax_schedule=rules_data["taxSchedule"],
            medical_standard=rules_data["medicalStandard"],
            medical_scope=rules_data["medicalScope"],
            medical_surplus=rules_data["medicalSurplus"],
            charity=rules_data["charity"],
            spending_fraction=_deserialize_consumption(rules_data["consumption"]),
            donation_funding=rules_data["donationFunding"],
        )
        schedule = (
            {year: thresholds for year, thresholds in self.tax_threshold_schedule}
            if self.tax_threshold_schedule is not None else None
        )
        scenario = Scenario(
            years=self.years,
            rules=rules,
            rates=tuple(self.rates),
            intensity=float(rules_data["intensity"]),
            donation_amount=self.donation_policy,
            tax_threshold_schedule=schedule,
        )
        validate_scenario(scenario)
        return scenario

    def build_grouping(self) -> GroupingConfig | None:
        return _deserialize_grouping(self.grouping, required=False)

    def verify_sample(self, households, accounts) -> None:
        """校验待复跑样本与保存时的样本摘要完全一致。"""
        households = tuple(households)
        if len(households) != self.household_count:
            raise ValueError("初始样本户数与保存记录不一致")
        actual = sample_checksum(households, accounts)
        if actual != self.initial_sample_checksum:
            raise ValueError("初始样本校验摘要与保存记录不一致")
        if tuple(sorted(self.initial_accounts)) != ("charity", "government", "medical"):
            raise ValueError("initialAccounts 字段不完整")
        for key in ("medical", "government", "charity"):
            if abs(float(self.initial_accounts[key]) - float(getattr(accounts, key))) > 1e-9:
                raise ValueError("期初账户余额与保存记录不一致")

    def rerun(self, households, accounts):
        """校验样本后按保存配置重跑基准路径（返回年度结果元组）。"""
        self.verify_sample(households, accounts)
        scenario = self.build_scenario()
        from .simulation import simulate

        return simulate(households, accounts, scenario)


def _serialize_rules(rules: Rules) -> dict:
    return {
        **({"candidate":asdict(rules.candidate)} if rules.candidate else {}),
        "thresholds": list(rules.thresholds) if rules.thresholds is not None else None,
        "wealthBasis": rules.wealth_basis,
        "debtHalfWidth": rules.debt_half_width,
        "taxBase": rules.tax_base,
        "deduction": rules.deduction,
        "taxSchedule": rules.tax_schedule,
        "medicalStandard": rules.medical_standard,
        "medicalScope": rules.medical_scope,
        "medicalSurplus": rules.medical_surplus,
        "charity": rules.charity,
        "consumption": _serialize_consumption(rules.spending_fraction),
        "donationFunding": rules.donation_funding,
    }


def capture_experiment(
    *,
    experiment_id: str,
    name: str,
    baseline: Scenario,
    households,
    accounts,
    intervention_year: int,
    grouping: GroupingConfig | None = None,
    model_version: str = "unknown",
    seed: int | None = None,
    initial_sample_id: str = "unspecified",
    output_summary: Mapping | None = None,
    contract_version: str = "1.0",
    statistics_definition: str = DEFAULT_STATISTICS_DEFINITION,
) -> ExperimentRecord:
    """把基准情景、初始样本摘要与元数据固化为可保存的 ``ExperimentRecord``。"""
    if not isinstance(experiment_id, str) or not experiment_id.strip():
        raise ValueError("experiment_id must be a non-empty string")
    if not isinstance(name, str):
        raise ValueError("name must be a string")
    if not isinstance(baseline, Scenario):
        raise ValueError("baseline must be a Scenario")
    households = tuple(households)
    if not households:
        raise ValueError("provide a nonempty household sample")
    if len({household.id for household in households}) != len(households):
        raise ValueError("household ids must be unique")
    if not isinstance(accounts, Accounts):
        raise ValueError("accounts must be an Accounts instance")
    if type(intervention_year) is not int or not 0 <= intervention_year <= baseline.years:
        raise ValueError("intervention_year must be an integer within 0..years")
    if type(seed) is not int or isinstance(seed, bool):
        if seed is not None:
            raise ValueError("seed must be an integer or null")
    if not callable(baseline.donation_amount):
        raise ValueError("baseline donation_amount must be callable")
    if not isinstance(baseline.donation_amount, DonationPolicy):
        raise UnreproducibleExperimentError(
            "donation_amount 是任意 Python 回调函数，无法通过标准 JSON 复现；"
            "请改用内置 DonationPolicy（如 constant_amount）")
    try:
        summary = json.loads(json.dumps(
            dict(output_summary or {}), ensure_ascii=False, allow_nan=False))
    except (TypeError, ValueError) as error:
        raise ValueError("output_summary must be JSON-serializable without NaN/Infinity") from error
    summary["sampleMetadata"] = sample_metadata(households)
    rules_payload = _serialize_rules(baseline.rules)
    rules_payload["intensity"] = float(baseline.intensity)
    schedule = baseline.tax_threshold_schedule
    normalized_schedule = None
    if schedule is not None:
        from .thresholds import normalise_tax_schedule, validate_tax_thresholds

        resolved = normalise_tax_schedule(schedule, baseline.years, validate_tax_thresholds)
        normalized_schedule = tuple(
            (year, tuple(resolved[year])) for year in sorted(resolved))
    record = ExperimentRecord(
        experiment_id=experiment_id,
        name=name,
        contract_version=contract_version,
        model_version='phase4.2' if baseline.rules.candidate and model_version=='unknown' else model_version,
        statistics_definition=statistics_definition,
        schema_version=SCHEMA_VERSION,
        years=baseline.years,
        intervention_year=intervention_year,
        rates=tuple(float(value) for value in baseline.rates),
        rules=rules_payload,
        donation_policy=baseline.donation_amount,
        tax_threshold_schedule=normalized_schedule,
        grouping=_serialize_grouping(grouping),
        initial_sample_id=initial_sample_id,
        initial_sample_checksum=sample_checksum(households, accounts),
        household_count=len(households),
        seed=seed,
        initial_accounts={
            "medical": float(accounts.medical),
            "government": float(accounts.government),
            "charity": float(accounts.charity),
        },
        output_summary=summary,
    )
    if baseline.rules.candidate:
        summary["implementationVersion"] = "phase4.2.1"
        summary["configurationChecksum"] = record._rules_checksum()
    record.build_scenario()
    return record


_TOP_LEVEL_FIELDS = {
    "schemaVersion", "experimentId", "name", "contractVersion", "modelVersion",
    "statisticsDefinition", "years", "interventionYear", "rates", "rules",
    "donationPolicy", "taxThresholdSchedule", "grouping", "initialSample",
    "seed", "initialAccounts", "outputSummary",
}
_RULES_KEYS = {
    "thresholds", "wealthBasis", "debtHalfWidth", "taxBase", "deduction",
    "taxSchedule", "medicalStandard", "medicalScope", "medicalSurplus",
    "charity", "consumption", "donationFunding", "intensity",
}


def _require_number(value, field: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not isfinite(value):
        raise ValueError(field + " must be a finite number")
    return float(value)


def experiment_record_from_dict(data) -> ExperimentRecord:
    """从 JSON 对象重建并校验 ``ExperimentRecord``；任何未知/缺失字段都拒绝。"""
    if not isinstance(data, Mapping):
        raise ValueError("experiment record must be a JSON object")
    unknown = sorted(set(data) - _TOP_LEVEL_FIELDS)
    missing = sorted(_TOP_LEVEL_FIELDS - set(data))
    if unknown or missing:
        raise ValueError(
            "experiment record fields mismatch; missing=" + ",".join(missing)
            + " unknown=" + ",".join(unknown))
    if data["schemaVersion"] != SCHEMA_VERSION:
        raise ValueError("unsupported schemaVersion: " + str(data["schemaVersion"]))
    experiment_id = data["experimentId"]
    if not isinstance(experiment_id, str) or not experiment_id.strip():
        raise ValueError("experimentId must be a non-empty string")
    if not isinstance(data["name"], str):
        raise ValueError("name must be a string")
    for field in ("contractVersion", "modelVersion", "statisticsDefinition"):
        if not isinstance(data[field], str):
            raise ValueError(field + " must be a string")
    years = data["years"]
    if type(years) is not int or not 0 <= years <= 50:
        raise ValueError("years must be an integer from 0 to 50")
    intervention_year = data["interventionYear"]
    if type(intervention_year) is not int or not 0 <= intervention_year <= years:
        raise ValueError("interventionYear must be an integer within 0..years")
    rates = data["rates"]
    if not isinstance(rates, (list, tuple)) or len(rates) != 5:
        raise ValueError("rates must contain five numbers")
    rates = tuple(_require_number(value, "rates") for value in rates)
    rules_data = data["rules"]
    if not isinstance(rules_data, Mapping):
        raise ValueError("rules must be an object")
    if set(rules_data) - {"candidate"} != _RULES_KEYS:
        raise ValueError(
            "rules fields mismatch; missing=" + ",".join(sorted(_RULES_KEYS - set(rules_data)))
            + " unknown=" + ",".join(sorted(set(rules_data) - _RULES_KEYS)))
    tax_schedule = rules_data["taxSchedule"]
    schedule_fields_required = ("thresholds", "taxBase", "deduction", "medicalStandard",
                                "medicalScope", "medicalSurplus", "charity", "donationFunding")
    if tax_schedule == "five_bracket":
        for field in schedule_fields_required:
            if rules_data[field] is None:
                raise ValueError("rules." + field + " is required for five_bracket")
    thresholds = rules_data["thresholds"]
    if thresholds is not None:
        if not isinstance(thresholds, (list, tuple)) or len(thresholds) != 4:
            raise ValueError("rules.thresholds must contain four numbers or null")
        thresholds = [_require_number(value, "rules.thresholds") for value in thresholds]
    debt = rules_data["debtHalfWidth"]
    if isinstance(debt, bool) or not isinstance(debt, (int, float)):
        raise ValueError("rules.debtHalfWidth must be a finite number")
    medical = rules_data["medicalStandard"]
    if medical is not None:
        medical = _require_number(medical, "rules.medicalStandard")
    intensity = _require_number(rules_data["intensity"], "rules.intensity")
    if "candidate" in rules_data:
        try:
            Candidate(**rules_data["candidate"])
        except TypeError as exc:
            raise ValueError("候选配置格式不符") from exc
    stored_rules = {
        **({"candidate":rules_data["candidate"]} if "candidate" in rules_data else {}),
        "thresholds": thresholds,
        "wealthBasis": rules_data["wealthBasis"],
        "debtHalfWidth": float(debt),
        "taxBase": rules_data["taxBase"],
        "deduction": rules_data["deduction"],
        "taxSchedule": tax_schedule,
        "medicalStandard": medical,
        "medicalScope": rules_data["medicalScope"],
        "medicalSurplus": rules_data["medicalSurplus"],
        "charity": rules_data["charity"],
        "consumption": rules_data["consumption"],
        "donationFunding": rules_data["donationFunding"],
        "intensity": intensity,
    }
    donation_policy = DonationPolicy.from_dict(data["donationPolicy"])
    schedule_data = data["taxThresholdSchedule"]
    normalized_schedule = None
    if schedule_data is not None:
        if not isinstance(schedule_data, Mapping):
            raise ValueError("taxThresholdSchedule must be an object or null")
        pairs = []
        for key, thresholds in schedule_data.items():
            try:
                year = int(key)
            except (TypeError, ValueError):
                raise ValueError("taxThresholdSchedule years must be integers") from None
            if str(year) != str(key):
                raise ValueError("taxThresholdSchedule years must be canonical integers")
            if not isinstance(thresholds, (list, tuple)) or len(thresholds) != 4:
                raise ValueError("taxThresholdSchedule thresholds must contain four numbers")
            pairs.append((year, tuple(_require_number(value, "taxThresholdSchedule") for value in thresholds)))
        normalized_schedule = tuple(sorted(pairs))
    grouping = data["grouping"]
    sample = data["initialSample"]
    if not isinstance(sample, Mapping):
        raise ValueError("initialSample must be an object")
    if set(sample) != {"id", "checksum", "householdCount"}:
        raise ValueError("initialSample must contain id, checksum and householdCount")
    if not isinstance(sample["id"], str) or not sample["id"]:
        raise ValueError("initialSample.id must be a non-empty string")
    if not isinstance(sample["checksum"], str) or len(sample["checksum"]) != 64:
        raise ValueError("initialSample.checksum must be a 64-character hex sha256")
    if type(sample["householdCount"]) is not int or sample["householdCount"] < 1:
        raise ValueError("initialSample.householdCount must be a positive integer")
    seed = data["seed"]
    if seed is not None and (type(seed) is not int or isinstance(seed, bool)):
        raise ValueError("seed must be an integer or null")
    accounts = data["initialAccounts"]
    if not isinstance(accounts, Mapping) or set(accounts) != {"medical", "government", "charity"}:
        raise ValueError("initialAccounts must contain medical, government and charity")
    accounts = {key: _require_number(value, "initialAccounts." + key) for key, value in accounts.items()}
    if any(value < 0 for value in accounts.values()):
        raise ValueError("initialAccounts balances must be non-negative")
    summary = data["outputSummary"]
    if not isinstance(summary, Mapping):
        raise ValueError("outputSummary must be an object")
    try:
        summary = json.loads(json.dumps(summary, ensure_ascii=False, allow_nan=False))
    except (TypeError, ValueError) as error:
        raise ValueError("outputSummary must be JSON-serializable without NaN/Infinity") from error
    record = ExperimentRecord(
        experiment_id=experiment_id,
        name=data["name"],
        contract_version=data["contractVersion"],
        model_version=data["modelVersion"],
        statistics_definition=data["statisticsDefinition"],
        schema_version=SCHEMA_VERSION,
        years=years,
        intervention_year=intervention_year,
        rates=rates,
        rules=stored_rules,
        donation_policy=donation_policy,
        tax_threshold_schedule=normalized_schedule,
        grouping=grouping,
        initial_sample_id=sample["id"],
        initial_sample_checksum=sample["checksum"],
        household_count=sample["householdCount"],
        seed=seed,
        initial_accounts=accounts,
        output_summary=summary,
    )
    # 校验规则、消费、分组与情景可构造（非法配置在加载时即拒绝）
    record.build_scenario()
    record.build_grouping()
    return record


def save_experiment(record: ExperimentRecord, path) -> Path:
    """把实验记录写成标准 JSON（UTF-8、不允许 NaN/Infinity）。"""
    if not isinstance(record, ExperimentRecord):
        raise ValueError("record must be an ExperimentRecord")
    text = json.dumps(
        record.to_dict(), ensure_ascii=False, allow_nan=False, indent=2, sort_keys=False)
    target = Path(path)
    target.write_text(text + "\n", encoding="utf-8")
    return target


def load_experiment(path) -> ExperimentRecord:
    """读取并校验实验记录 JSON；不使用 eval/exec 或任意反序列化。"""
    source = Path(path)
    try:
        data = json.loads(source.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise ValueError("invalid experiment JSON: " + str(error)) from error
    return experiment_record_from_dict(data)

def sample_metadata(households):
    return {"weightedHouseholds":fsum(h.weight for h in households),
            "weightedPopulation":fsum(h.weight*h.people for h in households),
            "weightRule":"户权重为代表户数，人口按户权重乘人数加总",
            "source":"调用方提供，复现需另提供摘要匹配的样本",
            "confirmationStatus":"实验输入，未作现实校准","currency":"CNY"}
