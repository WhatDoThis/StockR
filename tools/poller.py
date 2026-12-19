"""폴러: 수집 기간 내 뉴스 RSS + 시장 지표를 병렬 수집 → 01_수집정보/<날짜>/raw/

모델 컨텍스트를 거치지 않는 저비용 1차 수집 (Code Mode 원칙).
수집팀 에이전트는 raw 를 읽고 웹 검색으로 보강·판단만 담당.

출력:
  raw/<COL-n>.json   팀별 뉴스 후보 (제목·링크·요약·발행시각·출처)
  raw/market.json    지수·환율·금리·원자재 최근 10일 종가
  raw/poll_report.json  소스별 성공·실패·건수

사용: python tools/poller.py [--date D] [--offline]
"""
from __future__ import annotations

import argparse
import html
import json
import re
import sys
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tools.common import KST, load_json, now_kst, root, save_json, stage_dir, utf8_console

TAG_RE = re.compile(r"<[^>]+>")


def _text(el, *names):
    for n in names:
        x = el.find(n)
        if x is not None:
            if x.text:
                return x.text.strip()
            if x.get("href"):
                return x.get("href").strip()
    return ""


def _parse_dt(s: str):
    if not s:
        return None
    try:
        dt = parsedate_to_datetime(s)
    except (TypeError, ValueError):
        try:
            dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
        except ValueError:
            return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(KST)


def parse_feed(xml_text: str) -> list[dict]:
    """RSS 2.0 / Atom 공통 파서."""
    root_el = ET.fromstring(xml_text)
    atom = "{http://www.w3.org/2005/Atom}"
    entries = root_el.findall(".//item") or root_el.findall(f".//{atom}entry")
    out = []
    for e in entries:
        title = _text(e, "title", f"{atom}title")
        link = _text(e, "link", f"{atom}link")
        desc = _text(e, "description", f"{atom}summary", f"{atom}content")
        pub = _parse_dt(_text(e, "pubDate", f"{atom}updated", f"{atom}published",
                              "{http://purl.org/dc/elements/1.1/}date"))
        src = _text(e, "source")
        summary = html.unescape(TAG_RE.sub("", html.unescape(desc))).strip()
        out.append({"title": html.unescape(title), "url": link, "summary": summary[:400],
                    "published_at": pub.isoformat(timespec="seconds") if pub else "",
                    "source_name": src})
    return out


def in_window(items, start, end):
    keep = []
    for it in items:
        if not it["published_at"]:
            continue
        dt = datetime.fromisoformat(it["published_at"])
        if start <= dt <= end:
            keep.append(it)
    return keep


def _norm_url(u: str) -> str:
    s = urlsplit(u)
    return urlunsplit((s.scheme, s.netloc.lower(), s.path.rstrip("/"), "", ""))


def _norm_title(t: str) -> str:
    t = re.sub(r"\s+-\s+[^-]+$", "", t)  # " - 매체명" 꼬리 제거
    return re.sub(r"[\W_]+", "", t).lower()


def dedupe(items):
    seen_u, seen_t, out = set(), set(), []
    for it in sorted(items, key=lambda x: x["published_at"]):
        u, t = _norm_url(it["url"]), _norm_title(it["title"])
        if u in seen_u or (t and t in seen_t):
            continue
        seen_u.add(u)
        seen_t.add(t)
        out.append(it)
    return out


def _get(url, ua, timeout):
    req = urllib.request.Request(url, headers={"User-Agent": ua, "Accept": "*/*"})
    with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310 (설정 파일의 고정 URL)
        return r.read().decode(r.headers.get_content_charset() or "utf-8", errors="replace")


def fetch_feed(src, cfg, start, end):
    try:
        items = parse_feed(_get(src["url"], cfg["user_agent"], cfg["timeout_s"]))
        items = in_window(items, start, end)[: cfg["max_items_per_feed"]]
        for it in items:
            it["feed_id"] = src["id"]
            it["feed_name"] = src["name"]
            it["source_grade"] = src.get("grade", "B")  # A = 공공·기업·거래소 1차 출처
        return src, items, None
    except Exception as e:  # noqa: BLE001
        return src, [], f"{type(e).__name__}: {e}"


