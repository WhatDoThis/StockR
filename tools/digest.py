"""요약 조회기: 큰 원자료를 에이전트가 읽기 좋은 한 줄 목록으로 압축 (토큰 절약).

사용:
  python tools/digest.py raw --team COL-1 [--grep 반도체|금리] [--limit 80]
  python tools/digest.py market
  python tools/digest.py verified [--action pass]
  python tools/digest.py themes
  python tools/digest.py ranked
  python tools/digest.py tickets [--status open]
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tools.common import comms_dir, load_json, stage_dir, utf8_console


def raw(a):
    d = load_json(stage_dir("collect", a.date) / "raw" / f"{a.team}.json", {"items": []})
    pat = re.compile(a.grep) if a.grep else None
    n = 0
    for it in reversed(d["items"]):
        if pat and not (pat.search(it["title"]) or pat.search(it.get("summary", ""))):
            continue
        print(f"{it.get('raw_id', '-')} | [{it.get('source_grade', 'B')}] {it['published_at'][5:16]} | {it['feed_name']} | {it['title'][:90]}")
        n += 1
        if n >= a.limit:
            break
    print(f"-- {a.team}: 전체 {d.get('count', len(d['items']))}건 중 {n}건 표시 (상세: raw/{a.team}.json 의 raw_id)")


def market(a):
    d = load_json(stage_dir("collect", a.date) / "raw" / "market.json", {"quotes": []})
    for q in d["quotes"]:
        chg = "-" if q["chg_pct"] is None else f"{q['chg_pct']:+.2f}%"
        last = "-" if q["last"] is None else f"{q['last']:.2f}"
        print(f"{q['name']:<14} {last:>12} {chg:>8} {('오류 ' + q['error'][:40]) if q['error'] else ''}")


def verified(a):
    d = load_json(stage_dir("verify", a.date) / "검증종합.json", {"items": [], "summary": {}})
    for it in d["items"]:
        if a.action and it["action"] != a.action:
            continue
        print(f"{it['item_id']} | {it['trust']} | {it['action']} | {it['category']} | {it['title'][:80]}")
    print(f"-- 요약: {d.get('summary')}")


def themes(a):
    for p in sorted(stage_dir("analyze", a.date).glob("ANA-*.json")):
        d = load_json(p)
        for t in d.get("themes", []):
            kind = t.get("kind", "직접")
            extra = f" | 개연성 {t.get('plausibility')} | {' → '.join(t.get('chain', []))}" if kind == "연상" else ""
            print(f"{p.stem} | {t['theme_id']} | [{kind}] {t['name']} | {t['direction']}{t['strength']} | "
                  f"{t['horizon']} | {','.join(t['industries'])} | 근거 {len(t['item_ids'])}건{extra}")


def trend(a):
    d = load_json(stage_dir("collect", a.date) / "raw" / "trend.json", {"entries": {}})
    rows = sorted(d["entries"].items(), key=lambda kv: -kv[1]["today"])
    for pid, e in rows:
        if e["today"]:
            mark = {True: "대두", False: "-", None: "기준없음"}[e["rising"]]
            print(f"{pid} | {e['issue']} | 오늘 {e['today']}건 | 직전평균 {e['prior_avg']} | {mark} | 예 {', '.join(e['samples'][:3])}")
    print(f"-- 비교 기간 {d.get('history_days', 0)}일 (상세: raw/trend.json, 경로·대표주: config/theme_playbook.json)")


def ranked(a):
    d = load_json(stage_dir("link", a.date) / "종목순위.json", {"ranked": [], "excluded": []})
    for i, r in enumerate(d["ranked"], 1):
        print(f"{i:>2}) {r['name']}({r['ticker']}) {r['total']} {r['verdict']} | {r.get('basis', '직접')} | "
              f"선별 {r.get('screen', {}).get('verdict', '-')} | 팀 {','.join(r['teams'])} | 근거 {len(r['valid_item_ids'])}건")
    for e in d["excluded"]:
        print(f" x {e['name']}({e['ticker']}): {e['reason']}")


def tickets(a):
    for p in sorted((comms_dir(a.date) / "tickets").glob("TKT-*.json")):
        t = load_json(p)
        if a.status and t["status"] != a.status:
            continue
        print(f"{t['id']} | {t['status']} | {t['from_team']}→{t['to_team']} | {t['type']} | "
              f"r{t['round']} | {len(t['item_ids'])}건 | {t['request'][:80]}")


def main(argv=None) -> int:
    utf8_console()
    ap = argparse.ArgumentParser()
    ap.add_argument("what", choices=["raw", "market", "verified", "themes", "trend", "ranked", "tickets"])
    ap.add_argument("--date")
    ap.add_argument("--team")
    ap.add_argument("--grep")
    ap.add_argument("--limit", type=int, default=80)
    ap.add_argument("--action")
    ap.add_argument("--status")
    a = ap.parse_args(argv)
    if a.what == "raw" and not a.team:
        print("--team 필요", file=sys.stderr)
        return 2
    globals()[a.what](a)
    return 0


if __name__ == "__main__":
    sys.exit(main())
