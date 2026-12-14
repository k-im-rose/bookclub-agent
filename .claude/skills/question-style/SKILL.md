---
name: question-style
description: 독서모임 발제 질문의 '쉬운 질문, 깊은 생각' 규칙을 적용하거나 발제 프롬프트·검증 규칙(bookclub/agents.py, bookclub/tools.py의 check_question)을 수정할 때 사용한다. 일반 코드 작업에는 쓰지 않는다.
---
# 발제 질문 규칙

규칙 원문은 런타임과 공유하는 단일 파일 `bookclub/prompts/question_style.md`에 있다. 먼저 그 파일을 읽는다.

수정 절차
1. 규칙을 바꾸면 `question_style.md`만 고친다(복제 금지).
2. 코드로 검사 가능한 규칙(물음표 수, 길이, 용어, 다른 책 전제, 참여자 식별자)은 `tools.check_question`에도 반영하고 `tests/test_core.py::test_question_rules`에 사례를 추가한다.
3. `pytest -q tests` 통과 후, 필요하면 `scripts/eval.py`의 S6 지표로 전후를 비교한다(유료 API이므로 운영자 확인).
