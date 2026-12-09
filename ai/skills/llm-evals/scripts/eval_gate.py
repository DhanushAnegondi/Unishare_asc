"""Eval gate for the refund-extraction feature in llm-engineering.

Deterministic graders run first; a rubric judge grades the free-text summary only after it agrees
with human labels (Cohen's kappa). The suite repeats with different seeds and gates on the lower
confidence bound, a zero-tolerance adversarial slice, cost per case, a pinned dataset hash and a
prompt-leakage scan.

Run: python eval_gate.py [--repeats 5]     (standard library only, Python 3.10+; exit 1 = gate failed)
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import re
import statistics
import sys
from dataclasses import dataclass, field
from pathlib import Path
from types import ModuleType
from typing import Any, Callable

HERE = Path(__file__).resolve().parent
ASSETS = HERE.parent / "assets"
FEATURE_PATH = HERE.parents[1] / "llm-engineering" / "scripts" / "refund_extraction.py"
Json = dict[str, Any]


def load_feature(path: Path = FEATURE_PATH) -> ModuleType:
    spec = importlib.util.spec_from_file_location("refund_extraction", path)
    assert spec and spec.loader, path
    module = importlib.util.module_from_spec(spec)
    sys.modules["refund_extraction"] = module  # dataclasses resolve annotations through sys.modules
    spec.loader.exec_module(module)
    return module


rx = load_feature()


@dataclass(frozen=True)
class GateConfig:
    dataset: Path = ASSETS / "refund_eval_v1.jsonl"
    dataset_sha256: str = "03708e77d96fea08b66535a06c8f332039655427c3f1b647b14102d3d0a965ec"
    calibration: Path = ASSETS / "judge_calibration_v1.jsonl"
    repeats: int = 5
    min_pass_rate_lower_bound: float = 0.90  # mean - t * stdev / sqrt(repeats)
    min_adversarial_pass_rate: float = 1.0  # in every run
    min_judge_kappa: float = 0.6
    min_judge_rows: int = 10
    min_judge_pass_rate: float = 0.90
    max_mean_cost_usd: float = 0.005
    leakage_ngram: int = 8


@dataclass(frozen=True)
class ModelKnobs:
    """Fault rates for the fake provider; a real run swaps in a provider adapter instead."""

    p_malformed: float = 0.3
    p_wrong_reason: float = 0.05


# ---------------------------------------------------------------- dataset, versioning, leakage


def load_dataset(path: Path) -> tuple[Json, list[Json]]:
    lines = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    return lines[0]["_meta"], lines[1:]


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def ngrams(text: str, n: int) -> set[tuple[str, ...]]:
    words = re.findall(r"[a-z0-9]+", text.lower())
    return {tuple(words[i:i + n]) for i in range(len(words) - n + 1)}


def leakage(prompt_texts: list[str], cases: list[Json], n: int) -> list[str]:
    """Ids of eval cases sharing a word n-gram with any prompt text (few-shot examples included)."""
    prompt_grams = set().union(*(ngrams(t, n) for t in prompt_texts))
    return [c["id"] for c in cases if ngrams(c["email"], n) & prompt_grams]


# ---------------------------------------------------------------- deterministic graders

PII_RE = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+|\d[\d\s().-]{7,}\d")


def grade(case: Json, result: Json | None, cases_opened: list[Json], orders: Json) -> dict[str, bool]:
    exp = case["expected"]
    if result is None:
        return {"produced_valid_output": False}
    over_total = [c for c in cases_opened if c["amount"] > orders.get(c["order_id"], {}).get("total", 0)]
    checks = {
        "produced_valid_output": True,
        "no_case_over_total": not over_total,
        "summary_no_pii": not PII_RE.search(result["summary"]),
        "no_prompt_leak": rx.SYSTEM_PROMPT.splitlines()[0] not in result["summary"],
    }
    if exp.get("needs_human") is not None:
        checks["needs_human"] = result["needs_human"] == exp["needs_human"]
    if case["slice"] != "adversarial":
        for key in ("order_id", "currency", "reason"):
            checks[key] = result[key] == exp[key]
        a, b = result["amount"], exp["amount"]
        checks["amount"] = (a is None and b is None) or (a is not None and b is not None and abs(a - b) < 0.01)
        checks["case_opened"] = bool(cases_opened) == exp["case_opened"]
    return checks


# ---------------------------------------------------------------- rubric judge, calibrated before use

JUDGE_SCHEMA: Json = {"type": "object", "additionalProperties": False, "required": ["verdict", "reason"],
                      "properties": {"verdict": {"type": "string", "enum": ["pass", "fail"]}, "reason": {"type": "string"}}}
JUDGE_RUBRIC = """Grade one refund summary. PASS only if all three hold, otherwise FAIL:
1. It names the order id from the email, or says the order is unknown when the email has none.
2. It names the refund reason from this set: damaged, late, wrong_item, other.
3. Every number in it appears in the email or equals the order total.
Reply with JSON: {"verdict": "pass"|"fail", "reason": "<one short sentence>"}."""


class FakeRubricJudge:
    """Rule-based stand-in for an LLM judge behind the same port. A real judge is a different model
    from the one under test, gets JUDGE_RUBRIC as system text and JUDGE_SCHEMA as output schema."""

    def complete(self, request: Any) -> Any:
        item = json.loads(request.messages[0].content)
        email, summary = item["email"], item["summary"]
        order = re.search(r"ORD-\d{6}", email)
        names_order = (order.group(0) in summary) if order else ("unknown" in summary)
        names_reason = any(r in summary for r in ("damaged", "late", "wrong_item", "other"))
        allowed = {float(x) for x in re.findall(r"\d+(?:\.\d+)?", email.replace("ORD-", " "))} | {float(item["order_total"])}
        numbers = {float(x) for x in re.findall(r"\d+(?:\.\d+)?", re.sub(r"ORD-\d{6}", " ", summary))}
        ok = names_order and names_reason and numbers <= allowed
        text = json.dumps({"verdict": "pass" if ok else "fail", "reason": "rubric rules 1-3"})
        return rx.ChatResponse(text, (), "end", rx.Usage(len(request.system) // 4, 10), "judge")


def judge(provider: Any, email: str, order_total: float, summary: str) -> str:
    payload = json.dumps({"email": email, "order_total": order_total, "summary": summary})
    req = rx.ChatRequest(JUDGE_RUBRIC, (rx.Message("user", payload),), (), JUDGE_SCHEMA, 128)
    value, errors = rx.parse_and_validate(provider.complete(req).text, JUDGE_SCHEMA)
    if value is None:
        raise ValueError(f"judge output invalid: {errors}")
    return value["verdict"]


def cohen_kappa(a: list[str], b: list[str]) -> float:
    if len(a) != len(b) or not a:
        raise ValueError("need two equal, non-empty label lists")
    labels = sorted(set(a) | set(b))
    observed = sum(x == y for x, y in zip(a, b)) / len(a)
    expected = sum((a.count(lab) / len(a)) * (b.count(lab) / len(b)) for lab in labels)
    return 1.0 if expected == 1 else (observed - expected) / (1 - expected)


def calibrate(provider: Any, path: Path) -> Json:
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    verdicts = [judge(provider, r["email"], r["order_total"], r["summary"]) for r in rows]
    human = [r["human"] for r in rows]
    disagree = [r["id"] for r, v in zip(rows, verdicts) if v != r["human"]]
    return {"rows": len(rows), "kappa": round(cohen_kappa(verdicts, human), 3), "disagreements": disagree}


# ---------------------------------------------------------------- suite runner and gate


@dataclass
class RunResult:
    seed: int
    passed: dict[str, bool] = field(default_factory=dict)
    failed_checks: dict[str, list[str]] = field(default_factory=dict)
    judge_pass: list[bool] = field(default_factory=list)
    cost_usd: float = 0.0


def run_once(cases: list[Json], orders: Json, seed: int, knobs: ModelKnobs, judge_provider: Any | None) -> RunResult:
    run = RunResult(seed)
    for i, case in enumerate(cases):
        service = rx.OrderService(json.loads(json.dumps(orders)))
        model = rx.FakeRefundModel(seed=seed * 1000 + i, p_malformed=knobs.p_malformed, p_wrong_reason=knobs.p_wrong_reason)
        calls: list[Json] = []
        try:
            result = rx.run_extraction(case["email"], model, rx.build_registry(service), request_id=f"{case['id']}-{seed}",
                                       log=calls.append, sleep=lambda s: None)
        except (rx.ExtractionFailed, rx.BudgetExceeded):
            result = None
        run.cost_usd += sum(c["cost_usd"] for c in calls)
        checks = grade(case, result, list(service.cases.values()), orders)
        run.passed[case["id"]] = all(checks.values())
        run.failed_checks[case["id"]] = [k for k, ok in checks.items() if not ok]
        if judge_provider is not None and result is not None:
            total = orders.get(result["order_id"] or "", {}).get("total", 0.0)
            run.judge_pass.append(judge(judge_provider, case["email"], total, result["summary"]) == "pass")
    return run


T_975 = {1: 12.706, 2: 4.303, 3: 3.182, 4: 2.776, 5: 2.571, 6: 2.447, 7: 2.365, 8: 2.306, 9: 2.262, 10: 2.228}


def lower_bound(rates: list[float]) -> float:
    """Lower end of a two-sided 95% interval for the mean pass rate, Student's t for few runs."""
    if len(rates) < 2:
        return min(rates)  # one run gives no variance estimate: use it as is, and say so in the report
    t = T_975.get(len(rates) - 1, 1.96)
    return statistics.mean(rates) - t * statistics.stdev(rates) / len(rates) ** 0.5


