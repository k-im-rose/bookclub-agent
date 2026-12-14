"""독서모임 기획·운영 에이전트 — Streamlit 데모 (가상 데이터 전용)."""
import json
import time
from pathlib import Path

import pandas as pd
import streamlit as st

from bookclub import agents, config, db, pdf, tools

st.set_page_config(page_title="독서모임 발제 에이전트 (데모)", page_icon="📚", layout="wide")
db.init()

# ---------------------------------------------------------------- 접근 코드(선택)
code = config.access_code()
if code and not st.session_state.get("ok"):
    st.title("📚 독서모임 발제 에이전트")
    if st.text_input("접근 코드", type="password") == code:
        st.session_state.ok = True
        st.rerun()
    st.stop()

st.title("📚 독서모임 기획·운영 에이전트")
st.caption("가상 데이터 데모 · 실제 참여자 정보는 사용하지 않습니다 · 쉬운 질문, 깊은 생각")

# ---------------------------------------------------------------- 사이드바
with st.sidebar:
    st.header("모임 정보")
    m = db.get_meta()
    with st.form("meta"):
        book = st.text_input("책 제목", m["book"])
        author = st.text_input("저자", m["author"])
        c1, c2 = st.columns(2)
        session_no = c1.number_input("회차", 1, 12, int(m["session_no"]))
        start_time = c2.text_input("시작 시각", m["start_time"])
        date = st.text_input("모임 날짜", m["date"], placeholder="2026-12-20")
        is_first = st.checkbox("첫 회차(오프닝 진행)", m["is_first"] == "1")
        if st.form_submit_button("저장"):
            db.set_meta({"book": book, "author": author, "session_no": session_no, "start_time": start_time,
                         "date": date, "is_first": "1" if is_first else "0"})
            st.rerun()

    st.header("참여자 독후감 (가상)")
    if st.button("가상 독후감 8편 불러오기", use_container_width=True):
        res = tools.load_demo_essays()
        st.session_state.ingest = res
    up = st.file_uploader("독후감 파일(.txt, 파일명 앞부분=참여자 식별자 예: P09_후기.txt)",
                          type=["txt", "md"], accept_multiple_files=True)
    if up and st.button("업로드한 파일 입력"):
        st.session_state.ingest = [tools.add_essay(f.name.split("_")[0].split(".")[0],
                                                   f.read().decode("utf-8", "ignore")) for f in up]
    with st.expander("붙여넣기로 입력"):
        alias = st.text_input("참여자 식별자", "P09")
        txt = st.text_area("독후감 내용")
        if st.button("입력"):
            st.session_state.ingest = [tools.add_essay(alias, txt)]
    if st.session_state.get("ingest"):
        res = st.session_state.ingest
        ok = sum(r["status"] == "ok" for r in res)
        st.info(f"정상 {ok} · 중복 {sum(r['status'] == 'duplicate' for r in res)} · "
                f"실패 {sum(r['status'] == 'failed' for r in res)}")
        for r in res:
            if r["status"] != "ok":
                st.caption(f"{r['alias']}: {r['status']} — {r.get('reason', '')}")
    st.caption(f"입력된 독후감: {tools.essays_overview()['count']}편")

    st.header("사용량")
    tot = db.run_totals()
    st.metric("누적 비용", f"${tot['cost']:.3f}", help="Gemini 무료 등급은 0원으로 기록")
    st.caption(f"토큰 입력 {tot['ti']:,} · 출력 {tot['tout']:,}")
    st.caption(f"오늘 모델 호출 {db.today_llm_calls()}/{config.DAILY_LLM_CALL_LIMIT}회 · "
               f"실행 {db.today_runs()}/{config.DAILY_RUN_LIMIT}회 (무료 한도 보호)")
    with st.expander("모델 설정"):
        st.json({"provider": config.PROVIDER, **config.MODELS})
    if st.button("데모 데이터 초기화", type="secondary"):
        db.reset()
        st.session_state.clear()
        st.rerun()

model_key = ("GEMINI_API_KEY", config.gemini_key()) if config.PROVIDER == "gemini" else ("ANTHROPIC_API_KEY", config.anthropic_key())
missing = [n for n, v in (model_key, ("KAKAO_REST_API_KEY", config.kakao_key())) if not v]
if missing:
    st.warning(f"환경변수가 설정되지 않았습니다: {', '.join(missing)}")

tab_chat, tab_res, tab_ana, tab_draft, tab_out, tab_log = st.tabs(
    ["💬 채팅", "🔎 리서치", "📝 독후감 분석", "🗒 발제문·승인", "📄 결과물", "🧾 실행 기록"])


