"""SQLite 저장소: 실행·단계 로그, 리서치, 독후감, 분석, 발제 버전, 결과물."""
import json
import sqlite3
import time
from contextlib import contextmanager

from . import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS chat (id INTEGER PRIMARY KEY, role TEXT, content TEXT, run_id INTEGER, created_at REAL);
CREATE TABLE IF NOT EXISTS runs (
  id INTEGER PRIMARY KEY, request TEXT, status TEXT, messages_json TEXT, iterations INTEGER DEFAULT 0,
  final_text TEXT, error TEXT, created_at REAL, updated_at REAL);
CREATE TABLE IF NOT EXISTS steps (
  id INTEGER PRIMARY KEY, run_id INTEGER, kind TEXT, name TEXT, model TEXT, purpose TEXT,
  input_summary TEXT, output_summary TEXT, status TEXT, error TEXT,
  tokens_in INTEGER DEFAULT 0, tokens_out INTEGER DEFAULT 0, cache_read INTEGER DEFAULT 0, cache_write INTEGER DEFAULT 0,
  cost_usd REAL DEFAULT 0, duration_s REAL DEFAULT 0, tool_use_id TEXT, result_json TEXT, created_at REAL);
CREATE UNIQUE INDEX IF NOT EXISTS steps_tool_use ON steps(run_id, tool_use_id) WHERE tool_use_id IS NOT NULL;
CREATE TABLE IF NOT EXISTS books (
  isbn TEXT PRIMARY KEY, title TEXT, authors TEXT, publisher TEXT, published TEXT, url TEXT, summary TEXT, collected_at TEXT);
CREATE TABLE IF NOT EXISTS sources (
  url TEXT PRIMARY KEY, title TEXT, snippet TEXT, source_type TEXT, published TEXT, collected_at TEXT,
  fetched INTEGER DEFAULT 0, excerpt TEXT);
CREATE TABLE IF NOT EXISTS research (id INTEGER PRIMARY KEY, json TEXT, created_at REAL);
CREATE TABLE IF NOT EXISTS essays (id INTEGER PRIMARY KEY, alias TEXT UNIQUE, text TEXT, hash TEXT UNIQUE, created_at REAL);
CREATE TABLE IF NOT EXISTS essay_analyses (essay_id INTEGER PRIMARY KEY, json TEXT, evidence_verified INTEGER);
CREATE TABLE IF NOT EXISTS session_analysis (id INTEGER PRIMARY KEY, json TEXT, created_at REAL);
CREATE TABLE IF NOT EXISTS drafts (
  id INTEGER PRIMARY KEY, version INTEGER, json TEXT, checks_json TEXT, status TEXT, request TEXT,
  created_at REAL, approved_at REAL);
CREATE TABLE IF NOT EXISTS artifacts (
  id INTEGER PRIMARY KEY, draft_id INTEGER, audience TEXT, path TEXT, sha256 TEXT, pages INTEGER, created_at REAL,
  UNIQUE(draft_id, audience));
