"""모델 호출 래퍼 (Gemini 무료 / Claude 전환 가능).

모든 호출의 토큰·시간을 steps에 기록한다. 에이전트 코드는 아래 공통 응답 형태만 사용한다.
  resp.content: [Block(type="text", text) | Block(type="tool_use", id, name, input)]
  resp.stop_reason: "tool_use" | "end_turn" | "max_tokens" | "refusal"
  resp.parsed_output: output_format(Pydantic) 지정 시 검증된 객체
  resp.extra: assistant 메시지에 함께 저장할 값(Gemini 원본 parts: thought signature 보존용)
PROVIDER 환경변수: gemini(기본) | anthropic
"""
import json
import re
import threading
import time
import uuid
from types import SimpleNamespace

from . import config, db


class BudgetExceeded(Exception):
    pass


class QuotaExceeded(BudgetExceeded):
    """무료 한도 초과: 유료 전환 없이 실행을 멈춘다."""


def check_budget(run_id: int | None):
    if db.today_llm_calls() >= config.DAILY_LLM_CALL_LIMIT:
        raise QuotaExceeded(f"오늘 모델 호출 한도({config.DAILY_LLM_CALL_LIMIT}회)에 도달해 실행을 멈췄습니다. "
                            "무료 한도 보호를 위한 제한이며 내일 다시 사용할 수 있습니다.")
    if config.PROVIDER == "anthropic":
        if db.today_cost() >= config.DAILY_BUDGET_USD:
            raise BudgetExceeded(f"오늘 비용 한도(${config.DAILY_BUDGET_USD:.2f})에 도달했습니다.")
        if run_id and db.run_totals(run_id)["cost"] >= config.RUN_BUDGET_USD:
            raise BudgetExceeded(f"이번 실행 비용 한도(${config.RUN_BUDGET_USD:.2f})에 도달했습니다.")


# ------------------------------------------------------------------ 호출 간격 제한 (무료 RPM 보호)
_lock = threading.Lock()
_last = [0.0]


def _throttle():
    gap = 60.0 / max(config.RPM_LIMIT, 1)
    with _lock:
        wait = _last[0] + gap - time.time()
        if wait > 0:
            time.sleep(wait)
        _last[0] = time.time()


def call(role: str, *, system, messages, run_id=None, purpose="", input_summary="", tools=None,
         output_format=None, max_tokens=None):
    check_budget(run_id)
    model = config.MODELS[role]
    max_tokens = max_tokens or config.MAX_OUTPUT[role]
    t0 = time.time()
    try:
        fn = _gemini if config.PROVIDER == "gemini" else _anthropic
        resp = fn(model, role, system, messages, tools, output_format, max_tokens)
    except Exception as e:
        db.log_step(run_id, "llm", role, model, purpose, input_summary, status="error", error=str(e),
                    duration=time.time() - t0)
        raise
    dur = time.time() - t0
    cost = config.cost_usd(model, resp.usage)
    out = "".join(b.text for b in resp.content if b.type == "text")[:300]
    names = [b.name for b in resp.content if b.type == "tool_use"]
    if names:
        out = f"도구 호출: {', '.join(names)} | {out}"
    db.log_step(run_id, "llm", role, model, purpose, input_summary, out, status=resp.stop_reason,
                usage=resp.usage, cost=cost, duration=dur)
    if resp.stop_reason == "refusal":
        raise RuntimeError("모델이 응답을 거절했습니다(안전 필터).")
    return resp


# ------------------------------------------------------------------ Gemini
_gclient = None


def _gem():
    global _gclient
    if _gclient is None:
        from google import genai
        _gclient = genai.Client(api_key=config.gemini_key())
    return _gclient


def _to_contents(messages):
    from google.genai import types
    names, contents = {}, []
    for m in messages:
        if m["role"] == "assistant":
            for b in m["content"]:
                if b.get("type") == "tool_use":
                    names[b["id"]] = (b["name"], b.get("gemini_id"))
            if m.get("gemini_parts"):  # 원본 그대로 재전송 (thought signature 포함)
                contents.append(types.Content.model_validate_json(
                    json.dumps({"role": "model", "parts": m["gemini_parts"]})))
            else:
                contents.append(types.Content(role="model", parts=[
                    types.Part(text=b["text"]) for b in m["content"] if b.get("type") == "text" and b.get("text")]))
        elif isinstance(m["content"], str):
            contents.append(types.Content(role="user", parts=[types.Part(text=m["content"])]))
        else:
            parts = []
            for b in m["content"]:
                if b.get("type") == "tool_result":
                    name, gid = names.get(b["tool_use_id"], ("unknown", None))
                    parts.append(types.Part(function_response=types.FunctionResponse(
                        id=gid, name=name, response={"result": b["content"]})))
                elif b.get("type") == "text":
                    parts.append(types.Part(text=b["text"]))
            contents.append(types.Content(role="user", parts=parts))
    return contents