def quote_rows(res: dict) -> list[tuple[str, float]]:
    """일별 종가 목록. 최신일 종가가 비어 있으면(야후 지연) meta.regularMarketPrice 로 채움."""
    ts = res.get("timestamp") or []
    closes = list(res["indicators"]["quote"][0].get("close") or [])
    meta = res.get("meta") or {}
    tz = timezone(timedelta(seconds=meta.get("gmtoffset", 9 * 3600)))  # 거래소 현지 날짜 기준
    price = meta.get("regularMarketPrice")
    if closes and closes[-1] is None and price is not None:
        closes[-1] = float(price)
    return [(datetime.fromtimestamp(t, tz).strftime("%Y-%m-%d"), c)
            for t, c in zip(ts, closes) if c is not None]


def fetch_quote(sym, cfg):
    m = cfg["market"]
    try:
        url = m["url"].format(symbol=urllib.request.quote(sym["symbol"]))
        data = json.loads(_get(url, cfg["user_agent"], cfg["timeout_s"]))
        res = data["chart"]["result"][0]
        rows = quote_rows(res)
        chg = None
        if len(rows) >= 2:
            chg = round((rows[-1][1] / rows[-2][1] - 1) * 100, 2)
        return {**sym, "closes": rows, "last": rows[-1][1] if rows else None, "chg_pct": chg, "error": None}
    except Exception as e:  # noqa: BLE001
        return {**sym, "closes": [], "last": None, "chg_pct": None, "error": f"{type(e).__name__}: {e}"}


def poll(date=None, offline=False) -> dict:
    cfg = load_json(root() / "config" / "sources.json")
    run = load_json(root() / "state" / "run.json", {}) or {}
    end = datetime.fromisoformat(run["window_end"]) if run.get("window_end") else now_kst()
    start = datetime.fromisoformat(run["window_start"]) if run.get("window_start") else end - timedelta(hours=24)
    out_dir = stage_dir("collect", date) / "raw"
    out_dir.mkdir(parents=True, exist_ok=True)
    feeds = [s for s in cfg["rss"] if s.get("enabled", True)]
    report = {"date": date, "window": [start.isoformat(), end.isoformat()], "feeds": [], "market": []}
    by_team: dict[str, list] = {}
    if not offline:
        with ThreadPoolExecutor(max_workers=8) as ex:
            results = list(ex.map(lambda s: fetch_feed(s, cfg, start, end), feeds))
            quotes = list(ex.map(lambda s: fetch_quote(s, cfg), cfg["market"]["symbols"]))
    else:
        results, quotes = [(s, [], "offline") for s in feeds], []
    for src, items, err in results:
        by_team.setdefault(src["team"], []).extend(items)
        report["feeds"].append({"id": src["id"], "team": src["team"], "count": len(items), "error": err})
    for team, items in by_team.items():
        items = dedupe(items)
        for n, it in enumerate(items, 1):
            it["raw_id"] = f"{team}-R{n:03d}"
        save_json(out_dir / f"{team}.json", {"team": team, "window": report["window"], "count": len(items),
                                             "items": items})
    save_json(out_dir / "market.json", {"generated_at": now_kst().isoformat(timespec="seconds"), "quotes": quotes})
    report["market"] = [{"symbol": q["symbol"], "ok": q["error"] is None} for q in quotes]
    report["summary"] = {
        "feeds_ok": sum(1 for f in report["feeds"] if not f["error"]),
        "feeds_total": len(report["feeds"]),
        "items": {t: len(dedupe(v)) for t, v in by_team.items()},
        "quotes_ok": sum(1 for q in quotes if q["error"] is None),
    }
    save_json(out_dir / "poll_report.json", report)
    return report


def main(argv=None) -> int:
    utf8_console()
    ap = argparse.ArgumentParser()
    ap.add_argument("--date")
    ap.add_argument("--offline", action="store_true")
    a = ap.parse_args(argv)
    r = poll(a.date, a.offline)
    s = r["summary"]
    print(f"폴링 완료: 피드 {s['feeds_ok']}/{s['feeds_total']}, 지표 {s['quotes_ok']}/{len(r['market'])}")
    print("팀별 후보: " + ", ".join(f"{k} {v}" for k, v in sorted(s["items"].items())))
    for f in r["feeds"]:
        if f["error"]:
            print(f"  실패 {f['id']}: {f['error'][:120]}")
    return 0 if s["feeds_ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
