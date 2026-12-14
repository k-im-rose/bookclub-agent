#!/usr/bin/env bash
# 공개 반출 전 간단 검사 (가상 데이터 데모용)
cd "$(dirname "$0")/.." || exit 1
fail=0
if git rev-parse --git-dir >/dev/null 2>&1; then
  tracked=$(git ls-files)
  echo "$tracked" | grep -vE '^docs/samples/sample_(operator|participant)_virtual_data\.pdf$' | grep -E '(\.pdf$|발제문 예시|\.db$|secrets\.toml$|\.env)' && { echo "FAIL: 공개 금지 파일 추적 중"; fail=1; }
fi
grep -rnE '(sk-ant-[A-Za-z0-9_-]{20,}|AIza[0-9A-Za-z_-]{30,})' --include='*.py' --include='*.md' --include='*.toml' --include='*.txt' --include='*.json' --include='*.log' . \
  --exclude-dir=.venv --exclude-dir=.git && { echo "FAIL: API 키 형태 문자열"; fail=1; }
for f in data/demo_essays/*.txt; do head -1 "$f" | grep -q '가상 독후감' || { echo "FAIL: 가상 표시 없음 $f"; fail=1; }; done
[ $fail -eq 0 ] && echo "PASS" || exit 1
