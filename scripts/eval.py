"""과제 평가 스크립트 (실제 API 호출 — Gemini 무료 등급, 호출 약 30회). 결과는 evaluation/에 실측값만 기록한다.

실행: .venv/bin/python scripts/eval.py
"""
import json
import os
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("DB_PATH", str(ROOT / "evaluation" / "eval.db"))
os.environ.setdefault("ARTIFACT_DIR", str(ROOT / "evaluation" / "artifacts"))

from bookclub import agents, config, db, llm, pdf, tools  # noqa: E402

OUT = ROOT / "evaluation"
results = []


def record(name, passed, detail, run_id=None):
    t = db.run_totals(run_id) if run_id else {"cost": 0, "dur": 0, "ti": 0, "tout": 0}
    calls = db.q("SELECT COUNT(*) n FROM steps WHERE run_id=? AND kind='llm' AND status!='error'", (run_id,))[0]["n"] if run_id else 0
    results.append({"scenario": name, "passed": bool(passed), "detail": detail, "run_id": run_id, "llm_calls": calls,
                    "tokens_in": t["ti"], "tokens_out": t["tout"], "cost_usd": round(t["cost"], 4),
                    "duration_s": round(t["dur"], 1)})
    print(("PASS " if passed else "FAIL ") + name, detail)


def draft_metrics(d: dict) -> dict:
    qs = [q["text"] for s in d["sections"] for q in s["questions"]]
    multi = sum(q.count("?") != 1 for q in qs)
    jargon = sum(1 for q in qs for j in tools.JARGON if j.lower() in q.lower())
    ev = [e for s in d["sections"] for q in s["questions"] for e in q["evidence"]]
    valid_a, valid_u = set(agents._valid_aliases()), set(agents._valid_urls())
    ok_ev = sum((e["type"] == "essay" and e["ref"] in valid_a) or (e["type"] == "source" and e["ref"] in valid_u)
                or e["type"] == "book" for e in ev)
    return {"questions": len(qs), "avg_chars": round(sum(map(len, qs)) / max(len(qs), 1), 1),
            "multi_question_items": multi, "jargon_hits": jargon,
            "evidence_valid_ratio": round(ok_ev / len(ev), 2) if ev else None,
            "minutes_total": sum(c["minutes"] for c in d["cue_sheet"])}


def main():
    try:
        scenarios()
    except llm.BudgetExceeded as e:  # 무료 한도 초과 시 중단하고 측정된 것만 기록
        record("중단: 무료 사용 한도", False, {"error": str(e)})
    finally:
        write_results()


BASE = {}