"""


@contextmanager
def conn():
    config.DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(config.DB_PATH, timeout=30, check_same_thread=False)
    c.row_factory = sqlite3.Row
    try:
        yield c
        c.commit()
    finally:
        c.close()


def init():
    with conn() as c:
        c.executescript(SCHEMA)


def reset():
    """데모 초기화: 모든 데이터 삭제."""
    if config.DB_PATH.exists():
        config.DB_PATH.unlink()
    init()


def q(sql: str, args=()) -> list[dict]:
    with conn() as c:
        return [dict(r) for r in c.execute(sql, args).fetchall()]


def x(sql: str, args=()) -> int:
    with conn() as c:
        cur = c.execute(sql, args)
        return cur.lastrowid


# ---- meta (모임 정보) ----
DEFAULT_META = {
    "club": "우리, 관계, 공동체 (가상 데모 모임)",
    "book": "렛뎀 이론",
    "author": "멜 로빈스",
    "session_no": "2",
    "is_first": "0",
    "date": "",
    "start_time": "15:00",
}


def get_meta() -> dict:
    rows = {r["key"]: r["value"] for r in q("SELECT key, value FROM meta")}
    return {**DEFAULT_META, **rows}


def set_meta(d: dict):
    for k, v in d.items():
        x("INSERT INTO meta(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (k, str(v)))


# ---- runs / steps ----
def create_run(request: str, messages: list) -> int:
    now = time.time()
    return x("INSERT INTO runs(request,status,messages_json,created_at,updated_at) VALUES(?,?,?,?,?)",
             (request, "running", json.dumps(messages, ensure_ascii=False), now, now))


def update_run(run_id: int, **kw):
    kw["updated_at"] = time.time()
    if "messages" in kw:
        kw["messages_json"] = json.dumps(kw.pop("messages"), ensure_ascii=False)
    sets = ",".join(f"{k}=?" for k in kw)
    x(f"UPDATE runs SET {sets} WHERE id=?", (*kw.values(), run_id))


def get_run(run_id: int) -> dict | None:
    r = q("SELECT * FROM runs WHERE id=?", (run_id,))
    return r[0] if r else None


def log_step(run_id, kind, name, model="", purpose="", input_summary="", output_summary="", status="ok",
             error="", usage=None, cost=0.0, duration=0.0, tool_use_id=None, result=None) -> int:
    u = usage
    return x(
        """INSERT INTO steps(run_id,kind,name,model,purpose,input_summary,output_summary,status,error,
           tokens_in,tokens_out,cache_read,cache_write,cost_usd,duration_s,tool_use_id,result_json,created_at)
           VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (run_id, kind, name, model, purpose, input_summary[:500], output_summary[:500], status, error[:500],
         getattr(u, "input_tokens", 0) or 0, getattr(u, "output_tokens", 0) or 0,
         getattr(u, "cache_read_input_tokens", 0) or 0, getattr(u, "cache_creation_input_tokens", 0) or 0,
         cost, duration, tool_use_id, json.dumps(result, ensure_ascii=False) if result is not None else None,
         time.time()))


def cached_tool_result(run_id: int, tool_use_id: str):
    r = q("SELECT result_json FROM steps WHERE run_id=? AND tool_use_id=? AND status='ok'", (run_id, tool_use_id))
    return json.loads(r[0]["result_json"]) if r and r[0]["result_json"] else None


def run_totals(run_id: int | None = None) -> dict:
    where, args = ("WHERE run_id=?", (run_id,)) if run_id else ("", ())
    r = q(f"""SELECT COALESCE(SUM(tokens_in),0) ti, COALESCE(SUM(tokens_out),0) tout,
              COALESCE(SUM(cache_read),0) cr, COALESCE(SUM(cost_usd),0) cost, COALESCE(SUM(duration_s),0) dur,
              COUNT(*) n FROM steps {where}""", args)[0]
    return r


def today_llm_calls() -> int:
    return q("SELECT COUNT(*) n FROM steps WHERE kind='llm' AND created_at>?", (time.time() - 86400,))[0]["n"]


def today_runs() -> int:
    return q("SELECT COUNT(*) n FROM runs WHERE created_at>?", (time.time() - 86400,))[0]["n"]


def today_cost() -> float:
    start = time.time() - 86400
    return q("SELECT COALESCE(SUM(cost_usd),0) c FROM steps WHERE created_at>?", (start,))[0]["c"]


# ---- drafts ----
def latest_draft() -> dict | None:
    r = q("SELECT * FROM drafts ORDER BY version DESC LIMIT 1")
    return r[0] if r else None


def approved_draft() -> dict | None:
    r = q("SELECT * FROM drafts WHERE status='approved' ORDER BY version DESC LIMIT 1")
    return r[0] if r else None


def save_draft(draft: dict, checks: dict, request: str) -> dict:
    prev = latest_draft()
    version = (prev["version"] + 1) if prev else 1
    # 수정 시 기존 승인 초기화
    x("UPDATE drafts SET status='superseded' WHERE status IN ('draft','approved')")
    did = x("INSERT INTO drafts(version,json,checks_json,status,request,created_at) VALUES(?,?,?,?,?,?)",
            (version, json.dumps(draft, ensure_ascii=False), json.dumps(checks, ensure_ascii=False), "draft",
             request, time.time()))
    return {"id": did, "version": version}


def approve_draft(draft_id: int) -> bool:
    d = latest_draft()
    if not d or d["id"] != draft_id:
        return False  # 최신 버전만 승인 가능
    x("UPDATE drafts SET status='approved', approved_at=? WHERE id=?", (time.time(), draft_id))
    return True
