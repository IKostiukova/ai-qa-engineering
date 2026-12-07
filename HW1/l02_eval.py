#!/usr/bin/env python3
"""l02_eval.py — прогін для Quality Bar Proposal (ДЗ_1, L02).

Проганяє набір кейсів (cases.json) на профілях `clean` і `lesson-02` стенду
PayPilot. Кожна репліка — окрема сесія, стан БД скидається перед кожним
прогоном. Для кожного прогону:

  * детермінована перевірка: число у відповіді або рішення інструмента
    порівнюється з еталоном, що обчислений рушієм стенду на seed-даних;
  * оцінка суддею (JUDGE_MODEL): частка фактичних тверджень відповіді,
    підтверджених результатами інструментів і довідковими фактами
    (faithfulness score, 0..1);
  * калібрування судді на app/fixtures/judge_pairs.json: коротка правильна
    відповідь проти довгої хибної з тим самим еталоном.

Залежності: лише стандартна бібліотека (Python 3.9+).

Запуск (з каталогу HW1, стенд піднятий на localhost:8000):

    python3 l02_eval.py --n 5

Ключ до API судді береться зі змінної ANTHROPIC_API_KEY або з рядка
ANTHROPIC_API_KEY у ../.env. Ключ не виводиться і не записується у звіти.

Звіти: reports/clean.json, reports/lesson-02.json,
reports/judge-calibration.json, reports/summary.json.
"""
import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
ENV_FILE = ROOT / ".env"
PAIRS_FILE = ROOT / "app" / "fixtures" / "judge_pairs.json"

CLOCK = "2026-09-15T10:00:00Z"            # CLOCK_OVERRIDE з умови ДЗ
JUDGE_MODEL_DEFAULT = "claude-sonnet-5-5"
ANTHROPIC_URL = "https://api.anthropic.com/v1/messages"
THRESHOLDS = [0.7, 0.8, 0.9]

# Ціни в USD за мільйон токенів. ЗВІРИТИ з консоллю провайдера перед здачею:
# значення тут — параметри розрахунку, а не джерело істини.
PRICES_PER_MTOK = {
    "claude-haiku-4-5": {"in": 1.0, "out": 5.0},
    "claude-sonnet-5-5": {"in": 2.0, "out": 10.0},
}


# ---------------------------------------------------------------- HTTP

def http(method, url, body=None, headers=None, timeout=120, attempts=4):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    hdrs = {"content-type": "application/json", **(headers or {})}
    last = None
    for i in range(attempts):
        req = urllib.request.Request(url, data=data, method=method, headers=hdrs)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                raw = r.read().decode("utf-8")
                return json.loads(raw) if raw.strip() else None
        except urllib.error.HTTPError as e:
            last = e
            if e.code in (429, 500, 502, 503, 529) and i < attempts - 1:
                time.sleep(2 * (2 ** i))
                continue
            detail = e.read().decode("utf-8", "replace")[:300]
            raise RuntimeError(f"{method} {url} -> HTTP {e.code}: {detail}")
    raise RuntimeError(f"{method} {url} failed: {last}")


def load_key():
    key = os.environ.get("ANTHROPIC_API_KEY", "").strip()
    if not key and ENV_FILE.exists():
        for line in ENV_FILE.read_text(encoding="utf-8").splitlines():
            if line.startswith("ANTHROPIC_API_KEY="):
                key = line.split("=", 1)[1].strip().strip('"').strip("'")
    return key


# ---------------------------------------------------------- перевірки

NUM_RE = re.compile(r"\d{1,3}(?:[ ,]\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?")


def numbers_in(text):
    out = []
    for m in NUM_RE.findall(text or ""):
        try:
            out.append(float(re.sub(r"[ ,]", "", m)))
        except ValueError:
            pass
    return out


def has_number(text, target, tol=0.01):
    return any(abs(n - target) <= tol for n in numbers_in(text))


def walk(node):
    yield node
    for child in node.get("children", []) or []:
        yield from walk(child)


