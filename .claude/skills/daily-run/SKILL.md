---
name: daily-run
description: StockR 일일 실행 (매일 07:00 예약 작업 또는 사용자가 /daily-run 입력). 메인(대표이사)이 G0~G6 게이트를 따라 팀을 배차하고 판정식으로 결정해 추천 보고서를 08:00까지 발행한다.
---

# 일일 실행 절차 (메인 전용)

> 메인 = 대표이사. 직접 수집·분석·작성하지 않는다. 할 일 = 도구 실행, 배차, 요약 확인, 판정, 결재.
> 흐름 정본: `docs/main/02_운영흐름.md`, 판정: `python tools/gate.py`

## 0. 배차 메시지 형식

서브에이전트 호출(Agent 도구) 시 `subagent_type` = 에이전트 ID, 프롬프트는 아래 형식:

```text
[배차] 날짜 <D> / 라운드 <N> / 팀 <팀ID>
수집 기간: <window_start> ~ <window_end>
지시: 정의 파일 절차대로 수행
추가: <티켓 ID, 특이사항, 없으면 없음>
보고: agent-protocol 보고 형식 (6줄 이내)
```

- 병렬 배차 = 한 메시지에 Agent 호출 여러 개 (상한 6)
- 응답 없음·실패 → 같은 배차 1회 재시도 → 재실패 시 공백으로 진행, 상황판 메모
- 대체 배차: "Agent type not found" (정의 파일 추가 후 세션 재시작 전) →
  `subagent_type` = `general-purpose`, `model` = 정의 파일의 model, 프롬프트 첫 줄에
  "너는 StockR 에이전트 `<ID>` 다. 먼저 `.claude/agents/<ID>.md` 와 `.claude/skills/agent-protocol/SKILL.md` 를 읽고 그대로 따른다" 추가
- 백그라운드 배차는 단계의 모든 완료 알림을 받은 뒤 다음 단계 진행

## 1. G0 준비·폴링 (07:00, 5분)

1) `python tools/init_day.py` → 날짜 D, 수집 기간 확인
2) `python tools/log.py --agent main --event start --msg "일일 실행 시작"`
3) `python tools/poller.py` → 피드·지표 성공 수 확인 (미달 시 1회 재실행)
   - `python tools/trend.py` → 이슈 대두 지표 (선례 사전 트리거별 보도량, `raw/trend.json`)
4) `python tools/track_performance.py` → 지난 추천 성과
5) 판정: `python tools/gate.py G0 --opt pass=… --opt rework=… --opt partial=… --note "피드 n/18, 지표 n/12"`

## 2. G1 수집 (07:05, 12분)

1) 병렬 배차 6: `col-politics`, `col-macro`, `col-breaking`, `col-industry`, `col-global`, `col-disclosure`
2) `python tools/validate.py 01_수집정보/<D>` → 실패 파일 확인
3) 보고 요약으로 팀별 건수·출처 수 확인 (기준: 팀당 8건 이상)
4) 판정 `gate.py G1` → `rework` 선택 시 미달 팀만 재배차 (1회)

## 3. G2 검증 (07:17, 10분 + 보완 8분)

1) 병렬 배차 3: `ver-source`, `ver-crosscheck`, `ver-counter` (라운드 1)
2) `python tools/merge_verification.py --round 1`
   - 누락 판정 → 해당 검증팀만 재배차
   - 보완 티켓 발행 → `python tools/digest.py tickets --status open`
3) 보완 여부 판정 (`gate.py G2`, note 에 "보완 판단")
   - `rework` = 보완 진행: 티켓 대상 수집팀 병렬 재배차 (추가: 티켓 ID) → 검증 3팀 라운드 2 → `merge_verification.py --round 2`
   - `pass` / `partial` = 보완 생략: 열린 티켓 `python tools/ticket.py close --id … --status expired`
4) 최종 G2 판정 (`gate.py G2`, note "통과 n / 탈락 n")

## 4. G3 분류 (07:35, 5분)

1) 병렬 배차 2: `ana-industry`, `ana-keyword`
2) 배차 1: `ana-impact` (통합 + 연상 테마 추론 → `ANA-3.json`, 추가: "trend 대두 이슈 확인")
3) `python tools/digest.py themes` 로 확정 테마 확인 (연상 테마의 사슬·개연성·출발 항목 점검)
4) `맥락` 티켓이 있으면 시간 여유를 보고 판정 (`gate.py G3`): 보완(수집팀 → ana-impact 재배차) / 진행

