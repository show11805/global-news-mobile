# -*- coding: utf-8 -*-
"""串聯使用者 GitHub 公開研究 repos（market-pulse-public / tw-corp-radar）。"""

from __future__ import annotations

import datetime as dt
import json
import pathlib
import urllib.request
from typing import Any

import fetcher

DATA_DIR = pathlib.Path(__file__).resolve().parent / "data"
GH_CACHE_PATH = DATA_DIR / "github_cache.json"
TAIPEI_TZ = fetcher.TAIPEI_TZ

DEFAULT_GITHUB = {
    "owner": "show11805",
    "pulse_repo": "market-pulse-public",
    "radar_repo": "tw-corp-radar",
    "breadth_repo": "tw-stock-breadth",
    "branch": "main",
}


def get_github_config() -> dict[str, str]:
    cfg = fetcher.load_config()
    gh = cfg.get("github", {}) if isinstance(cfg.get("github"), dict) else {}
    return {
        "owner": str(gh.get("owner") or DEFAULT_GITHUB["owner"]).strip(),
        "pulse_repo": str(gh.get("pulse_repo") or DEFAULT_GITHUB["pulse_repo"]).strip(),
        "radar_repo": str(gh.get("radar_repo") or DEFAULT_GITHUB["radar_repo"]).strip(),
        "breadth_repo": str(gh.get("breadth_repo") or DEFAULT_GITHUB["breadth_repo"]).strip(),
        "branch": str(gh.get("branch") or DEFAULT_GITHUB["branch"]).strip(),
    }


def _fetch_json(url: str, timeout: int = 18) -> Any:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": fetcher.USER_AGENT,
            "Accept": "application/json",
            "Cache-Control": "no-cache",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout, context=fetcher._ssl_context()) as resp:
        return json.loads(resp.read(12_000_000).decode("utf-8", "replace"))


