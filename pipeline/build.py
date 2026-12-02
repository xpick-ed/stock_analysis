"""Turn cached raw data into the JSON files the website reads (site/data/*.json)."""
import json
import math
import pickle
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from . import alpha as AL
from . import analysts as A
from . import backtest as B
from . import gurus as G
from .config import SECTOR_ETFS, STOCKS
from .fetch import CACHE

OUT = Path(__file__).resolve().parent.parent / "site" / "data"

SECTOR_ZH = {
    "Technology": "科技", "Communication Services": "通訊服務", "Financial Services": "金融",
    "Healthcare": "醫療保健", "Consumer Cyclical": "非必需消費", "Consumer Defensive": "必需消費",
    "Industrials": "工業", "Energy": "能源", "Basic Materials": "原物料", "Utilities": "公用事業",
    "Real Estate": "房地產",
}
ETF_ZH = {
    "SPY": "S&P 500", "QQQ": "Nasdaq 100", "IWM": "羅素 2000 小型股", "EFA": "已開發國家股票",
    "EEM": "新興市場股票", "TLT": "20 年期以上美債", "IEF": "7–10 年期美債", "GLD": "黃金",
    "XLK": "科技", "XLF": "金融", "XLV": "醫療保健", "XLY": "非必需消費", "XLP": "必需消費",
    "XLE": "能源", "XLI": "工業", "XLB": "原物料", "XLU": "公用事業", "XLRE": "房地產", "XLC": "通訊服務",
}


def clean(o):
    """Make an object JSON-safe: NaN/inf -> None, numpy scalars -> python."""
    if isinstance(o, dict):
        return {str(k): clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [clean(v) for v in o]
    if isinstance(o, (np.floating, float)):
        f = float(o)
        return None if (math.isnan(f) or math.isinf(f)) else round(f, 5)
    if isinstance(o, np.integer):
        return int(o)
    if isinstance(o, np.bool_):
        return bool(o)
    if isinstance(o, pd.Timestamp):
        return o.strftime("%Y-%m-%d")
    return o


def perf(p: pd.Series) -> dict:
    p = p.dropna()
    last, end = p.iloc[-1], p.index[-1]

    def back(offset):
        prior = p[:end - offset]
        return float(last / prior.iloc[-1] - 1) if len(prior) else None

    ytd_base = p[:pd.Timestamp(end.year, 1, 1) - pd.Timedelta(days=1)]
    sma200 = p.rolling(200).mean().iloc[-1]
    return {
        "price": float(last),
        "d1": float(last / p.iloc[-2] - 1),
        "m1": back(pd.DateOffset(months=1)), "m3": back(pd.DateOffset(months=3)),
        "ytd": float(last / ytd_base.iloc[-1] - 1) if len(ytd_base) else None,
        "y1": back(pd.DateOffset(years=1)),
        "vs_sma200": float(last / sma200 - 1) if sma200 == sma200 else None,
        "spark": [round(float(v), 2) for v in p.iloc[-252::5]],
    }


def build():
    prices = pd.read_pickle(CACHE / "prices.pkl")
    with open(CACHE / "analysts.pkl", "rb") as f:
        raw = pickle.load(f)
    asof = prices.index[-1]
    grades = A.all_grades(raw)

    firms = A.score_firms(grades, prices, STOCKS)
    top = set(firms.index[firms["top"]])
    views = A.current_views(grades, top, asof)
    net90 = A.net_upgrades(grades, asof)

    me = B.month_ends(prices.index)
    pm = prices.loc[me, STOCKS]
    mom = (pm.shift(1) / pm.shift(12) - 1).iloc[-1]
    mom_rank = mom.rank(ascending=False)

    gurus = None
    if (CACHE / "gurus.pkl").exists():
        with open(CACHE / "gurus.pkl", "rb") as f:
            gurus = G.summarize(pickle.load(f))

    stocks = []
    for sym in STOCKS:
        info = raw[sym]["info"]
        p = perf(prices[sym])
        v = views.get(sym, [])
        rev = raw[sym]["eps_rev"]
        up30 = down30 = None
        if rev is not None and not rev.empty and "0y" in rev.index:
            up30, down30 = rev.loc["0y"].get("upLast30days"), rev.loc["0y"].get("downLast30days")
        ymean = info.get("targetMeanPrice")
        stocks.append({
            "t": sym, "name": info.get("shortName") or sym,
            "sector": SECTOR_ZH.get(info.get("sector"), info.get("sector") or "—"),
            "mcap": info.get("marketCap"), "pe": info.get("trailingPE"), "fpe": info.get("forwardPE"),
            **p,
            "mom": mom.get(sym), "mom_rank": mom_rank.get(sym),
            "yahoo": {
                "n": info.get("numberOfAnalystOpinions"), "rec": info.get("recommendationMean"),
                "pt": ymean, "pt_hi": info.get("targetHighPrice"), "pt_lo": info.get("targetLowPrice"),
                "upside": (ymean / p["price"] - 1) if ymean else None,
            },
            "all": A.summarize(v, p["price"]),
            "top": A.summarize([r for r in v if r["top"]], p["price"]),
            "net90": float(net90.get(sym, 0.0)),
            "eps_up30": up30, "eps_down30": down30,
            "views": v,
            "gurus": gurus["by_ticker"].get(sym, []) if gurus else [],
        })

    recent = grades[grades["date"] >= asof - pd.Timedelta(days=45)].sort_values("date", ascending=False)
    feed = [{
        "date": r.date, "t": r.ticker, "firm": r.Firm, "action": r.Action,
        "from": r.FromGrade or None, "to": r.ToGrade or None, "stance": r.stance,
        "pt": r.pt, "prior_pt": r.prior_pt, "top": r.Firm in top,
    } for r in recent.itertuples()]

    firm_rows = [{"firm": f, **{k: r[k] for k in
                  ["rank", "calls", "hit_rate", "avg_excess", "bull_calls", "bear_calls", "tickers", "score", "top"]}}
                 for f, r in firms.iterrows()]

    market = {
        "indices": [{"t": s, "name": ETF_ZH[s], **perf(prices[s])}
                    for s in ["SPY", "QQQ", "IWM", "EFA", "EEM", "TLT", "GLD"]],
        "sectors": [{"t": s, "name": ETF_ZH[s], **perf(prices[s])} for s in SECTOR_ETFS],
    }
    meta = {
        "generated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "price_date": asof, "n_stocks": len(STOCKS), "n_ratings": int(len(grades)),
        "firm_method": {"horizon_days": A.HORIZON, "min_calls": A.MIN_CALLS, "top_n": A.TOP_N,
                        "view_window_days": A.VIEW_WINDOW_DAYS},
    }

    OUT.mkdir(parents=True, exist_ok=True)
    files = {
        "meta.json": meta, "market.json": market, "stocks.json": stocks,
        "analysts.json": {"firms": firm_rows, "feed": feed},
        "backtest.json": B.run_all(prices, grades),
        "alpha.json": AL.run(prices, grades),
    }
    if gurus:   # without fresh 13F data the previously published gurus.json is left in place
        files["gurus.json"] = {"managers": gurus["managers"]}
    for name, obj in files.items():
        (OUT / name).write_text(json.dumps(clean(obj), ensure_ascii=False, separators=(",", ":")))
        print(f"{name}: {(OUT / name).stat().st_size / 1024:.0f} KB")


if __name__ == "__main__":
    build()
