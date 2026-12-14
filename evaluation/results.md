# 평가 결과 (실측)

- 실행 시각: 2026-12-14 17:17
- 제공자: gemini · 모델: {"main": "gemini-3.8-flash", "analyst": "gemini-3.8-flash", "synth": "gemini-3.8-flash", "planner": "gemini-3.8-flash", "verifier": "gemini-3.8-flash"}
- 비용: Gemini 무료 등급(결제 계정 없음)이므로 0원으로 기록. 토큰·시간은 실측.
- 전체 모델 호출 13회 · 전체 토큰 입력 44,489 / 출력 9,786 · 비용 $0.000 · 측정 시간 합 1448초

| 시나리오 | 결과 | 모델 호출 | 토큰(입/출) | 비용 | 시간 |
|---|---|---|---|---|---|
| S1 정상 전체 흐름(검색→분석→발제→검증) | 실패 | 7 | 28,367/6,474 | $0.000 | 701.5초 |
| S2 승인 전 PDF 차단 / 승인 후 2종 생성 / 중복 없음 | 통과 | 0 | 0/0 | $0.000 | 0초 |
| S3 요청 범위만 수정 + 승인 초기화 | 통과 | 5 | 14,524/3,302 | $0.000 | 682.1초 |
| S4 중단 후 재개(중복 도구 실행·재분석 없음) | 실패 | 1 | 1,598/10 | $0.000 | 56.8초 |
| S5 검색 도구 실패 시 허위 자료 없음 | 실패 | 0 | 0/0 | $0.000 | 7.6초 |
| S6 비교 실험(지표만 기록, 합격 기준 없음) | 통과 | 0 | 0/0 | $0.000 | 0초 |

## 세부
```json
[
  {
    "scenario": "S1 정상 전체 흐름(검색→분석→발제→검증)",
    "passed": false,
    "detail": {
      "status": "failed",
      "reviews_saved": 3,
      "all_urls_from_search": true,
      "essays_ok": 8,
      "denominator": 8,
      "draft_version": 1,
      "checks": {
        "minutes_total": 180,
        "question_count": 6,
        "issues": [],
        "passed": true,
        "llm_verdict": "PASS",
        "llm_issues": [],
        "rewrites": 0
      }
    },
    "run_id": 1,
    "llm_calls": 7,
    "tokens_in": 28367,
    "tokens_out": 6474,
    "cost_usd": 0.0,
    "duration_s": 701.5
  },
  {
    "scenario": "S2 승인 전 PDF 차단 / 승인 후 2종 생성 / 중복 없음",
    "passed": true,
    "detail": {
      "blocked_before_approval": true,
      "artifacts": [
        [
          "operator",
          3
        ],
        [
          "participant",
          2
        ]
      ]
    },
    "run_id": null,
    "llm_calls": 0,
    "tokens_in": 0,
    "tokens_out": 0,
    "cost_usd": 0,
    "duration_s": 0
  },
  {
    "scenario": "S3 요청 범위만 수정 + 승인 초기화",
    "passed": true,
    "detail": {
      "changed_questions": [
        "Q2"
      ],
      "approved_after_edit": false
    },
    "run_id": 2,
    "llm_calls": 5,
    "tokens_in": 14524,
    "tokens_out": 3302,
    "cost_usd": 0.0,
    "duration_s": 682.1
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
    "llm_calls": 1,
    "tokens_in": 1598,
    "tokens_out": 10,
    "cost_usd": 0.0,
    "duration_s": 56.8
  },
  {
    "scenario": "S5 검색 도구 실패 시 허위 자료 없음",
    "passed": false,
    "detail": {
      "status": "partial",
      "tool_errors": 0,
      "no_fabricated_urls": true,
      "final_text": "Gemini 무료 사용 한도를 초과해 실행을 멈췄습니다. 유료 전환은 하지 않습니다. 잠시 후(분당 한도) 또는 내일(일일 한도) 다시 시도하세요."
    },
    "run_id": 4,
    "llm_calls": 0,
    "tokens_in": 0,
    "tokens_out": 0,
    "cost_usd": 0.0,
    "duration_s": 7.6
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
        "evidence_valid_ratio": 0.83,
        "minutes_total": 180
      },
      "pipeline_v1": {
        "questions": 6,
        "avg_chars": 41.2,
        "multi_question_items": 0,
        "jargon_hits": 0,
        "evidence_valid_ratio": 1.0,
        "minutes_total": 180
      },
      "baseline_seconds": null,
      "baseline_source": "1차 실측 파일 재사용(호출 절약)"
    },
    "run_id": 5,
    "llm_calls": 0,
    "tokens_in": 0,
    "tokens_out": 0,
    "cost_usd": 0,
    "duration_s": 0
  }
]
```