## 5. G4 연결 (07:40, 10분)

1) 병렬 배차 5: `lnk-semi-it`, `lnk-battery-energy`, `lnk-bio`, `lnk-finance-consumer`, `lnk-industrial`
2) `python tools/quotes.py` (후보 + 연상 테마 대표주 시세, 테마 동반 상승, 코드 확인 → quotes.json)
   - 이어서 `python tools/pattern.py` (과거 5년 패턴 → 테마·종목 기대 수익률 `pattern.json`, LNK-6·7 과 병렬 가능)
3) 병렬 배차 2 (독립): `lnk-crossreview` (연결 타당성, timing·market·recognition 보정) + `lnk-screen` (기업 자체 위험 정밀 선별 S1~S8)
4) `python tools/rank.py` → `python tools/digest.py ranked` (선별 제외·누락은 자동 제외, risk 는 LNK-7 점수) → `python tools/summary.py` (9절 최종 요약표 `요약표.md`)
5) `재검토`·`재분류` 티켓 → 판정 (`gate.py G4`): 재검토 1회(해당 팀 재배차 → `lnk-crossreview`·`lnk-screen` 해당 종목 → `rank.py`) / 확정
6) 추천 0건도 정상 결과 (관심 종목만 보고)

## 6. G5 보고 결재 (07:50, 7분)

1) 배차: `ed-report`
2) 배차: `ga-checklist` (추가: "단계 report, G5 보고서 점검")
3) `comms/<D>/checks/GA-report.json` 점수 확인
   - 90 미만 또는 R-1·R-5 fail → `ed-report` 재배차(시정 티켓) → `ga-checklist` 재점검 (1회)
4) 판정 `gate.py G5` (점검 점수를 품질 점수에 반영, R-1·R-5 fail 이면 품질 4 이하)

## 7. G6 배포·정리 (07:57, 3분)

1) `python tools/publish.py` (메인 판단으로 제외할 종목: `--exclude <코드…>`, 사유는 G5 note)
   - 이 도구가 보고서 메타 표 `| 발행 |` 칸을 실제 시작·발행 시각, 총무부 점수, G5 판정으로 자동 확정한다 (편집실이 결재 전에 쓴 "점검·결재 대기" 문구 교체). 출력의 "발행 칸:" 줄을 확인하고, "없음"이면 보고서 메타 표를 확인해 시정
   - 휴장일 등 종목순위가 없는 날: `python tools/publish.py --stamp-only`
2) `python tools/init_day.py --finish ok` (실패 종료 시 `--finish fail`)
3) `python tools/metrics.py`
4) `python tools/board.py --gate G6 --status 통과 --note "발행 완료"`
5) `python tools/log.py --agent main --event done --msg "일일 실행 완료" --metrics '{"top":n,"watch":n}'`
6) `PROGRESS.md` "최근 실행" 표에 한 줄 추가 (일자, 결과, 추천 수, 특이)
7) `python tools/autocommit.py --msg "daily: <D> 추천 n"` 를 사용자 확인 없이 실행 (`config/runtime.json` 의 `auto_commit`·`auto_push` 를 따름. 비밀정보·`state/history/` 포함 시 도구가 중단. 실패 종료 시에도 `--msg "daily: <D> 실패 (<게이트>)"` 로 실행. 결과 JSON 의 hash·pushed 를 최종 응답에 기록)
8) 최종 응답 (사용자에게)

```text
[StockR <D>] 발행 완료 (<시각>)
추천: 종목A(82) 종목B(78) …  / 관심 n
핵심 테마: T01 …, T02 …
지난 추천 성과: 적중률 n% / 평균 +n%
보고서: 05_최종보고서/<D>/추천보고서.md
특이: <공백·재작업·지연, 없으면 없음>
※ 투자 참고용 정보이며 투자 권유가 아님
```

## 8. 시간 관리

- 단계 상한 초과 → `gate.py` 의 시간 여유 점수 0~3 으로 반영 (부분 진행 유도)
- 08:00 이후 → 남은 단계는 부분 진행, 보고서 운영 메모에 지연 사유
