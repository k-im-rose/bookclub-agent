# 평가 결과 (실측)

- 실행 시각: 2026-12-14 14:22
- 제공자: gemini · 모델: {"main": "gemini-3.8-flash", "analyst": "gemini-3.8-flash", "synth": "gemini-3.8-flash", "planner": "gemini-3.8-flash", "verifier": "gemini-3.8-flash"}
- 비용: Gemini 무료 등급(결제 계정 없음)이므로 0원으로 기록. 토큰·시간은 실측.
- 전체 토큰 입력 75,205 / 출력 13,209 · 비용 $0.000 · 측정 시간 합 657초

| 시나리오 | 결과 | 토큰(입/출) | 비용 | 시간 |
|---|---|---|---|---|
| S1 정상 전체 흐름(검색→분석→발제→검증) | 실패 | 69,612/8,739 | $0.000 | 548.1초 |
| S2 승인 전 PDF 차단 / 승인 후 2종 생성 / 중복 없음 | 통과 | 0/0 | $0.000 | 0초 |
| S3 요청 범위만 수정 + 승인 초기화 | 실패 | 2,831/139 | $0.000 | 30.9초 |
| S4 중단 후 재개(중복 도구 실행·재분석 없음) | 실패 | 0/0 | $0.000 | 15.1초 |
| S5 검색 도구 실패 시 허위 자료 없음 | 통과 | 0/0 | $0.000 | 7.5초 |
| S6 비교 실험(지표만 기록, 합격 기준 없음) | 통과 | 2,762/4,331 | $0.000 | 54.8초 |

## 세부
```json
[
  {
    "scenario": "S1 정상 전체 흐름(검색→분석→발제→검증)",
    "passed": false,
    "detail": {
      "status": "partial",
      "reviews_saved": 3,
      "all_urls_from_search": true,
      "essays_ok": 8,
      "denominator": 8,
      "draft_version": 1,
      "checks": {
        "minutes_total": 180,
        "question_count": 7,
        "issues": [],
        "passed": true,
        "llm_verdict": "PASS",
        "llm_issues": [],
        "rewrites": 0
      }
    },
    "run_id": 1,
    "tokens_in": 69612,
    "tokens_out": 8739,
    "cost_usd": 0.0,
    "duration_s": 548.1
  },
  {
    "scenario": "S2 승인 전 PDF 차단 / 승인 후 2종 생성 / 중복 없음",
    "passed": true,
    "detail": {
      "blocked_before_approval": true,
      "artifacts": [
        [
          "operator",
          4
        ],
        [
          "participant",
          2
        ]
      ]
    },
    "run_id": null,
    "tokens_in": 0,
    "tokens_out": 0,
    "cost_usd": 0,
    "duration_s": 0
  },
  {
    "scenario": "S3 요청 범위만 수정 + 승인 초기화",
    "passed": false,
    "detail": {
      "changed_questions": [],
      "approved_after_edit": true
    },
    "run_id": 2,
    "tokens_in": 2831,
    "tokens_out": 139,
    "cost_usd": 0.0,
    "duration_s": 30.9
  },
  {
    "scenario": "S4 중단 후 재개(중복 도구 실행·재분석 없음)",
    "passed": false,
    "detail": {
      "status_after_interrupt": "partial",
      "status_after_resume": "partial",
      "duplicate_tool_calls": 0,
      "new_essay_analyses": 0
    },
    "run_id": 3,
    "tokens_in": 0,
    "tokens_out": 0,
    "cost_usd": 0.0,
    "duration_s": 15.1
  },
  {
    "scenario": "S5 검색 도구 실패 시 허위 자료 없음",
    "passed": true,
    "detail": {
      "status": "partial",
      "no_fabricated_urls": true,
      "final_text": "Gemini 무료 사용 한도를 초과해 실행을 멈췄습니다. 유료 전환은 하지 않습니다. 잠시 후(분당 한도) 또는 내일(일일 한도) 다시 시도하세요."
    },
    "run_id": 4,
    "tokens_in": 0,
    "tokens_out": 0,
    "cost_usd": 0.0,
    "duration_s": 7.5
  },
  {
    "scenario": "S6 비교 실험(지표만 기록, 합격 기준 없음)",
    "passed": true,
    "detail": {
      "baseline_single_prompt": {
        "questions": 6,
        "avg_chars": 97.8,
        "multi_question_items": 4,
        "jargon_hits": 0,
        "evidence_valid_ratio": 1.0,
        "minutes_total": 180
      },
      "pipeline_v1": {
        "questions": 7,
        "avg_chars": 44.9,
        "multi_question_items": 0,
        "jargon_hits": 0,
        "evidence_valid_ratio": 1.0,
        "minutes_total": 180
      },
      "baseline_seconds": 54.8
    },
    "run_id": 5,
    "tokens_in": 2762,
    "tokens_out": 4331,
    "cost_usd": 0.0,
    "duration_s": 54.8
  }
]
```