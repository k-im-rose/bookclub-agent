# 독서모임 에이전트 — Claude Code 작업 지침

- 기준 문서: `bookclub-PRD.md`(장기 요구사항, 수정 금지) · 오늘 범위: `docs/02_MVP_계획.md` · 장기 설계: `docs/01_기술설계안.md`
- 실행: `.venv/bin/streamlit run app.py` / 테스트: `.venv/bin/python -m pytest -q tests` / 평가(유료 API): `.venv/bin/python scripts/eval.py`
- 런타임 에이전트 코드는 `bookclub/`(서비스 안에서 동작). `.claude/`는 개발용 하네스로, 서비스에 포함되지 않는다.
- 발제 규칙의 단일 출처: `bookclub/prompts/question_style.md` (스킬 `question-style`이 참조)

## 금지
- `발제문 예시/` PDF, 실제 참여자 이름·독후감, API 키를 커밋하지 않는다. 커밋 전 `privacy-guard` 에이전트 또는 `scripts/privacy_scan.sh` 실행.
- 실측하지 않은 평가 수치를 문서에 쓰지 않는다.
- 유료 결제·외부 서비스 생성·공개 푸시·배포는 운영자 확인 후에만.

## 변경 이력
- 2026-12-14: MVP 구현(Streamlit + SQLite + Claude Messages API 직접 루프)