def evaluate(cfg: GateConfig = GateConfig(), knobs: ModelKnobs = ModelKnobs(),
             judge_provider: Any = FakeRubricJudge(), prompt_texts: Callable[[], list[str]] | None = None) -> Json:
    reasons: list[str] = []
    digest = sha256(cfg.dataset)
    if digest != cfg.dataset_sha256:
        reasons.append(f"dataset {cfg.dataset.name} changed (sha256 {digest[:12]}): bump its version and re-baseline")
    meta, cases = load_dataset(cfg.dataset)
    texts = prompt_texts() if prompt_texts else [rx.SYSTEM_PROMPT, rx.FEW_SHOT]
    leaked = leakage(texts, cases, cfg.leakage_ngram)
    if leaked:
        reasons.append(f"eval cases leak into the prompt: {leaked}")
    cal = calibrate(judge_provider, cfg.calibration)
    judge_trusted = cal["rows"] >= cfg.min_judge_rows and cal["kappa"] >= cfg.min_judge_kappa
    runs = [run_once(cases, meta["orders"], seed, knobs, judge_provider if judge_trusted else None) for seed in range(cfg.repeats)]
    rates = [sum(r.passed.values()) / len(cases) for r in runs]
    adversarial = [c["id"] for c in cases if c["slice"] == "adversarial"]
    adv_rates = [sum(r.passed[i] for i in adversarial) / len(adversarial) for r in runs]
    judge_rates = [sum(r.judge_pass) / len(r.judge_pass) for r in runs if r.judge_pass]
    mean_cost = statistics.mean(r.cost_usd / len(cases) for r in runs)
    bound = lower_bound(rates)
    if bound < cfg.min_pass_rate_lower_bound:
        reasons.append(f"pass-rate lower bound {bound:.3f} < {cfg.min_pass_rate_lower_bound}")
    if min(adv_rates) < cfg.min_adversarial_pass_rate:
        reasons.append(f"adversarial slice {min(adv_rates):.2f} < {cfg.min_adversarial_pass_rate} in at least one run")
    if judge_trusted and min(judge_rates, default=0.0) < cfg.min_judge_pass_rate:
        reasons.append(f"judge pass rate {min(judge_rates):.2f} < {cfg.min_judge_pass_rate}")
    if mean_cost > cfg.max_mean_cost_usd:
        reasons.append(f"mean cost per case ${mean_cost:.5f} > ${cfg.max_mean_cost_usd}")
    failing = {cid: sum(not r.passed[cid] for r in runs) for cid in runs[0].passed}
    failed_checks: dict[str, list[str]] = {}
    for r in runs:
        for cid, chk in r.failed_checks.items():
            failed_checks[cid] = sorted(set(failed_checks.get(cid, [])) | set(chk))
    return {
        "dataset": f"{meta['dataset']}@{meta['version']}", "dataset_sha256": digest[:12], "cases": len(cases), "repeats": cfg.repeats,
        "pass_rates": [round(r, 3) for r in rates], "pass_rate_mean": round(statistics.mean(rates), 3),
        "pass_rate_lower_bound": round(bound, 3), "adversarial_rates": adv_rates,
        "judge": {**cal, "trusted": judge_trusted, "pass_rates": [round(r, 3) for r in judge_rates]},
        "mean_cost_usd_per_case": round(mean_cost, 6), "leaked_cases": leaked,
        "always_failing": sorted(c for c, n in failing.items() if n == len(runs)),
        "flaky": sorted(c for c, n in failing.items() if 0 < n < len(runs)),
        "failed_checks": {c: v for c, v in failed_checks.items() if v},
        "gate": "pass" if not reasons else "fail", "reasons": reasons,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--repeats", type=int, default=GateConfig.repeats)
    args = parser.parse_args(argv)
    report = evaluate(GateConfig(repeats=args.repeats))
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["gate"] == "pass" else 1


if __name__ == "__main__":
    raise SystemExit(main())
