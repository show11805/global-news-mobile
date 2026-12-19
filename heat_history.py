# -*- coding: utf-8 -*-
"""90 天純產業熱度歷史快照（自動排除台股 / 目標價）。"""

from __future__ import annotations

import datetime as dt
import json
import pathlib
from typing import Any

import fetcher

DATA_DIR = pathlib.Path(__file__).resolve().parent / "data"
HISTORY_PATH = DATA_DIR / "heat_history.json"
TAIPEI_TZ = fetcher.TAIPEI_TZ


def load_history() -> dict[str, Any]:
    if not HISTORY_PATH.exists():
        return {"version": 1, "retention_days": 90, "days": {}}
    try:
        data = json.loads(HISTORY_PATH.read_text(encoding="utf-8"))
        data.setdefault("days", {})
        return data
    except Exception:
        return {"version": 1, "retention_days": 90, "days": {}}


def save_history(data: dict[str, Any]) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    tmp = HISTORY_PATH.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(HISTORY_PATH)


def record_daily_snapshot() -> dict[str, Any]:
    """依 news_store.json 內最近 90 天各日期的純產業報導數建立/更新歷史快照。"""
    cfg = fetcher.load_config()
    store = fetcher.load_store()
    hist = load_history()
    days_map: dict[str, dict[str, dict[str, int]]] = hist.get("days", {})

    cat_ids = [c["id"] for c in cfg.get("categories", []) if c.get("id") != "tw_rating"]
    now_tpe = dt.datetime.now(TAIPEI_TZ).date()
    cutoff = now_tpe - dt.timedelta(days=90)

    # 先清理超過 90 天的舊紀錄
    for dk in list(days_map.keys()):
        try:
            d = dt.date.fromisoformat(dk)
            if d < cutoff:
                days_map.pop(dk, None)
        except ValueError:
            days_map.pop(dk, None)

    rebuilt: dict[str, dict[str, dict[str, int]]] = {}
    for it in store.get("items", []):
        pub = str(it.get("published_tpe", ""))[:10]
        if len(pub) != 10:
            continue
        try:
            if dt.date.fromisoformat(pub) < cutoff:
                continue
        except ValueError:
            continue
        reg = "TW" if it.get("region") == "TW" else "ALL_EXTRA"
        bucket = rebuilt.setdefault(pub, {"all": {cid: 0 for cid in cat_ids}, "tw": {cid: 0 for cid in cat_ids}})
        for t in it.get("tags", []):
            if t == "other" or t == "tw_rating":
                continue
            bucket["all"][t] = bucket["all"].get(t, 0) + 1
            if reg == "TW":
                bucket["tw"][t] = bucket["tw"].get(t, 0) + 1

    # 合併更新（保留過去本地已清掉的舊日期快照）
    for dk, val in rebuilt.items():
        days_map[dk] = val

    hist["days"] = dict(sorted(days_map.items()))
    hist["updated_tpe"] = dt.datetime.now(TAIPEI_TZ).strftime("%Y-%m-%d %H:%M:%S")
    save_history(hist)
    return hist
