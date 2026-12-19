# -*- coding: utf-8 -*-
"""產生可互動的單檔深色手機版日報（docs/index.html），適合 GitHub Pages 與 4G/5G 隨時閱讀。"""

from __future__ import annotations

import datetime as dt
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import fetcher  # noqa: E402
import heat_history  # noqa: E402

TAIPEI_TZ = fetcher.TAIPEI_TZ
OUT_FILE = ROOT / "docs" / "index.html"


def build() -> pathlib.Path:
    cfg = fetcher.load_config()
    store = fetcher.load_store()
    hist = heat_history.record_daily_snapshot()
    now_tpe = dt.datetime.now(TAIPEI_TZ)
    updated_str = now_tpe.strftime("%Y-%m-%d %H:%M")

    categories = [
        {"id": c["id"], "label": c["label"]}
        for c in cfg.get("categories", [])
        if c.get("id") and c.get("label")
    ]
    holdings = [
        {"code": str(h.get("code", "")).strip(), "name": str(h.get("name", "")).strip()}
        for h in cfg.get("holdings", [])
    ]

    # 精簡資料內嵌（保留最近 7 天不重複重點新聞 + 全部 14 天持股新聞，確保手機秒開）
    cutoff_7d = now_tpe.astimezone(dt.timezone.utc) - dt.timedelta(days=7)
    cutoff_14d = now_tpe.astimezone(dt.timezone.utc) - dt.timedelta(days=14)
    cutoff_24h = now_tpe.astimezone(dt.timezone.utc) - dt.timedelta(days=1)

    compact_items: list[dict] = []
    for it in store.get("items", []):
        pdt = fetcher.parse_date(it.get("published_utc"))
        if not pdt:
            continue
        title = str(it.get("title_zh") or it.get("title") or "").strip()
        summary = str(it.get("summary_zh") or it.get("summary") or "").strip()
        hay = f"{title} {it.get('title', '')} {summary}".casefold()
        matched_h = [
            (h["code"] or h["name"])
            for h in holdings
            if (h["code"] and h["code"].casefold() in hay) or (h["name"] and h["name"].casefold() in hay)
        ]
        if not matched_h and pdt < cutoff_7d:
            continue
        if matched_h and pdt < cutoff_14d:
            continue
        compact_items.append(
            {
                "t": title[:200],
                "s": str(it.get("source") or "")[:60],
                "r": str(it.get("region") or ""),
                "d": str(it.get("published_tpe") or ""),
                "u": str(it.get("url") or "#"),
                "g": it.get("tags") or [],
                "m": summary[:180],
                "h": matched_h,
                "n": pdt >= cutoff_24h,
            }
        )
        if len(compact_items) >= 450:
            break

    payload = {
        "updated": updated_str,
        "history_days": len(hist.get("days", {})),
        "categories": categories,
        "holdings": holdings,
        "items": compact_items,
    }
    data_json = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")

    doc = f"""<!DOCTYPE html>
<html lang="zh-Hant">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=5.0" />
<title>全球資訊掌握（手機版）</title>
<style>
  :root{{--bg:#070b14;--panel:#0d1424;--card:#121b30;--border:#23304d;--text:#f1f5f9;--sec:#cbd5e1;--muted:#8b9bb8;--cyan:#38bdf8;--amber:#fbbf24;}}
  *{{box-sizing:border-box;margin:0;padding:0;}}
  body{{background:var(--bg);color:var(--text);font-family:-apple-system,BlinkMacSystemFont,"Microsoft JhengHei","PingFang TC",sans-serif;line-height:1.55;padding:12px 12px 48px;max-width:760px;margin:0 auto;}}
  header{{display:flex;align-items:center;justify-content:space-between;gap:8px;margin-bottom:10px;}}
  h1{{font-size:1.18rem;font-weight:700;}}
  .muted{{color:var(--muted);font-size:.78rem;}}
  .top-links{{display:flex;gap:6px;}}
  .tlink{{text-decoration:none;font-size:.76rem;padding:4px 9px;border-radius:999px;background:var(--card);border:1px solid var(--border);color:#bae6fd;}}
  .search{{width:100%;background:#0a101d;border:1px solid var(--border);color:var(--text);border-radius:9px;padding:9px 12px;font-size:.92rem;margin-bottom:9px;outline:none;}}
  .search:focus{{border-color:var(--cyan);}}
  .tabs,.cats,.heat{{display:flex;gap:6px;overflow-x:auto;scrollbar-width:none;padding-bottom:6px;margin-bottom:4px;}}
  .tabs::-webkit-scrollbar,.cats::-webkit-scrollbar,.heat::-webkit-scrollbar{{display:none;}}
  .chip{{flex:0 0 auto;border:1px solid var(--border);background:var(--panel);color:var(--sec);border-radius:999px;padding:5px 11px;font-size:.82rem;cursor:pointer;white-space:nowrap;}}
  .chip.active{{background:rgba(56,189,248,.18);border-color:var(--cyan);color:#e0f2fe;font-weight:600;}}
  .hpill{{flex:0 0 auto;border:1px solid var(--border);background:var(--card);color:var(--sec);border-radius:999px;padding:3px 9px;font-size:.75rem;white-space:nowrap;cursor:pointer;}}
  .hpill.top{{background:rgba(251,191,36,.14);border-color:rgba(251,191,36,.4);color:#fde68a;}}
  .hpill b{{color:var(--cyan);}}
  .hpill.top b{{color:var(--amber);}}
  .count{{font-size:.8rem;color:var(--muted);margin:6px 2px 8px;}}
  .card{{display:block;text-decoration:none;color:inherit;background:var(--card);border:1px solid var(--border);border-radius:10px;padding:12px 13px;margin-bottom:9px;}}
  .card:active{{border-color:var(--cyan);}}
  .meta{{font-size:.75rem;color:var(--muted);margin-bottom:5px;display:flex;flex-wrap:wrap;gap:6px;align-items:center;}}
  .badge{{padding:1px 6px;border-radius:5px;background:rgba(56,189,248,.14);color:#7dd3fc;font-size:.7rem;font-weight:600;}}
  .badge-h{{background:rgba(251,191,36,.18);color:#fde68a;}}
  .title{{font-size:.98rem;font-weight:600;line-height:1.45;}}
  .sum{{font-size:.84rem;color:var(--sec);margin-top:5px;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden;}}
</style>
</head>
<body>
  <header>
    <div>
      <h1>全球資訊掌握</h1>
      <div class="muted" id="updInfo">載入中…</div>
    </div>
    <div class="top-links">
      <a class="tlink" href="https://muse.ai" target="_blank" rel="noopener">Muse</a>
      <a class="tlink" href="https://gemini.google.com/app" target="_blank" rel="noopener">Gemini</a>
    </div>
  </header>
  <input class="search" id="q" type="search" placeholder="搜尋關鍵字：欣興、新代、CoWoS、機器人…" />
  <div class="tabs" id="tabs">
    <button class="chip active" data-tab="tw">🇹🇼 台灣來源</button>
    <button class="chip" data-tab="holdings">💼 我的持股</button>
    <button class="chip" data-tab="all">🌐 全區新聞</button>
    <button class="chip" data-tab="24h">⏱️ 24h 內</button>
  </div>
  <div class="heat" id="heat"></div>
  <div class="cats" id="cats"></div>
  <div class="count" id="count"></div>
  <div id="list"></div>
<script>
const DATA = {data_json};
let tab = "tw", cat = "all", q = "";
const esc = s => String(s||"").replaceAll("&","&amp;").replaceAll("<","&lt;").replaceAll(">","&gt;").replaceAll('"',"&quot;");
const catMap = Object.fromEntries(DATA.categories.map(c=>[c.id,c.label]));
document.getElementById("updInfo").textContent = `更新：${{DATA.updated}} (TPE)｜累積 ${{DATA.history_days}} 天快照`;

function renderHeat() {{
  const counts = {{}};
  DATA.categories.forEach(c => {{ if (c.id !== "tw_rating") counts[c.id] = 0; }});
  DATA.items.forEach(it => {{
    if (!it.n) return;
    if (tab === "tw" && it.r !== "TW") return;
    (it.g||[]).forEach(g => {{ if (g in counts) counts[g]++; }});
  }});
  const ranked = Object.entries(counts).filter(([,v])=>v>0).sort((a,b)=>b[1]-a[1]);
  const el = document.getElementById("heat");
  el.innerHTML = ranked.map(([id,v],i)=>`<button class="hpill ${{i===0?"top":""}}" data-hc="${{esc(id)}}">${{i===0?"🔥 ":""}}${{esc((catMap[id]||id).split("/")[0].trim())}} <b>${{v}}</b></button>`).join("") || `<span class="muted">24h 熱度統計中</span>`;
  el.querySelectorAll("[data-hc]").forEach(b=>b.onclick=()=>{{ cat = cat===b.dataset.hc?"all":b.dataset.hc; renderCats(); renderList(); }});
}}

function renderCats() {{
  const list = [{{id:"all",label:"全部"}}, ...DATA.categories];
  const el = document.getElementById("cats");
  el.innerHTML = list.map(c=>`<button class="chip ${{cat===c.id?"active":""}}" data-c="${{esc(c.id)}}">${{esc(c.label)}}</button>`).join("");
  el.querySelectorAll("[data-c]").forEach(b=>b.onclick=()=>{{ cat=b.dataset.c; renderCats(); renderList(); }});
}}

function renderList() {{
  const kw = q.trim().toLowerCase();
  const rows = DATA.items.filter(it => {{
    if (tab === "tw" && it.r !== "TW") return false;
    if (tab === "holdings" && !(it.h && it.h.length)) return false;
    if (tab === "24h" && !it.n) return false;
    if (cat !== "all" && !(it.g||[]).includes(cat)) return false;
    if (kw && !(`${{it.t}} ${{it.s}} ${{it.m}}`).toLowerCase().includes(kw)) return false;
    return true;
  }});
  document.getElementById("count").textContent = `共 ${{rows.length}} 則報導`;
  document.getElementById("list").innerHTML = rows.map(it=>`
    <a class="card" href="${{esc(it.u)}}" target="_blank" rel="noopener">
      <div class="meta">
        <span class="badge">${{esc(it.r)}}</span>
        ${{(it.h||[]).map(h=>`<span class="badge badge-h">${{esc(h)}}</span>`).join("")}}
        <span>${{esc(it.s)}}</span>
        <span>· ${{esc(it.d)}}</span>
      </div>
      <div class="title">${{esc(it.t)}}</div>
      ${{it.m ? `<div class="sum">${{esc(it.m)}}</div>` : ""}}
    </a>
  `).join("") || `<p class="muted" style="padding:24px 0;text-align:center;">沒有符合條件的報導</p>`;
}}

document.querySelectorAll("#tabs .chip").forEach(b=>b.onclick=()=>{{
  tab = b.dataset.tab;
  document.querySelectorAll("#tabs .chip").forEach(x=>x.classList.toggle("active",x===b));
  renderHeat();
  renderList();
}});
document.getElementById("q").oninput = e => {{ q = e.target.value; renderList(); }};
renderHeat(); renderCats(); renderList();
</script>
</body>
</html>"""

    OUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    OUT_FILE.write_text(doc, encoding="utf-8")
    return OUT_FILE


if __name__ == "__main__":
    p = build()
    print(f"Mobile page generated: {p}")