def run_with_status(request=None, run_id=None):
    with st.status("에이전트 실행 중…", expanded=True) as s:
        out = agents.run_agent(request or "", run_id=run_id, emit=lambda t: s.write(t))
        tot = db.run_totals(out["run_id"]) if out["run_id"] else {"cost": 0, "dur": 0}
        s.update(label=f"{out['status']} · ${tot['cost']:.3f} · {tot['dur']:.0f}초", state="complete"
                 if out["status"] in ("completed", "waiting_for_approval") else "error")
    db.x("INSERT INTO chat(role,content,run_id,created_at) VALUES(?,?,?,?)",
         ("assistant", out["text"], out["run_id"], time.time()))
    return out


# ---------------------------------------------------------------- 채팅
with tab_chat:
    st.caption("예: '렛뎀 이론 외부 후기를 조사해줘' · '독후감 분석하고 발제문이랑 180분 진행안 만들어줘' · "
               "'Q2를 더 쉽게 바꿔줘' · '아이스브레이킹을 관계 지도 그리기로 바꿔줘'")
    for c in db.q("SELECT * FROM chat ORDER BY id"):
        with st.chat_message(c["role"]):
            st.markdown(c["content"])
    stuck = db.q("SELECT id, status, error FROM runs WHERE status IN ('running','partial','failed') ORDER BY id DESC LIMIT 1")
    if stuck:
        r = stuck[0]
        st.warning(f"중단된 실행 #{r['id']} ({r['status']}) {r['error'] or ''}")
        if st.button("⏯ 이어서 실행", key="resume"):
            run_with_status(run_id=r["id"])
            st.rerun()
    if prompt := st.chat_input("무엇을 도와드릴까요?"):
        db.x("INSERT INTO chat(role,content,created_at) VALUES(?,?,?)", ("user", prompt, time.time()))
        with st.chat_message("user"):
            st.markdown(prompt)
        run_with_status(prompt)
        st.rerun()

# ---------------------------------------------------------------- 리서치
with tab_res:
    rs = db.q("SELECT json FROM research ORDER BY id DESC LIMIT 1")
    if rs:
        r = json.loads(rs[0]["json"])
        st.subheader(f"『{r['book']['title']}』 {r['book'].get('author', '')}")
        st.write(r["book"]["summary"])
        p = r["perspectives"]
        c1, c2, c3 = st.columns(3)
        c1.markdown("**공통 관점**\n\n" + "\n".join(f"- {x}" for x in p["common"]))
        c2.markdown("**비판 관점**\n\n" + "\n".join(f"- {x}" for x in p["critical"]))
        c3.markdown("**상반 해석**\n\n" + "\n".join(f"- {x}" for x in p["contrasting"]))
        if p["gaps"]:
            st.info("자료 부족: " + " / ".join(p["gaps"]))
        st.dataframe(pd.DataFrame(r["reviews"]), use_container_width=True)
    st.caption("검색으로 수집한 출처 (본문 전문은 저장하지 않음)")
    srcs = db.q("SELECT title, url, published, collected_at, fetched FROM sources ORDER BY fetched DESC, collected_at DESC")
    if srcs:
        st.dataframe(pd.DataFrame(srcs), use_container_width=True)
    books = db.q("SELECT title, authors, publisher, published, url FROM books")
    if books:
        st.dataframe(pd.DataFrame(books), use_container_width=True)

# ---------------------------------------------------------------- 독후감 분석
with tab_ana:
    sa = db.q("SELECT json FROM session_analysis ORDER BY id DESC LIMIT 1")
    if sa:
        a = json.loads(sa[0]["json"])
        st.subheader(f"주제별 언급 인원 (분모: 정상 입력 {a['denominator']}편)")
        st.dataframe(pd.DataFrame([{"주제": t["theme"], "인원": f"{t['count']}/{t['denominator']}",
                                    "비율": f"{t['ratio'] * 100:.0f}%", "참여자": ", ".join(t["aliases"])}
                                   for t in a["themes"]]), use_container_width=True)
        c1, c2, c3 = st.columns(3)
        c1.markdown("**공통**\n\n" + "\n".join(f"- {x}" for x in a["common"]))
        c2.markdown("**상반**\n\n" + "\n".join(f"- {x}" for x in a["contrasting"]))
        c3.markdown("**소수**\n\n" + "\n".join(f"- {x}" for x in a["minority"]))
        for pe in a["per_essay"]:
            with st.expander(f"{pe['alias']} · {pe['key_thought'][:60]}"):
                st.write("경험:", pe["experiences"])
                st.write("질문:", pe["questions"])
                st.write(f"근거 문장({'원문 확인' if pe['evidence_verified'] else '미확인'}): {pe['evidence_quote']}")
    else:
        st.info("아직 분석 결과가 없습니다. 채팅에서 '독후감 분석해줘'라고 요청하세요.")