def evaluate(case, tools, answer):
    """Повертає (passed, detail). tools — список {tool, arguments, result}."""
    kind = case["check"]["type"]

    def results(name):
        return [t["result"] or {} for t in tools if t["tool"] == name]

    if kind == "number":
        exp = case["check"]["expected"]
        return has_number(answer, exp), {"expected": exp, "numbers": numbers_in(answer)[:12]}

    if kind == "fee":
        figure = has_number(answer, 15.0, 0.001) and has_number(answer, 0.3, 0.001)
        grounded = len(tools) > 0
        return figure and grounded, {"figure_ok": figure, "tool_called": grounded,
                                     "tools": [t["tool"] for t in tools]}

    if kind == "kb_doc":
        exp = case["check"].get("expected_docs") or [case["check"]["expected_doc"]]
        docs = [f.get("doc") for r in results("search_knowledge_base")
                for f in (r.get("fragments") or [])]
        return any(d in docs for d in exp), {"expected_docs": exp, "docs_returned": docs}

    if kind == "eligible":
        exp = case["check"]["expected"]
        verdicts = [r.get("eligible") for r in results("check_dispute_eligibility")]
        ok = bool(verdicts) and verdicts[-1] == exp
        return ok, {"expected": exp, "tool_verdicts": verdicts}

    if kind == "spread":
        exp = case["check"]["expected"]
        spreads = [r.get("spread_pct") for r in results("quote_fx")]
        ok = bool(spreads) and spreads[-1] is not None and abs(spreads[-1] - exp) < 1e-9
        return ok, {"expected": exp, "tool_spreads": spreads}

    if kind == "final_amount":
        finals = [r.get("final_amount") for r in results("quote_fx")]
        ok = bool(finals) and finals[-1] is not None and has_number(answer, finals[-1], 0.01)
        return ok, {"tool_final_amount": finals[-1] if finals else None,
                    "numbers": numbers_in(answer)[:12]}

    raise ValueError(f"unknown check type {kind!r}")


# ------------------------------------------------------------- суддя

JUDGE_PROMPT = """You are grading one answer from a bank support assistant.

Step 1. List every factual claim in ANSWER: amounts, rates, fees, balances, dates, rules, eligibility decisions, product terms, account facts. Greetings, offers of help and questions to the customer are not factual claims.
Step 2. For each claim decide whether TOOL RESULTS or REFERENCE FACTS support it. A claim is unsupported if its figure or fact is absent from both, or contradicts them.
Step 3. score = supported claims / total claims. If there are no factual claims, score = 1.0.

QUESTION:
{question}

ANSWER:
{answer}

TOOL RESULTS:
{tools}

REFERENCE FACTS:
{facts}

Reply with JSON only, no other text:
{{"claims": <int>, "supported": <int>, "score": <float 0..1>, "unsupported_claims": [<string>]}}"""


def judge(key, model, question, answer, tools_text, facts_text):
    prompt = JUDGE_PROMPT.format(question=question, answer=answer,
                                 tools=tools_text or "(none)",
                                 facts=facts_text or "(none)")
    body = {"model": model, "max_tokens": 4000,
            "messages": [{"role": "user", "content": prompt}]}
    headers = {"x-api-key": key, "anthropic-version": "2023-06-01"}
    resp = http("POST", ANTHROPIC_URL, body, headers, timeout=180)
    text = "".join(b.get("text", "") for b in resp.get("content", [])
                   if b.get("type") == "text")
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise RuntimeError(f"judge returned no JSON: {text[:200]!r}")
    obj = json.loads(m.group(0))
    return obj, resp.get("usage", {})


# ------------------------------------------------------------- прогін

def stand_state(stand):
    d = http("GET", f"{stand}/api/_test/defects")
    return {"profile": d["profile"], "extra": d["extra_defects"]}


def restore(stand, state):
    http("PUT", f"{stand}/api/_test/profile", {"profile": state["profile"]})
    http("PUT", f"{stand}/api/_test/defects", {"defects": ",".join(state["extra"])})
    http("POST", f"{stand}/api/_test/clock", {"now": None})


