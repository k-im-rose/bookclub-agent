"""API 키 없이 실행되는 결정적 로직 테스트."""
import json

import pytest

from bookclub import agents, config, db, pdf, tools


@pytest.fixture(autouse=True)
def tmp_db(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "t.db")
    monkeypatch.setattr(config, "ARTIFACT_DIR", tmp_path / "art")
    db.init()


SAMPLE = {
    "title": "렛뎀 이론 — 내버려두기와 함께하기", "intro": "서로를 바꾸려 하지 않을 때 무엇이 남을까요.",
    "notices": ["처음 오신 분은 이름만 짧게 소개해 주세요."],
    "icebreaker": {"title": "요즘 내려놓은 것 하나", "how": "한 사람씩 한 문장", "minutes": 30, "materials": [],
                   "link_to_theme": "관계"},
    "sections": [{"name": "〈우리의 생각〉", "minutes": 40, "guide": "가볍게",
                  "questions": [{"id": "Q1", "text": "최근 누군가를 바꾸려다 그만둔 순간이 있나요?",
                                 "follow_ups": ["그때 마음은?"], "rationale": "경험에서 시작",
                                 "evidence": [{"type": "essay", "ref": "P01", "note": "팀장 경험"}]}]}],
    "closing_question": "처음 질문에 대한 답이 달라졌나요?",
    "cue_sheet": [{"label": "아이스브레이킹", "minutes": 30, "description": ""},
                  {"label": "토론 1부", "minutes": 40, "description": ""},
                  {"label": "휴식", "minutes": 10, "description": ""},
                  {"label": "토론 2부", "minutes": 60, "description": ""},
                  {"label": "공동체 적용", "minutes": 25, "description": ""},
                  {"label": "마무리", "minutes": 15, "description": ""}],
    "operator_notes": [],
}


def test_ingest_duplicates_and_failures():
    res = tools.load_demo_essays()
    assert sum(r["status"] == "ok" for r in res) == 8
    again = tools.load_demo_essays()
    assert all(r["status"] == "duplicate" for r in again)
    assert tools.add_essay("P99", "짧음")["status"] == "failed"


def test_theme_counts_uses_valid_denominator():
    out = tools.theme_counts([{"theme": "통제", "description": "", "aliases": ["P01", "P03", "P77"]}],
                             ["P01", "P02", "P03", "P04"])
    assert out[0]["count"] == 2 and out[0]["denominator"] == 4 and out[0]["ratio"] == 0.5


def test_question_rules():
    assert tools.check_question("최근 누군가를 바꾸려다 그만둔 순간이 있나요?") == []
    assert any("물음표" in i for i in tools.check_question("좋았나요? 왜 그런가요?"))
    assert any("용어" in i for i in tools.check_question("도파민이 몰입에 어떤 역할을 할까요?"))


def test_draft_checks_180_and_evidence():
    tools.load_demo_essays()
    ok = tools.check_draft(SAMPLE, ["P01"], [])
    assert ok["minutes_total"] == 180 and ok["passed"]
    bad = json.loads(json.dumps(SAMPLE))
    bad["cue_sheet"][0]["minutes"] = 20
    bad["sections"][0]["questions"][0]["evidence"][0]["ref"] = "P50"
    issues = tools.check_draft(bad, ["P01"], [])["issues"]
    assert len(issues) == 2


def test_approval_gate_and_pdfs():
    tools.load_demo_essays()
    d = db.save_draft(SAMPLE, {"minutes_total": 180, "question_count": 1, "issues": [], "passed": True}, "")
    with pytest.raises(pdf.ApprovalRequired):
        pdf.generate_pdfs()
    assert db.approve_draft(d["id"])
    arts = pdf.generate_pdfs()
    assert {a["audience"] for a in arts} == {"participant", "operator"}
    assert all(a["pages"] >= 1 for a in arts)
    assert len(pdf.generate_pdfs()) == 2  # 중복 생성 없음
    # 수정하면 승인 초기화
    db.save_draft(SAMPLE, {"minutes_total": 180, "question_count": 1, "issues": [], "passed": True}, "수정")
    assert db.approved_draft() is None


def test_resume_reuses_cached_tool_result(monkeypatch):
    calls = []
    monkeypatch.setattr(agents, "_exec_tool", lambda n, i, r: calls.append(n) or {"status": "ok"})
    run_id = db.create_run("t", [])
    msgs = [{"role": "user", "content": "x"},
            {"role": "assistant", "content": [{"type": "tool_use", "id": "tu1", "name": "get_state", "input": {}}]}]
    agents._run_pending_tools(run_id, msgs, lambda s: None)
    msgs.pop()  # 결과 전달 전에 중단됐다고 가정
    agents._run_pending_tools(run_id, msgs, lambda s: None)
    assert calls == ["get_state"]  # 두 번째는 캐시 사용


def test_diff_questions():
    new = json.loads(json.dumps(SAMPLE))
    new["sections"][0]["questions"][0]["text"] = "바뀐 질문인가요?"
    assert agents.diff_questions(SAMPLE, new) == ["Q1"]


def test_gemini_message_conversion_keeps_signature():
    from bookclub import llm
    msgs = [{"role": "user", "content": "요청"},
            {"role": "assistant", "content": [{"type": "tool_use", "id": "tu_1", "name": "get_state", "input": {}}],
             "gemini_parts": [{"function_call": {"name": "get_state", "args": {}}, "thought_signature": "AP9zaWc="}]},
            {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "tu_1", "content": "{}"}]}]
    c = llm._to_contents(msgs)
    assert c[1].role == "model" and c[1].parts[0].thought_signature == b"\x00\xffsig"
    assert c[2].parts[0].function_response.name == "get_state"


def test_daily_run_limit(monkeypatch):
    monkeypatch.setattr(config, "DAILY_RUN_LIMIT", 0)
    out = agents.run_agent("테스트")
    assert out["run_id"] is None and out["status"] == "partial"


def test_batch_tool_failure_skips_later_tools(monkeypatch):
    """묶음 호출에서 앞 도구가 실패하면 뒤 도구는 실행되지 않고, 모든 tool_use에 결과가 짝지어진다."""
    calls = []
    monkeypatch.setattr(agents, "_exec_tool", lambda n, i, r: calls.append(n) or (
        {"status": "empty"} if n == "analyze_essays" else {"status": "ok"}))
    run_id = db.create_run("t", [{"role": "user", "content": "x"}])
    uses = [{"type": "tool_use", "id": f"u{i}", "name": n, "input": {}}
            for i, n in enumerate(["save_research", "analyze_essays", "create_draft"])]
    messages = [{"role": "assistant", "content": uses}]
    agents._run_pending_tools(run_id, messages, lambda s: None)
    assert calls == ["save_research", "analyze_essays"]  # create_draft 미실행(순서 유지, 모델 호출 낭비 방지)
    res = messages[-1]["content"]
    assert [r["tool_use_id"] for r in res] == ["u0", "u1", "u2"] and res[2].get("is_error")
