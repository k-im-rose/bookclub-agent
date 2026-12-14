"""설정: 모델·가격·한도. 환경변수(또는 Streamlit secrets)로 바꿀 수 있다."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _get(name: str, default: str | None = None) -> str | None:
    val = os.environ.get(name)
    if val:
        return val
    try:  # Streamlit Cloud secrets
        import streamlit as st

        if name in st.secrets:
            return str(st.secrets[name])
    except Exception:
        pass
    return default


def anthropic_key() -> str | None:
    return _get("ANTHROPIC_API_KEY")


def kakao_key() -> str | None:
    return _get("KAKAO_REST_API_KEY")


def access_code() -> str | None:
    return _get("ACCESS_CODE")


def gemini_key() -> str | None:
    return _get("GEMINI_API_KEY")


# 모델 제공자: gemini(오늘 MVP, 무료 등급) | anthropic(추후 운영용)
PROVIDER = _get("PROVIDER", "gemini")
_DEFAULT = {
    "gemini": dict.fromkeys(["main", "analyst", "synth", "planner", "verifier"], "gemini-3.8-flash"),
    "anthropic": {"main": "claude-sonnet-5-5", "analyst": "claude-haiku-5-5", "synth": "claude-sonnet-5-5",
                  "planner": "claude-opus-5-5", "verifier": "claude-sonnet-5-5"},
}[PROVIDER]
# 역할별 모델 (환경변수 MODEL_<ROLE> 또는 MODEL_ALL로 교체 가능)
MODELS = {r: _get(f"MODEL_{r.upper()}", _get("MODEL_ALL", m)) for r, m in _DEFAULT.items()}
# Gemini: thinking_level / Claude: effort
EFFORT = {r: _get(f"EFFORT_{r.upper()}", "medium" if r == "planner" else "low")
          for r in ("main", "analyst", "synth", "planner", "verifier")}
# 역할별 최대 출력 토큰 (Gemini는 사고 토큰 포함)
MAX_OUTPUT = {"main": 4096, "analyst": 8192, "synth": 6144, "planner": 16000, "verifier": 4096}

# 무료 한도 보호
RPM_LIMIT = int(_get("RPM_LIMIT", "8"))                      # 분당 호출 상한(호출 간격 = 60/RPM 초)
LLM_RETRIES = int(_get("LLM_RETRIES", "1"))                  # 429·5xx 재시도 횟수
DAILY_LLM_CALL_LIMIT = int(_get("DAILY_LLM_CALL_LIMIT", "20"))
DAILY_RUN_LIMIT = int(_get("DAILY_RUN_LIMIT", "15"))         # 하루 에이전트 실행 횟수(공개 데모 보호)
ANALYST_BATCH = int(_get("ANALYST_BATCH", "8"))              # 독후감 분석 1회 호출당 편수

# 가격 ($ / 1M 토큰): input, output, cache_read, cache_write (2026-11 공개 가격표 기준, 캐시 단가는 근사)
PRICES = {
    "claude-opus-5-5": (4.0, 20.0, 0.20, 5.0),
    "claude-sonnet-5-5": (2.0, 10.0, 0.10, 2.5),
    "claude-haiku-5-5": (0.10, 0.50, 0.01, 0.125),
    "claude-opus-5": (5.0, 25.0, 0.50, 6.25),
    "claude-sonnet-5": (2.0, 10.0, 0.20, 2.5),
}
# Gemini 무료 등급: 결제 계정 없는 프로젝트에서 무료 → 0원 기록

# 실행 한도
MAX_ITERATIONS = int(_get("MAX_ITERATIONS", "14"))
RUN_BUDGET_USD = float(_get("RUN_BUDGET_USD", "0.80"))
DAILY_BUDGET_USD = float(_get("DAILY_BUDGET_USD", "3.0"))
MEETING_MINUTES = 180

DB_PATH = Path(_get("DB_PATH", str(ROOT / "data" / "app.db")))
ARTIFACT_DIR = Path(_get("ARTIFACT_DIR", str(ROOT / "data" / "artifacts")))
FONT_DIR = ROOT / "assets" / "fonts"
PROMPT_DIR = ROOT / "bookclub" / "prompts"
DEMO_ESSAY_DIR = ROOT / "data" / "demo_essays"


def cost_usd(model: str, usage) -> float:
    if model.startswith("gemini"):
        return 0.0
    p = PRICES.get(model, PRICES["claude-opus-5-5"])
    it = getattr(usage, "input_tokens", 0) or 0
    ot = getattr(usage, "output_tokens", 0) or 0
    cr = getattr(usage, "cache_read_input_tokens", 0) or 0
    cw = getattr(usage, "cache_creation_input_tokens", 0) or 0
    return (it * p[0] + ot * p[1] + cr * p[2] + cw * p[3]) / 1_000_000