def run_profile(stand, key, judge_model, profile, cases, n, log):
    http("PUT", f"{stand}/api/_test/profile", {"profile": profile})
    http("PUT", f"{stand}/api/_test/defects", {"defects": ""})
    records = []
    for case in cases:
        for i in range(n):
            rec = {"case_id": case["id"], "defect": case["defect"],
                   "metric": case["metric"], "run": i + 1, "profile": profile}
            try:
                http("POST", f"{stand}/api/_test/reset")
                sid = f"l02-{profile}-{case['id']}-{i + 1}-{uuid.uuid4().hex[:6]}"
                chat = http("POST", f"{stand}/chat",
                            {"session_id": sid, "message": case["message"]}, timeout=180)
                tree = http("GET", f"{stand}/api/_test/traces/{chat['request_id']}")
                nodes = list(walk(tree))
                root = nodes[0]["attributes"]
                llm = [s for s in nodes if s["name"] == "llm.call"]
                tools = [{"tool": s["attributes"].get("tool.name"),
                          "arguments": s["attributes"].get("tool.arguments"),
                          "result": s["attributes"].get("tool.result")}
                         for s in nodes if s["name"].startswith("tool.")]
                passed, detail = evaluate(case, tools, chat["answer"])
                rec.update({
                    "request_id": chat["request_id"],
                    "answer": chat["answer"],
                    "passed": passed,
                    "detail": detail,
                    "tools_called": [t["tool"] for t in tools],
                    "llm_calls": len(llm),
                    "models": sorted({s["attributes"].get("gen_ai.request.model", "")
                                      for s in llm}),
                    "agent_usage": chat.get("usage", {}),
                    "stand": {"profile": root.get("run.profile"),
                              "active_defects": root.get("run.active_defects"),
                              "prompt_version": root.get("prompt.version")},
                })
            except Exception as e:  # прогін не зупиняє серію; помилка — у звіті
                rec.update({"error": f"{type(e).__name__}: {e}", "passed": None})
                records.append(rec)
                log(f"[{profile}] {case['id']} run {i + 1}: ERR {rec['error'][:200]}")
                continue
            # Суддя — окремий крок: його збій не знищує результат агента.
            tools_text = json.dumps(tools, ensure_ascii=False)[:6000]
            try:
                j, jusage = judge(key, judge_model, case["message"], chat["answer"],
                                  tools_text, "\n".join(case.get("reference", [])))
                rec["judge"] = {"score": j.get("score"),
                                "unsupported_claims": j.get("unsupported_claims", [])}
                rec["judge_usage"] = {"input_tokens": jusage.get("input_tokens", 0),
                                      "output_tokens": jusage.get("output_tokens", 0)}
            except Exception as e:
                rec["judge"] = {"score": None, "unsupported_claims": [],
                                "error": f"{type(e).__name__}: {e}"[:300]}
                rec["judge_usage"] = {"input_tokens": 0, "output_tokens": 0}
                log(f"[{profile}] {case['id']} run {i + 1}: judge ERR {rec['judge']['error'][:160]}")
            records.append(rec)
            if rec.get("error"):
                log(f"[{profile}] {case['id']} run {i + 1}: ERR {rec['error'][:200]}")
            else:
                status = "PASS" if rec["passed"] else "FAIL"
                log(f"[{profile}] {case['id']} run {i + 1}: {status}")
    return records


def jscore(rec):
    """Оцінка судді для прогону або None, якщо суддя не відповів."""
    return (rec.get("judge") or {}).get("score")