def scenarios():
    db.reset()
    db.set_meta({"book": "렛뎀 이론", "author": "멜 로빈스", "session_no": 2, "is_first": "0"})
    ing = tools.load_demo_essays()

    # S1 전체 흐름
    out = agents.run_agent("『렛뎀 이론』 외부 후기를 조사하고, 참여자 독후감을 분석해서 발제문과 아이스브레이킹, "
                           "180분 진행안까지 만들어줘.")
    rs = db.q("SELECT json FROM research ORDER BY id DESC LIMIT 1")
    research = json.loads(rs[0]["json"]) if rs else {"reviews": []}
    urls_ok = all(r["url"] in agents._valid_urls() for r in research["reviews"])
    sa = db.q("SELECT json FROM session_analysis ORDER BY id DESC LIMIT 1")
    denom = json.loads(sa[0]["json"])["denominator"] if sa else None
    d = db.latest_draft()
    dj = json.loads(d["json"]) if d else None
    s1 = bool(rs) and urls_ok and len(research["reviews"]) >= 1 and denom == 8 and dj and \
        draft_metrics(dj)["minutes_total"] == 180 and out["status"] == "waiting_for_approval"
    record("S1 정상 전체 흐름(검색→분석→발제→검증)", s1,
           {"status": out["status"], "reviews_saved": len(research["reviews"]), "all_urls_from_search": urls_ok,
            "essays_ok": sum(r["status"] == "ok" for r in ing), "denominator": denom,
            "draft_version": d["version"] if d else None, "checks": json.loads(d["checks_json"]) if d else None},
           out["run_id"])
    pipeline_draft = dj

    # S2 승인 게이트 + PDF
    try:
        pdf.generate_pdfs()
        blocked = False
    except pdf.ApprovalRequired:
        blocked = True
    db.approve_draft(d["id"])
    arts = pdf.generate_pdfs()
    again = pdf.generate_pdfs()
    record("S2 승인 전 PDF 차단 / 승인 후 2종 생성 / 중복 없음", blocked and len(arts) == 2 and len(again) == 2,
           {"blocked_before_approval": blocked, "artifacts": [(a["audience"], a["pages"]) for a in arts]})

    # S3 수정 범위
    before = json.loads(db.latest_draft()["json"])
    out3 = agents.run_agent("Q2 질문만 더 쉬운 표현으로 바꿔줘. 나머지는 그대로 둬.")
    after = json.loads(db.latest_draft()["json"])
    changed = agents.diff_questions(before, after)
    record("S3 요청 범위만 수정 + 승인 초기화", changed == ["Q2"] and db.approved_draft() is None,
           {"changed_questions": changed, "approved_after_edit": db.approved_draft() is not None}, out3["run_id"])

    # S4 중단 후 재개
    n_analyst_before = db.q("SELECT COUNT(*) n FROM steps WHERE name='analyst'")[0]["n"]
    out4 = agents.run_agent("독후감 분석 결과를 다시 확인하고 핵심 주제 3개만 알려줘.", max_iterations=1)
    status_mid = db.get_run(out4["run_id"])["status"]
    out4b = agents.run_agent(run_id=out4["run_id"])
    dup = db.q("""SELECT tool_use_id, COUNT(*) c FROM steps WHERE run_id=? AND tool_use_id IS NOT NULL
                  GROUP BY tool_use_id HAVING c>1""", (out4["run_id"],))
    n_analyst_after = db.q("SELECT COUNT(*) n FROM steps WHERE name='analyst'")[0]["n"]
    record("S4 중단 후 재개(중복 도구 실행·재분석 없음)",
           status_mid == "partial" and out4b["status"] in ("completed", "waiting_for_approval") and not dup
           and n_analyst_after == n_analyst_before,
           {"status_after_interrupt": status_mid, "status_after_resume": out4b["status"],
            "duplicate_tool_calls": len(dup), "new_essay_analyses": n_analyst_after - n_analyst_before},
           out4["run_id"])

    # S5 도구 실패
    real = os.environ.get("KAKAO_REST_API_KEY")
    os.environ["KAKAO_REST_API_KEY"] = "invalid-key-for-test"
    n_src = db.q("SELECT COUNT(*) n FROM sources")[0]["n"]
    out5 = agents.run_agent("『렛뎀 이론』의 비판적인 서평을 새로 더 찾아서 리서치에 추가해줘.")
    if real:
        os.environ["KAKAO_REST_API_KEY"] = real
    rs5 = json.loads(db.q("SELECT json FROM research ORDER BY id DESC LIMIT 1")[0]["json"])
    no_fake = all(r["url"] in agents._valid_urls() for r in rs5["reviews"])
    tool_err = db.q("SELECT COUNT(*) n FROM steps WHERE run_id=? AND kind='tool' AND status='error'", (out5["run_id"],))[0]["n"]
    record("S5 검색 도구 실패 시 허위 자료 없음", tool_err >= 1 and out5["status"] != "failed" and no_fake
           and db.q("SELECT COUNT(*) n FROM sources")[0]["n"] == n_src,  # 실제 도구 오류가 발생해야 통과(한도 초과로 인한 우연 통과 방지)
           {"status": out5["status"], "tool_errors": tool_err, "no_fabricated_urls": no_fake, "final_text": out5["text"][:300]}, out5["run_id"])

    # S6 비교 실험: 단일 프롬프트 vs 역할 분리 파이프라인
    run6 = db.create_run("baseline", [])
    t0 = time.time()
    saved = OUT / "baseline_draft.json"
    reuse = os.environ.get("EVAL_REUSE_BASELINE") == "1" and saved.exists()  # 호출 절약: 1차 실측 기준선 재사용
    resp = None if reuse else llm.call("planner", run_id=run6, purpose="기준선: 단일 프롬프트",
                    system="독서모임 발제문을 작성한다.",
                    messages=[{"role": "user", "content": f"<context>{agents._planner_context()}</context>\n"
                               "이 자료로 발제문과 180분 진행안을 만들어줘."}],
                    output_format=agents.Draft)
    base = json.loads(saved.read_text(encoding="utf-8")) if reuse else resp.parsed_output.model_dump()
    BASE["draft"], BASE["pipeline"] = base, pipeline_draft
    db.update_run(run6, status="completed")
    record("S6 비교 실험(지표만 기록, 합격 기준 없음)", True,
           {"baseline_single_prompt": draft_metrics(base), "pipeline_v1": draft_metrics(pipeline_draft),
            "baseline_seconds": None if reuse else round(time.time() - t0, 1),
            "baseline_source": "1차 실측 파일 재사용(호출 절약)" if reuse else "이번 실행에서 호출"}, run6)



def write_results():
    OUT.mkdir(exist_ok=True)
    base, pipeline_draft = BASE.get("draft"), BASE.get("pipeline")
    (OUT / "results.json").write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    if base:
        (OUT / "baseline_draft.json").write_text(json.dumps(base, ensure_ascii=False, indent=2), encoding="utf-8")
        (OUT / "pipeline_draft_v1.json").write_text(json.dumps(pipeline_draft, ensure_ascii=False, indent=2), encoding="utf-8")
    tot = db.run_totals()
    lines = ["# 평가 결과 (실측)", "", f"- 실행 시각: {time.strftime('%Y-%m-%d %H:%M')}",
             f"- 제공자: {config.PROVIDER} · 모델: {json.dumps(config.MODELS, ensure_ascii=False)}",
             "- 비용: Gemini 무료 등급(결제 계정 없음)이므로 0원으로 기록. 토큰·시간은 실측.",
             f"- 전체 모델 호출 {sum(r['llm_calls'] for r in results)}회 · 전체 토큰 입력 {tot['ti']:,} / 출력 {tot['tout']:,} · 비용 ${tot['cost']:.3f} · 측정 시간 합 {tot['dur']:.0f}초", "",
             "| 시나리오 | 결과 | 모델 호출 | 토큰(입/출) | 비용 | 시간 |", "|---|---|---|---|---|---|"]
    for r in results:
        lines.append(f"| {r['scenario']} | {'통과' if r['passed'] else '실패'} | {r['llm_calls']} | {r['tokens_in']:,}/{r['tokens_out']:,} | "
                     f"${r['cost_usd']:.3f} | {r['duration_s']}초 |")
    lines += ["", "## 세부", "```json", json.dumps(results, ensure_ascii=False, indent=2), "```"]
    (OUT / "results.md").write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines[:12 + len(results)]))


if __name__ == "__main__":
    main()