def load_github_cache() -> dict[str, Any]:
    if not GH_CACHE_PATH.exists():
        return {"synced_tpe": None, "status": [], "global_news_count": 0}
    try:
        return json.loads(GH_CACHE_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {"synced_tpe": None, "status": [], "global_news_count": 0}


def save_github_cache(cache: dict[str, Any]) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    tmp = GH_CACHE_PATH.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(cache, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(GH_CACHE_PATH)


def _fmt_tpe(iso_str: str | None) -> str:
    d = fetcher.parse_date(iso_str)
    if not d:
        return str(iso_str or "")[:16]
    return d.astimezone(TAIPEI_TZ).strftime("%Y-%m-%d %H:%M")


def _extract_market_strip(pulse: dict[str, Any], cal: dict[str, Any] | None) -> dict[str, Any]:
    yahoo = pulse.get("yahoo", {}) if isinstance(pulse.get("yahoo"), dict) else {}
    quotes: list[dict[str, Any]] = []
    wanted_symbols = {
        "^DJI": "道瓊",
        "^GSPC": "S&P 500",
        "^IXIC": "那斯達克",
        "^SOX": "費半",
        "^TWII": "加權指數",
        "TSM": "TSM ADR",
        "NVDA": "NVDA",
        "^VIX": "VIX",
    }
    for group in ("us_indices", "asia_indices", "ai_stocks", "semiconductors", "fx_rates", "commodities"):
        rows = yahoo.get(group, [])
        if not isinstance(rows, list):
            continue
        for row in rows:
            sym = str(row.get("symbol", ""))
            if sym in wanted_symbols:
                close = row.get("close")
                prev = row.get("prev_close")
                pct = row.get("pct_change")
                if pct is None and isinstance(close, (int, float)) and isinstance(prev, (int, float)) and prev:
                    pct = round((close - prev) / prev * 100, 2)
                quotes.append(
                    {
                        "symbol": sym,
                        "label": wanted_symbols[sym],
                        "close": close,
                        "pct": pct,
                        "date": row.get("date"),
                    }
                )
                wanted_symbols.pop(sym, None)

    taifex = pulse.get("taifex", {}) if isinstance(pulse.get("taifex"), dict) else {}
    tx_night = None
    if isinstance(taifex.get("tx_night"), list) and taifex["tx_night"]:
        tx_night = taifex["tx_night"][0]
    tx_oi = []
    if isinstance(taifex.get("tx_institutional_oi"), list):
        tx_oi = taifex["tx_institutional_oi"]
    fx_latest = taifex.get("fx_official_latest")

    return {
        "generated_at_taipei": pulse.get("generated_at_taipei"),
        "quotes": quotes,
        "tx_night": tx_night,
        "tx_oi": tx_oi,
        "fx_latest": fx_latest,
        "calendar": cal or {},
    }


def _extract_primary(primary_json: dict[str, Any]) -> dict[str, Any]:
    raw_items = primary_json.get("items", [])
    if not isinstance(raw_items, list):
        raw_items = []
    items = []
    for r in raw_items[:120]:
        if not isinstance(r, dict):
            continue
        items.append(
            {
                "source": r.get("source", ""),
                "issuer": r.get("issuer", ""),
                "published": r.get("published", ""),
                "title": r.get("title", ""),
                "url": r.get("url", ""),
                "category": r.get("category", ""),
                "signals": r.get("signals", {}),
                "scan": r.get("scan", ""),
            }
        )
    return {
        "collected_utc": primary_json.get("collected_utc"),
        "collected_tpe": _fmt_tpe(primary_json.get("collected_utc")),
        "retained": primary_json.get("retained", len(raw_items)),
        "items": items,
    }


def _as_list(val: Any, limit: int) -> list[Any]:
    if isinstance(val, list):
        return val[:limit]
    if isinstance(val, dict):
        items = []
        for k, v in val.items():
            if isinstance(v, list):
                items.extend(v)
            else:
                items.append({"category": k, "detail": v})
        return items[:limit]
    return []


def _extract_radar(radar_json: dict[str, Any]) -> dict[str, Any]:
    return {
        "updated_taipei": radar_json.get("updated_taipei"),
        "news_date": radar_json.get("news_date"),
        "insider_date": radar_json.get("insider_date"),
        "counts": radar_json.get("counts", {}),
        "category_counts": radar_json.get("category_counts", {}),
        "high_signal_highlights": _as_list(radar_json.get("high_signal_highlights"), 50),
        "insider_alerts": _as_list(radar_json.get("insider_alerts"), 40),
        "pledge_highlights": _as_list(radar_json.get("pledge_highlights"), 30),
        "date_policy": radar_json.get("date_policy", ""),
    }


def _merge_github_news_into_store(gh_news_json: dict[str, Any]) -> int:
    """將 GitHub global_news.json 的報導合併並去重至本機 news_store.json。"""
    cfg = fetcher.load_config()
    compiled_cats = fetcher.compile_categories(cfg)
    store = fetcher.load_store()
    now_utc = dt.datetime.now(dt.timezone.utc).replace(microsecond=0)
    retention_days = int(cfg.get("retention_days", 14))
    cutoff = dt.timedelta(days=retention_days)

    gh_items_raw = gh_news_json.get("items", [])
    converted: list[dict[str, Any]] = []
    for r in gh_items_raw:
        if not isinstance(r, dict):
            continue
        pdt = fetcher.parse_date(r.get("published"))
        if not pdt or (now_utc - pdt) > cutoff:
            continue
        url = str(r.get("url") or "").strip()
        title = str(r.get("title") or "").strip()
        if not url or not title:
            continue
        summary = str(r.get("summary") or "").strip()
        tags = fetcher.classify_text(f"{title} {summary}", compiled_cats)
        # 保留原本 GitHub 標記的英文標籤映射
        gh_tag_map = {
            "PCB": "pcb",
            "Chips": "semi",
            "Optics": "optics",
            "Cooling": "server",
            "Space": "csp",
            "AI/DC": "csp",
        }
        for gt in r.get("tags", []) or []:
            mapped = gh_tag_map.get(gt)
            if mapped and mapped not in tags:
                if tags == ["other"]:
                    tags = [mapped]
                else:
                    tags.append(mapped)

        converted.append(
            {
                "id": fetcher.make_id(url, title),
                "region": r.get("region") or "Global",
                "feed_id": "github-global-news",
                "source": str(r.get("source") or "GitHub")[:100],
                "title": title[:320],
                "url": url,
                "published_utc": pdt.isoformat(),
                "published_tpe": pdt.astimezone(TAIPEI_TZ).strftime("%Y-%m-%d %H:%M"),
                "tags": tags,
                "kind": r.get("kind") or "redirect",
                "evidence_type": r.get("evidence_type") or ("publisher_abstract" if summary else "headline_only"),
                "summary": summary,
                "summary_checked_utc": r.get("checked_utc"),
                "origin": "github",
            }
        )

    existing = store.get("items", [])
    merged = fetcher._deduplicate(converted + existing)
    from collections import Counter

    store["collected_utc"] = store.get("collected_utc") or gh_news_json.get("collected_utc") or now_utc.isoformat()
    store["collected_tpe"] = store.get("collected_tpe") or _fmt_tpe(store["collected_utc"])
    store["retained_count"] = len(merged)
    store["region_counts"] = dict(Counter(x.get("region", "Other") for x in merged))
    store["evidence_counts"] = dict(Counter(x.get("evidence_type", "headline_only") for x in merged))
    store["items"] = merged
    fetcher.save_store(store)
    return len(converted)


def sync_all_github() -> dict[str, Any]:
    """同步所有 GitHub 公開研究資料並快取至本機。"""
    gh = get_github_config()
    base_pulse = f"https://raw.githubusercontent.com/{gh['owner']}/{gh['pulse_repo']}/{gh['branch']}"
    base_radar = f"https://raw.githubusercontent.com/{gh['owner']}/{gh['radar_repo']}/{gh['branch']}"

    cache = load_github_cache()
    status_list: list[dict[str, Any]] = []
    now_tpe = dt.datetime.now(TAIPEI_TZ).strftime("%Y-%m-%d %H:%M:%S")

    # 1. global_news.json -> 合併進主新聞庫
    try:
        gn = _fetch_json(f"{base_pulse}/global_news.json")
        cnt = _merge_github_news_into_store(gn)
        cache["global_news_count"] = cnt
        cache["global_news_collected_tpe"] = _fmt_tpe(gn.get("collected_utc"))
        status_list.append({"name": "global_news.json", "repo": gh["pulse_repo"], "state": "ok", "count": cnt, "as_of": cache["global_news_collected_tpe"]})
    except Exception as exc:
        status_list.append({"name": "global_news.json", "repo": gh["pulse_repo"], "state": "error", "error": str(exc)[:140]})

    # 2. pulse_latest.json & tw_calendar.json
    cal_data = None
    try:
        cal_data = _fetch_json(f"{base_pulse}/tw_calendar.json")
        status_list.append({"name": "tw_calendar.json", "repo": gh["pulse_repo"], "state": "ok", "as_of": cal_data.get("date")})
    except Exception as exc:
        status_list.append({"name": "tw_calendar.json", "repo": gh["pulse_repo"], "state": "error", "error": str(exc)[:140]})

    try:
        pulse = _fetch_json(f"{base_pulse}/pulse_latest.json")
        cache["market"] = _extract_market_strip(pulse, cal_data)
        status_list.append({"name": "pulse_latest.json", "repo": gh["pulse_repo"], "state": "ok", "as_of": pulse.get("generated_at_taipei")})
    except Exception as exc:
        status_list.append({"name": "pulse_latest.json", "repo": gh["pulse_repo"], "state": "error", "error": str(exc)[:140]})

    # 3. industry_primary.json
    try:
        ip = _fetch_json(f"{base_pulse}/industry_primary.json")
        cache["industry_primary"] = _extract_primary(ip)
        status_list.append({"name": "industry_primary.json", "repo": gh["pulse_repo"], "state": "ok", "count": len(cache["industry_primary"]["items"]), "as_of": cache["industry_primary"]["collected_tpe"]})
    except Exception as exc:
        status_list.append({"name": "industry_primary.json", "repo": gh["pulse_repo"], "state": "error", "error": str(exc)[:140]})

    # 4. tw-corp-radar/data/radar_latest.json
    try:
        radar = _fetch_json(f"{base_radar}/data/radar_latest.json")
        cache["corp_radar"] = _extract_radar(radar)
        status_list.append({"name": "radar_latest.json", "repo": gh["radar_repo"], "state": "ok", "as_of": radar.get("updated_taipei")})
    except Exception as exc:
        status_list.append({"name": "radar_latest.json", "repo": gh["radar_repo"], "state": "error", "error": str(exc)[:140]})

    # 5. ai_infrastructure.json（AI 基礎設施／資料中心／算力動態）
    try:
        ai_infra = _fetch_json(f"{base_pulse}/ai_infrastructure.json")
        cache["ai_infrastructure"] = {
            "collected_tpe": _fmt_tpe(ai_infra.get("collected_utc")),
            "coverage": ai_infra.get("coverage"),
            "segments": ai_infra.get("segments", {}),
            "notes": (ai_infra.get("notes") or [])[:12],
        }
        status_list.append({"name": "ai_infrastructure.json", "repo": gh["pulse_repo"], "state": "ok", "as_of": cache["ai_infrastructure"]["collected_tpe"]})
    except Exception as exc:
        status_list.append({"name": "ai_infrastructure.json", "repo": gh["pulse_repo"], "state": "error", "error": str(exc)[:140]})

    # 6. ai_ir.json（AI 巨頭 IR 財報新鮮度追蹤）
    try:
        ai_ir = _fetch_json(f"{base_pulse}/ai_ir.json")
        issuers_summary = {}
        for sym, info in (ai_ir.get("issuers") or {}).items():
            if not isinstance(info, dict):
                continue
            issuers_summary[sym] = {
                "index": info.get("index"),
                "candidates": info.get("index_candidates"),
                "latest_date": info.get("latest_date") or info.get("latest_filing_date"),
                "latest_title": info.get("latest_title"),
                "latest_url": info.get("latest_url"),
                "errors": (info.get("errors") or [])[:2],
            }
        cache["ai_ir"] = {
            "checked_tpe": _fmt_tpe(ai_ir.get("checked_utc")),
            "financial_snapshot_tpe": _fmt_tpe(ai_ir.get("financial_snapshot_utc")),
            "issuers": issuers_summary,
        }
        status_list.append({"name": "ai_ir.json", "repo": gh["pulse_repo"], "state": "ok", "as_of": cache["ai_ir"]["checked_tpe"]})
    except Exception as exc:
        status_list.append({"name": "ai_ir.json", "repo": gh["pulse_repo"], "state": "error", "error": str(exc)[:140]})

    # 7. tw_signals.json（台股訊號統計）
    try:
        tw_sig = _fetch_json(f"{base_pulse}/tw_signals.json")
        cache["tw_signals"] = {
            "date": tw_sig.get("date"),
            "counts": tw_sig.get("counts", {}),
            "quotes": tw_sig.get("quotes", {}),
            "columns": tw_sig.get("columns", []),
            "rows": _as_list(tw_sig.get("rows"), 40),
            "source": tw_sig.get("source"),
        }
        status_list.append({"name": "tw_signals.json", "repo": gh["pulse_repo"], "state": "ok", "as_of": tw_sig.get("date")})
    except Exception as exc:
        status_list.append({"name": "tw_signals.json", "repo": gh["pulse_repo"], "state": "error", "error": str(exc)[:140]})

    # 8. tw-stock-breadth/pulse_latest.json（台股盤勢廣度）
    try:
        base_breadth = f"https://raw.githubusercontent.com/{gh['owner']}/{gh['breadth_repo']}/{gh['branch']}"
        breadth = _fetch_json(f"{base_breadth}/pulse_latest.json")
        cache["tw_breadth"] = {
            "generated_at_taipei": breadth.get("generated_at_taipei") or breadth.get("updated_at") or breadth.get("date"),
            "summary": breadth.get("summary") or breadth.get("breadth") or breadth.get("counts") or {},
        }
        status_list.append({"name": "pulse_latest.json", "repo": gh["breadth_repo"], "state": "ok", "as_of": cache["tw_breadth"]["generated_at_taipei"]})
    except Exception as exc:
        status_list.append({"name": "pulse_latest.json", "repo": gh["breadth_repo"], "state": "error", "error": str(exc)[:140]})

    cache["github"] = gh
    cache["synced_tpe"] = now_tpe
    cache["status"] = status_list
    save_github_cache(cache)
    return cache