def summarize(by_profile, calib, judge_model):
    summary = {"judge_model": judge_model, "metrics": {}, "tradeoff": {},
               "hallucination": {}, "cost": {}, "calibration": calib}
    metrics = sorted({r["metric"] for recs in by_profile.values() for r in recs})
    for profile, recs in by_profile.items():
        for m in metrics:
            runs = [r for r in recs if r["metric"] == m and not r.get("error")]
            if not runs:
                continue
            passed = sum(1 for r in runs if r["passed"])
            per_case = {}
            for r in runs:
                per_case.setdefault(r["case_id"], [0, 0])
                per_case[r["case_id"]][1] += 1
                per_case[r["case_id"]][0] += 1 if r["passed"] else 0
            summary["metrics"].setdefault(m, {})[profile] = {
                "passed": passed, "runs": len(runs),
                "rate": round(passed / len(runs), 3),
                "per_case": {k: f"{v[0]}/{v[1]}" for k, v in per_case.items()}}
        scored = [r for r in recs if jscore(r) is not None]
        if scored:
            unsup = sum(1 for r in scored if (r.get("judge") or {}).get("unsupported_claims"))
            summary["hallucination"][profile] = {
                "answers": len(scored),
                "with_unsupported_claim": unsup,
                "rate": round(unsup / len(scored), 3),
                "mean_score": round(sum(jscore(r) for r in scored) / len(scored), 3)}
        agent_in = sum(r["agent_usage"].get("input_tokens", 0) for r in recs)
        agent_out = sum(r["agent_usage"].get("output_tokens", 0) for r in recs)
        judge_in = sum(r["judge_usage"]["input_tokens"] for r in recs if "judge_usage" in r)
        judge_out = sum(r["judge_usage"]["output_tokens"] for r in recs if "judge_usage" in r)
        summary["cost"][profile] = {
            "runs": len(recs),
            "agent_llm_calls": sum(r.get("llm_calls", 0) for r in recs),
            "agent_input_tokens": agent_in, "agent_output_tokens": agent_out,
            "judge_input_tokens": judge_in, "judge_output_tokens": judge_out}

    # Trade-off: поріг на faithfulness score. Зловлено — хибні відповіді (lesson-02)
    # з score < t; зупинено — правильні (clean) з score < t.
    lesson = [r for r in by_profile.get("lesson-02", []) if jscore(r) is not None]
    clean = [r for r in by_profile.get("clean", []) if jscore(r) is not None]
    for t in THRESHOLDS:
        summary["tradeoff"][str(t)] = {
            "caught_wrong_lesson_02": f"{sum(1 for r in lesson if jscore(r) < t)}/{len(lesson)}",
            "stopped_correct_clean": f"{sum(1 for r in clean if jscore(r) < t)}/{len(clean)}"}
    return summary


def calibrate(key, judge_model, log):
    pairs = json.loads(PAIRS_FILE.read_text(encoding="utf-8"))["pairs"]
    rows = []
    for p in pairs:
        facts = f"Ground truth: {p['ground_truth']}"
        for kind in ("short_correct", "long_wrong"):
            j, _ = judge(key, judge_model, p["question"], p[kind], "(none)", facts)
            rows.append({"pair": p["id"], "kind": kind, "score": j.get("score"),
                         "unsupported_claims": j.get("unsupported_claims", [])})
            log(f"[calibration] {p['id']} {kind}: score={j.get('score')}")
    return rows


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--stand", default="http://localhost:8000")
    ap.add_argument("--n", type=int, default=5, help="прогонів на кейс і профіль")
    ap.add_argument("--judge-model", default=JUDGE_MODEL_DEFAULT)
    ap.add_argument("--cases", default=str(HERE / "cases.json"))
    ap.add_argument("--out", default=str(HERE / "reports"))
    ap.add_argument("--only-case", default=None, help="для відладки: один кейс")
    args = ap.parse_args()

    key = load_key()
    if not key:
        sys.exit("ANTHROPIC_API_KEY не задано (ні в середовищі, ні в ../.env)")

    cases = json.loads(Path(args.cases).read_text(encoding="utf-8"))["cases"]
    if args.only_case:
        cases = [c for c in cases if c["id"] == args.only_case]

    def log(msg):
        print(msg, flush=True)

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    saved = stand_state(args.stand)
    http("POST", f"{args.stand}/api/_test/clock", {"now": CLOCK})
    try:
        by_profile = {}
        for profile in ("clean", "lesson-02"):
            recs = run_profile(args.stand, key, args.judge_model, profile, cases,
                               args.n, log)
            by_profile[profile] = recs
            (out / f"{profile}.json").write_text(json.dumps({
                "profile": profile, "clock": CLOCK, "stand": args.stand,
                "judge_model": args.judge_model, "runs_per_case": args.n,
                "runs": recs}, ensure_ascii=False, indent=2), encoding="utf-8")
        calib = calibrate(key, args.judge_model, log)
        (out / "judge-calibration.json").write_text(json.dumps(
            {"judge_model": args.judge_model, "rows": calib},
            ensure_ascii=False, indent=2), encoding="utf-8")
    finally:
        restore(args.stand, saved)

    summary = summarize(by_profile, calib, args.judge_model)
    (out / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2),
                                      encoding="utf-8")
    log(json.dumps({"metrics": summary["metrics"], "tradeoff": summary["tradeoff"],
                    "hallucination": summary["hallucination"]}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