def _gemini(model, role, system, messages, tools, output_format, max_tokens):
    from google.genai import errors, types
    cfg = dict(system_instruction=system, max_output_tokens=max_tokens)
    if model.startswith("gemini-3"):
        cfg["thinking_config"] = types.ThinkingConfig(thinking_level=config.EFFORT[role])
    if tools:
        cfg["tools"] = [types.Tool(function_declarations=[
            types.FunctionDeclaration(name=t["name"], description=t["description"],
                                      parameters_json_schema=t["input_schema"]) for t in tools])]
        cfg["automatic_function_calling"] = types.AutomaticFunctionCallingConfig(disable=True)
    if output_format is not None:
        cfg["response_mime_type"] = "application/json"
        cfg["response_schema"] = output_format
    contents = _to_contents(messages)
    for attempt in range(config.LLM_RETRIES + 1):
        _throttle()
        try:
            r = _gem().models.generate_content(model=model, contents=contents,
                                               config=types.GenerateContentConfig(**cfg))
            break
        except errors.ClientError as e:
            if getattr(e, "code", None) != 429:
                raise
            msg = str(e)
            if "PerDay" in msg or attempt == config.LLM_RETRIES:
                raise QuotaExceeded("Gemini 무료 사용 한도를 초과해 실행을 멈췄습니다. 유료 전환은 하지 않습니다. "
                                    "잠시 후(분당 한도) 또는 내일(일일 한도) 다시 시도하세요.") from e
            m = re.search(r"retryDelay['\"]?:\s*['\"]?(\d+)", msg)
            time.sleep(min(int(m.group(1)) + 1 if m else 20, 60))
        except errors.ServerError:
            if attempt == config.LLM_RETRIES:
                raise
            time.sleep(5)
    cand = r.candidates[0] if r.candidates else None
    parts = (cand.content.parts if cand and cand.content and cand.content.parts else []) or []
    blocks = []
    for p in parts:
        if p.function_call:
            fc = p.function_call
            blocks.append(SimpleNamespace(type="tool_use", id=f"tu_{uuid.uuid4().hex[:12]}", gemini_id=fc.id,
                                          name=fc.name, input=dict(fc.args or {})))
        elif p.text and not p.thought:
            blocks.append(SimpleNamespace(type="text", text=p.text))
    fr = str(getattr(cand, "finish_reason", "") or "")
    if any(b.type == "tool_use" for b in blocks):
        stop = "tool_use"
    elif "MAX_TOKENS" in fr:
        stop = "max_tokens"
    elif any(k in fr for k in ("SAFETY", "PROHIBITED", "BLOCKLIST")) or (cand is None):
        stop = "refusal"
    else:
        stop = "end_turn"
    u = r.usage_metadata
    usage = SimpleNamespace(input_tokens=getattr(u, "prompt_token_count", 0) or 0,
                            output_tokens=(getattr(u, "candidates_token_count", 0) or 0)
                            + (getattr(u, "thoughts_token_count", 0) or 0),
                            cache_read_input_tokens=getattr(u, "cached_content_token_count", 0) or 0,
                            cache_creation_input_tokens=0)
    parsed = None
    if output_format is not None:
        if stop == "max_tokens":
            raise RuntimeError(f"출력 토큰 한도({max_tokens})에 걸려 구조화 출력이 잘렸습니다.")
        parsed = r.parsed if isinstance(r.parsed, output_format) else output_format.model_validate_json(r.text)
    extra = {"gemini_parts": [p.model_dump(mode="json", exclude_none=True) for p in parts]}
    return SimpleNamespace(content=blocks, stop_reason=stop, usage=usage, parsed_output=parsed, extra=extra)


# ------------------------------------------------------------------ Claude (추후 운영용으로 전환 시)
_aclient = None


def _anthropic(model, role, system, messages, tools, output_format, max_tokens):
    import anthropic
    global _aclient
    if _aclient is None:
        _aclient = anthropic.Anthropic(api_key=config.anthropic_key())
    msgs = [{"role": m["role"], "content": m["content"]} for m in messages]  # gemini_parts 제거
    kwargs = dict(model=model, max_tokens=max_tokens, system=system, messages=msgs,
                  output_config={"effort": config.EFFORT[role]})
    if tools:
        kwargs["tools"] = tools
    if output_format is not None:
        r = _aclient.messages.parse(output_format=output_format, **kwargs)
    else:
        r = _aclient.messages.create(**kwargs)
    return SimpleNamespace(content=r.content, stop_reason=r.stop_reason, usage=r.usage,
                           parsed_output=getattr(r, "parsed_output", None), extra={})
