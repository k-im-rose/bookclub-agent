"""승인된 발제문 버전으로 PDF 2종 생성 (결정적 코드). 승인 게이트를 여기서 강제한다."""
import hashlib
import logging
import json
import re
import time

from fpdf import FPDF
from pypdf import PdfReader

from . import config, db, tools

logging.getLogger("fontTools").setLevel(logging.ERROR)


class ApprovalRequired(Exception):
    pass


class _PDF(FPDF):
    def __init__(self, footer_text: str):
        super().__init__(format="A4")
        self.footer_text = footer_text
        self.add_font("Nanum", "", str(config.FONT_DIR / "NanumGothic.ttf"))
        self.add_font("Nanum", "B", str(config.FONT_DIR / "NanumGothicBold.ttf"))
        self.set_auto_page_break(True, margin=18)
        self.set_margins(18, 18, 18)

    def footer(self):
        self.set_y(-12)
        self.set_font("Nanum", "", 8)
        self.set_text_color(130)
        self.cell(0, 6, f"{self.footer_text} · {self.page_no()}", align="C")
        self.set_text_color(0)

    def h1(self, t):
        self.set_font("Nanum", "B", 17)
        self.multi_cell(0, 9, t)
        self.ln(2)

    def h2(self, t):
        self.ln(3)
        self.set_font("Nanum", "B", 13)
        self.multi_cell(0, 7, t)
        self.set_draw_color(180)
        self.line(self.l_margin, self.get_y(), self.w - self.r_margin, self.get_y())
        self.ln(2)

    def p(self, t, size=10.5, bold=False, indent=0):
        self.set_font("Nanum", "B" if bold else "", size)
        self.set_x(self.l_margin + indent)
        self.multi_cell(self.w - self.l_margin - self.r_margin - indent, 6, t)

    def bullet(self, t, indent=0, size=10.5):
        self.p(f"• {t}", size=size, indent=indent)


def _header(pdf: _PDF, meta: dict, draft: dict, label: str):
    pdf.h1(draft["title"])
    pdf.p(f"{label} · {meta['club']}", size=9)
    pdf.p(f"읽을거리: {meta['author']} 『{meta['book']}』 · {meta['session_no']}회차"
          + (f" · {meta['date']}" if meta.get("date") else ""), size=10)
    pdf.ln(2)


def _schedule(pdf: _PDF, meta, draft, detail: bool):
    pdf.h2("시간표 (180분)")
    for c in tools.schedule_times(draft["cue_sheet"], meta.get("start_time", "15:00")):
        pdf.p(f"{c['time']}  {c['label']} ({c['minutes']}분)", bold=True, size=10.5)
        if detail:
            pdf.p(c["description"], size=9.5, indent=6)


def build_participant(meta, draft, path):
    pdf = _PDF("참여자용 발제문 · 가상 데모")
    pdf.add_page()
    _header(pdf, meta, draft, "참여자용 발제문")
    pdf.p(draft["intro"])
    _schedule(pdf, meta, draft, detail=False)
    if draft["notices"]:
        pdf.h2("공지")
        for n in draft["notices"]:
            pdf.bullet(n)
    ib = draft["icebreaker"]
    pdf.h2(f"여는 활동: {ib['title']}")
    pdf.p(ib["how"])
    pdf.h2("북토크")
    pdf.p("모든 질문에 답하지 않아도 괜찮아요. 마음이 가는 질문에 오래 머물러도 좋습니다.", size=9.5)
    for s in draft["sections"]:
        pdf.p(f"\n{s['name']}", bold=True, size=12)
        if s.get("guide"):
            pdf.p(s["guide"], size=9.5)
        for qn in s["questions"]:
            pdf.bullet(qn["text"])
    pdf.h2("마무리")
    pdf.p(draft["closing_question"])
    pdf.output(str(path))