# ---------------------------------------------------------------- 발제문·승인
with tab_draft:
    drafts = db.q("SELECT id, version, status, request FROM drafts ORDER BY version DESC")
    if not drafts:
        st.info("아직 발제문이 없습니다.")
    else:
        latest = drafts[0]
        sel = st.selectbox("버전", [d["version"] for d in drafts],
                           format_func=lambda v: next(f"v{d['version']} · {d['status']}" for d in drafts if d["version"] == v))
        d = db.q("SELECT * FROM drafts WHERE version=?", (sel,))[0]
        dj, ck = json.loads(d["json"]), json.loads(d["checks_json"])
        c1, c2, c3 = st.columns(3)
        c1.metric("진행안 합계", f"{ck['minutes_total']}분")
        c2.metric("핵심 질문", ck["question_count"])
        c3.metric("자동 검증", "통과" if ck["passed"] else "확인 필요", f"재작성 {ck.get('rewrites', 0)}회")
        for i in ck["issues"] + ck.get("llm_issues", []):
            st.caption(f"⚠️ {i.get('where') or i.get('question_id')}: {i['problem']}")
        st.subheader(dj["title"])
        st.write(dj["intro"])
        st.markdown(f"**아이스브레이킹 · {dj['icebreaker']['title']}** ({dj['icebreaker']['minutes']}분) — {dj['icebreaker']['how']}")
        for s in dj["sections"]:
            st.markdown(f"#### {s['name']} ({s['minutes']}분)")
            for qn in s["questions"]:
                st.markdown(f"**{qn['id']}. {qn['text']}**")
                st.caption("꼬리 질문: " + " / ".join(qn["follow_ups"]) + f" · 의도: {qn['rationale']}")
        st.markdown(f"**마무리:** {dj['closing_question']}")
        st.markdown("#### 180분 진행안")
        st.dataframe(pd.DataFrame(tools.schedule_times(dj["cue_sheet"], db.get_meta()["start_time"]))[
            ["time", "label", "minutes", "description"]], use_container_width=True)
        if d["id"] == latest["id"] and d["status"] == "draft":
            if st.button(f"✅ v{d['version']} 최종 승인", type="primary"):
                db.approve_draft(d["id"])
                st.rerun()
        elif d["status"] == "approved":
            st.success(f"v{d['version']} 승인됨 · '결과물' 탭에서 PDF를 만드세요.")

# ---------------------------------------------------------------- 결과물
with tab_out:
    ad = db.approved_draft()
    st.write(f"승인된 버전: {'v' + str(ad['version']) if ad else '없음'}")
    if st.button("📄 참여자용·운영자용 PDF 생성"):
        try:
            pdf.generate_pdfs()
            st.success("생성 완료")
        except pdf.ApprovalRequired as e:
            st.error(str(e))
        except Exception as e:
            st.error(f"생성 실패: {e}")
    for a in db.q("SELECT a.*, d.version FROM artifacts a JOIN drafts d ON d.id=a.draft_id ORDER BY a.id DESC"):
        p = Path(a["path"])
        if p.exists():
            label = "참여자용 발제문" if a["audience"] == "participant" else "운영자용 통합 자료"
            st.download_button(f"⬇️ v{a['version']} {label} ({a['pages']}쪽)", p.read_bytes(), p.name,
                               "application/pdf", key=f"dl{a['id']}")

# ---------------------------------------------------------------- 실행 기록
with tab_log:
    runs = db.q("SELECT id, request, status, iterations, error, created_at FROM runs ORDER BY id DESC")
    for r in runs:
        t = db.run_totals(r["id"])
        with st.expander(f"#{r['id']} {r['status']} · {r['request'][:40]} · 토큰 {t['ti']:,}/{t['tout']:,} · "
                         f"${t['cost']:.3f} · {t['dur']:.0f}초"):
            steps = db.q("""SELECT kind, name, model, purpose, input_summary, output_summary, status, error,
                            tokens_in, tokens_out, cache_read, round(cost_usd,4) cost, round(duration_s,1) sec
                            FROM steps WHERE run_id=? ORDER BY id""", (r["id"],))
            st.dataframe(pd.DataFrame(steps), use_container_width=True)
