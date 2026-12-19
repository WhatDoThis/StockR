---
name: harness-review
description: StockR 전략기획실 주간 평가 (매주 토요일 또는 사용자가 /harness-review 입력). 지난 7일 로그·지표·사후검증으로 팀·에이전트·하네스를 평가하고, 개선 제안서를 사용자 결재 대기로 올린다.
---

# 주간 하네스 평가 절차 (메인이 실행)

> 정본: `docs/corp/teams/16_전략기획실.md`. 반영은 사용자 결재 후에만

## 1. 준비

1) 평가 기간 = 오늘 기준 지난 7일, 주차 = `YYYY-Www`
2) 기간 내 실행 일자마다 `python tools/metrics.py --date <D>` (지표 파일 없을 때만)
3) `python tools/log.py --agent main --event start --msg "주간 평가 시작 <주차>"`

## 2. 배차

1) `ga-checklist` (추가: "단계 weekly, 로그·지표·문서 포맷 점검, `python tools/doclint.py docs/main docs/corp`")
2) `sp-evaluator` (추가: 평가 기간, 주차)
3) `sp-architect` (추가: 평가관 보고 파일 경로)
4) `sp-evaluator` 재배차 (추가: "설계관 제안서 교차 검토·서명")

## 3. 결재 준비

1) 제안서 목록: `comms/proposals/` 중 상태 "승인 대기"
2) 메인 의견: 제안마다 `decision-scoring` 스킬로 메인 판정 (반영 / 보류 / 반려)
3) 에이전트 전용 규칙(품질 60 미만): 메인 승인 범위 → 승인 시 `docs/corp/rules/<ID>.md` 저장, `docs/corp/01_에이전트배정현황.md` 3절 갱신
4) 조직·가중치·하네스 변경: 사용자 결재 필요 → 사용자에게 아래 형식으로 요청

```text
[주간 평가 <주차>] 결재 요청 n건
1) <제안 제목>: <핵심 수치> → <변경 요약> (판정 n점, 메인 의견: 반영 권고)
2) …
승인할 제안 번호를 알려 주세요. 승인 전에는 아무것도 바꾸지 않습니다.
```

## 4. 반영 (사용자 승인 후)

1) 제안서의 변경 파일 목록대로 수정
2) `python -m unittest discover -s tests -t .` 전부 통과 확인
3) `python tools/doclint.py docs/main docs/corp` 오류 0
4) 제안서 상태 "승인", 관련 문서 변경 이력 추가
5) `PROGRESS.md` 결정 기록 갱신
