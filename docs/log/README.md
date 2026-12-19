# 로그 규격

| 항목 | 내용 |
|---|---|
| 문서 ID | `L-00` |
| 상태 | 시행 |
| 대상 독자 | 전 에이전트, 전략기획실 |
| 정본 범위 | 로그 위치, 레코드 필드, 이벤트 종류, 기록 시점 |
| 관련 문서 | 도구 `tools/log.py`, 지표 `tools/metrics.py`, [전략기획실](../corp/teams/16_전략기획실.md) |
| 최종 수정일 | 2026-12-19 |

## 한눈에 보기

1) **3단 기록**: 한 번 기록하면 전체·팀별·에이전트별 파일에 동시 저장
2) **방법**: `python tools/log.py --agent <ID> --event <종류> --msg "<내용>"` 로만 기록 (직접 편집 금지)
3) **용도**: 전략기획실 평가, 장애 추적, 일일 지표 산출

## 1. 위치

```text
docs/log/
├─ all/<날짜>.jsonl                 전체
├─ team/<팀ID>/<날짜>.jsonl          팀별 (CEO, SYSTEM 포함)
├─ agent/<에이전트ID>/<날짜>.jsonl   에이전트별 (main 포함)
└─ metrics/<날짜>.json              일일 지표 (tools/metrics.py)
```

## 2. 레코드 필드

| 필드 | 설명 | 예 |
|---|---|---|
| `ts` | 기록 시각 (KST) | `2026-12-21T07:12:30+09:00` |
| `date`, `run_id` | 실행 일자, 실행 ID | `2026-12-21` |
| `level` | info / warn / error | `info` |
| `team`, `agent` | 팀 ID, 에이전트 ID (자동 매핑) | `COL-4`, `col-industry` |
| `event` | 이벤트 종류 | `done` |
| `msg` | 한 줄 내용 | `수집 14건, 출처 12곳` |
| `metrics` | 수치 객체 | `{"items": 14, "sources": 12}` |
| `refs` | 관련 파일·티켓 | `["TKT-003"]` |

## 3. 이벤트

| 이벤트 | 기록 주체 | 시점 |
|---|---|---|
| `start` | 각 에이전트 | 작업 시작 |
| `done` | 각 에이전트 | 작업 완료 (metrics 필수) |
| `ticket` | 발신·수신 팀 | 티켓 발행·처리 |
| `decision` | 메인 | 판정식 결정 |
| `gate` | 메인 | 게이트 상태 변경 |
| `dispatch` | 훅 (자동) | 서브에이전트 배차 완료 |
| `warn`, `error` | 전원 | 실패·차단·지연 |
| `metric` | 도구 | 지표 집계 |

## 4. done 이벤트 필수 지표

| 조직 | metrics 키 |
|---|---|
| 수집본부 | `items`, `sources`, `primary_ratio`, `secondary_items` |
| 검증본부 | `verdicts`, `avg_score`, `flags`, `requests` |
| 분석본부 | `themes`, `covered_items` |
| 연결본부 | `candidates`, `themes_used` |
| 편집실 | `top`, `watch`, `links` |
| 총무부 | `score`, `fails` |
| 전략기획실 | `agents_scored`, `proposals` |

## 변경 이력

| 버전 | 일자 | 내용 |
|---|---|---|
| 1.0 | 2026-12-19 | 최초 작성 |