def build_operator(meta, draft, checks, analysis, research, path):
    pdf = _PDF("운영자용 통합 자료 · 비공개 · 가상 데모")
    pdf.add_page()
    _header(pdf, meta, draft, "운영자용 통합 자료")
    _schedule(pdf, meta, draft, detail=True)
    ib = draft["icebreaker"]
    pdf.h2(f"아이스브레이킹: {ib['title']} ({ib['minutes']}분)")
    pdf.p(ib["how"])
    pdf.p(f"주제 연결: {ib['link_to_theme']}", size=9.5)
    if ib["materials"]:
        pdf.p("준비물: " + ", ".join(ib["materials"]), size=9.5)
    pdf.h2("발제 질문 · 근거 · 꼬리 질문")
    for s in draft["sections"]:
        pdf.p(f"{s['name']} ({s['minutes']}분)", bold=True, size=12)
        for qn in s["questions"]:
            pdf.p(f"{qn['id']}. {qn['text']}", bold=True)
            pdf.p(f"의도: {qn['rationale']}", size=9.5, indent=6)
            for f in qn["follow_ups"]:
                pdf.bullet(f"꼬리 질문: {f}", indent=6, size=9.5)
            for ev in qn["evidence"]:
                pdf.bullet(f"근거({ev['type']}): {ev['ref']} — {ev['note']}", indent=6, size=9)
            pdf.ln(1)
    pdf.p(f"마무리 질문: {draft['closing_question']}", bold=True)
    if draft["operator_notes"]:
        pdf.h2("운영 메모")
        for n in draft["operator_notes"]:
            pdf.bullet(n, size=9.5)
    if analysis:
        pdf.h2(f"참여자 독후감 분석 (분모: 정상 입력 {analysis['denominator']}편)")
        for t in analysis["themes"]:
            pdf.bullet(f"{t['theme']}: {t['count']}/{t['denominator']}명 ({t['ratio'] * 100:.0f}%) — "
                       f"{', '.join(t['aliases'])}", size=9.5)
        for label, key in (("공통 관점", "common"), ("상반 관점", "contrasting"), ("소수 관점", "minority")):
            for v in analysis.get(key, []):
                pdf.bullet(f"[{label}] {v}", size=9.5)
        pdf.p("개인별 요약", bold=True)
        for pe in analysis["per_essay"]:
            mark = "원문 확인" if pe.get("evidence_verified") else "근거 미확인"
            pdf.bullet(f"{pe['alias']}: {pe['key_thought']} (근거 문장 {mark})", size=9)
    if research:
        pdf.h2("외부 리서치 출처")
        for r in research.get("reviews", []):
            pdf.bullet(f"[{r['stance']}·{r.get('verified', '')}] {r['key_point']}", size=9)
            pdf.p(r["url"], size=8, indent=6)
        for g in research.get("perspectives", {}).get("gaps", []):
            pdf.bullet(f"자료 부족: {g}", size=9)
    pdf.h2("자동 검증 결과")
    pdf.p(f"진행안 합계 {checks['minutes_total']}분 · 질문 {checks['question_count']}개 · "
          f"검증 통과 {'예' if checks['passed'] else '아니오'} · 재작성 {checks.get('rewrites', 0)}회", size=9.5)
    for i in (checks.get("issues", []) + checks.get("llm_issues", []))[:10]:
        pdf.bullet(f"{i.get('where') or i.get('question_id')}: {i['problem']}", size=9)
    pdf.output(str(path))


def generate_pdfs(run_id: int | None = None) -> list[dict]:
    d = db.approved_draft()
    if not d:
        raise ApprovalRequired("승인된 발제문 버전이 없습니다. 먼저 최신 버전을 승인하세요.")
    existing = db.q("SELECT * FROM artifacts WHERE draft_id=?", (d["id"],))
    if len(existing) == 2:  # 같은 승인 버전으로 중복 생성하지 않음
        return existing
    meta, draft, checks = db.get_meta(), json.loads(d["json"]), json.loads(d["checks_json"])
    sa = db.q("SELECT json FROM session_analysis ORDER BY id DESC LIMIT 1")
    rs = db.q("SELECT json FROM research ORDER BY id DESC LIMIT 1")
    analysis = json.loads(sa[0]["json"]) if sa else None
    research = json.loads(rs[0]["json"]) if rs else None
    config.ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)
    out = []
    aliases = [r["alias"] for r in db.q("SELECT alias FROM essays")]
    for audience in ("participant", "operator"):
        t0 = time.time()
        path = config.ARTIFACT_DIR / f"v{d['version']}_{audience}.pdf"
        if audience == "participant":
            build_participant(meta, draft, path)
        else:
            build_operator(meta, draft, checks, analysis, research, path)
        text = "".join(p.extract_text() or "" for p in PdfReader(str(path)).pages)
        pages = len(PdfReader(str(path)).pages)
        if audience == "participant":  # 참여자용에 참여자 식별자가 들어가면 실패 처리
            leaked = [a for a in aliases if re.search(rf"\b{a}\b", text)]
            if leaked:
                path.unlink()
                raise RuntimeError(f"참여자용 PDF에 참여자 식별자가 포함되어 생성을 중단했습니다: {leaked}")
        if pages < 1 or not path.exists():
            raise RuntimeError("PDF 렌더링 실패")
        sha = hashlib.sha256(path.read_bytes()).hexdigest()
        db.x("INSERT OR IGNORE INTO artifacts(draft_id,audience,path,sha256,pages,created_at) VALUES(?,?,?,?,?,?)",
             (d["id"], audience, str(path), sha, pages, time.time()))
        db.log_step(run_id, "code", f"generate_pdf:{audience}", purpose="PDF 생성",
                    input_summary=f"승인 버전 v{d['version']}", output_summary=f"{pages}쪽 sha256={sha[:12]}",
                    duration=time.time() - t0)
    return db.q("SELECT * FROM artifacts WHERE draft_id=?", (d["id"],))
