"""종목 순위 판정: 연결본부 후보 + 교차검토 + 검증 신뢰도 → 종목 점수(0~100).

종목 점수 = score.score_one(config/scoring.json → stock.criteria)
  - trust(근거 신뢰도) = 통과(pass) 근거들의 신뢰도 평균 / 10  (자동 계산, 팀 입력 무시)
  - 같은 종목을 여러 팀이 올리면 점수 평균 + 근거 합집합
  - LNK-6 판정(연결 타당성): 기각·재검토요청 → 제외 / 수정 → adjusted_scores 덮어쓰기
  - LNK-7 선별(기업 자체 위험): 제외 → 제외 / 누락 → 제외 / risk = risk_score (팀 입력 대체)
  - 연상 테마로만 연결된 종목: impact ≤ 테마 개연성(plausibility) 최댓값 (ANA-3)
제외 조건: 독립 출처 < min_sources, 선별 제외·누락, knockout 항목, 총점 < conditional
결과: 04_종목연결/<날짜>/종목순위.json

사용: python tools/rank.py [--date D]
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tools.common import load_json, now_kst, root, save_json, stage_dir, utf8_console
from tools.score import score_one

TEAM_FIELDS = ["impact", "biz_link", "recognition", "timing", "market", "risk"]


def rank(date=None) -> dict:
    cfg = load_json(root() / "config" / "scoring.json")["stock"]
    ver = load_json(stage_dir("verify", date) / "검증종합.json", {"items": []})
    passed = {i["item_id"]: i for i in ver["items"] if i.get("action") == "pass"}

    grouped: dict[str, dict] = {}
    for p in sorted(stage_dir("link", date).glob("LNK-[1-5].json")):
        d = load_json(p) or {}
        team = d.get("meta", {}).get("team", p.stem)
        for c in d.get("candidates", []):
            g = grouped.setdefault(c["ticker"], {
                "ticker": c["ticker"], "name": c["name"], "market": c["market"], "teams": [],
                "item_ids": [], "theme_ids": [], "link_types": [], "rationales": [], "risks": [],
                "invalidation": [], "_scores": []})
            g["teams"].append(team)
            g["_scores"].append(c["scores"])
            for k_src, k_dst in (("item_ids", "item_ids"), ("theme_ids", "theme_ids"), ("risks", "risks")):
                g[k_dst] += [x for x in c.get(k_src, []) if x not in g[k_dst]]
            g["link_types"].append(c["link_type"])
            g["rationales"].append(f"[{team}] {c['rationale']}")
            g["invalidation"].append(c.get("invalidation", ""))

    reviews = {r["ticker"]: r for r in
               (load_json(stage_dir("link", date) / "LNK-6.json", {}) or {}).get("reviews", [])}
    screens = {s["ticker"]: s for s in
               (load_json(stage_dir("link", date) / "LNK-7.json", {}) or {}).get("screens", [])}
    themes = {th["theme_id"]: th for th in
              (load_json(stage_dir("analyze", date) / "ANA-3.json", {}) or {}).get("themes", [])}

    ranked, excluded = [], []
    for t, g in grouped.items():
        scores = {f: round(sum(s[f] for s in g["_scores"]) / len(g["_scores"]), 2) for f in TEAM_FIELDS}
        valid = [i for i in g["item_ids"] if i in passed]
        urls = {passed[i].get("url") or i for i in valid}
        rv = reviews.get(t)
        g.pop("_scores")
        if rv and rv["verdict"] in ("기각", "재검토요청"):
            excluded.append({"ticker": t, "name": g["name"], "reason": f"교차검토 {rv['verdict']}: {rv['comment']}"})
            continue
        if rv and rv["verdict"] == "수정":
            scores.update({k: v for k, v in rv.get("adjusted_scores", {}).items() if k in TEAM_FIELDS})
        sc = screens.get(t)
        if sc is None:
            excluded.append({"ticker": t, "name": g["name"], "reason": "정밀 선별 누락 (LNK-7 판정 없음)"})
            continue
        if sc["verdict"] == "제외":
            why = "; ".join(f"{f['id']} {f['note']}" for f in sc.get("flags", [])) or sc.get("comment", "")
            excluded.append({"ticker": t, "name": g["name"], "reason": f"정밀 선별 제외: {why}"})
            continue
        scores["risk"] = sc["risk_score"]
        linked = [themes[x] for x in g["theme_ids"] if x in themes]
        basis = "연상" if linked and all(x.get("kind") == "연상" for x in linked) else "직접"
        if basis == "연상":
            cap = max(x.get("plausibility", 0) for x in linked)
            scores["impact"] = min(scores["impact"], cap)
        if len(urls) < cfg["min_sources"]:
            excluded.append({"ticker": t, "name": g["name"],
                             "reason": f"검증 통과 출처 {len(urls)}건 < {cfg['min_sources']}건"})
            continue
        scores["trust"] = round(sum(passed[i]["trust"] for i in valid) / len(valid) / 10, 2)
        res = score_one(cfg["criteria"], scores, cfg["bands"])
        row = {**g, "valid_item_ids": valid, "scores": scores, **res,
               "basis": basis, "chains": [" → ".join(x.get("chain", [])) for x in linked if x.get("kind") == "연상"],
               "screen": {"verdict": sc["verdict"], "flags": sc.get("flags", []), "comment": sc.get("comment", "")},
               "review": rv["comment"] if rv else ""}
        if res["knocked_out"]:
            excluded.append({"ticker": t, "name": g["name"], "reason": f"knockout: {', '.join(res['knockout_items'])}"})
        elif res["verdict"] == "기각":
            excluded.append({"ticker": t, "name": g["name"],
                             "reason": f"총점 {res['total']} < {cfg['bands']['conditional']}"})
        else:
            ranked.append(row)
    ranked.sort(key=lambda r: (-r["total"], -r["scores"]["impact"], -r["scores"]["trust"]))
    adopt = [r for r in ranked if r["verdict"] == "채택"]
    top = adopt[: cfg["top_n"]]
    watch = [r for r in ranked if r not in top][: cfg["watch_n"]]
    res = {"date": date, "generated_at": now_kst().isoformat(timespec="seconds"),
           "criteria": cfg["criteria"], "bands": cfg["bands"],
           "top": [r["ticker"] for r in top], "watch": [r["ticker"] for r in watch],
           "ranked": ranked, "excluded": excluded}
    save_json(stage_dir("link", date) / "종목순위.json", res)
    return res


def main(argv=None) -> int:
    utf8_console()
    ap = argparse.ArgumentParser()
    ap.add_argument("--date")
    a = ap.parse_args(argv)
    res = rank(a.date)
    print(f"순위 산정: 추천 {len(res['top'])} / 관심 {len(res['watch'])} / 제외 {len(res['excluded'])}")
    for i, r in enumerate(res["ranked"], 1):
        mark = "추천" if r["ticker"] in res["top"] else ("관심" if r["ticker"] in res["watch"] else "-")
        print(f"{i:>2}) {r['name']}({r['ticker']}) {r['total']:.1f} {r['verdict']} [{mark}] {r['basis']} 선별 {r['screen']['verdict']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
