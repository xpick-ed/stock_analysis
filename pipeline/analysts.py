"""Analyst data: firm track-record scoring and current per-stock views."""
import numpy as np
import pandas as pd

HORIZON = 126          # trading days (~6 months) used to judge a rating call
MIN_CALLS = 25         # minimum evaluated calls for a firm to be ranked
SHRINK = 30            # shrinkage constant: score = mean_excess * n / (n + SHRINK)
TOP_N = 15             # number of firms labelled "top"
VIEW_WINDOW_DAYS = 365  # a firm's latest rating counts as current if within this window

BULL = {"buy", "strong buy", "outperform", "overweight", "positive", "accumulate", "add",
        "top pick", "conviction buy", "market outperform", "sector outperform",
        "long-term buy", "speculative buy"}
BEAR = {"sell", "strong sell", "underperform", "underweight", "negative", "reduce",
        "market underperform", "sector underperform"}


def stance(grade) -> float:
    """+1 bullish, 0 neutral, -1 bearish, NaN if no grade."""
    g = str(grade or "").strip().lower()
    if not g or g == "nan":
        return np.nan
    if g in BULL:
        return 1.0
    if g in BEAR:
        return -1.0
    return 0.0


def all_grades(analysts: dict) -> pd.DataFrame:
    frames = []
    for sym, d in analysts.items():
        g = d["grades"]
        if g is None or g.empty:
            continue
        g = g.copy()
        g["ticker"] = sym
        frames.append(g)
    df = pd.concat(frames, ignore_index=True)
    df["date"] = pd.to_datetime(df["GradeDate"]).dt.tz_localize(None).dt.normalize()
    df["stance"] = df["ToGrade"].map(stance)
    df["pt"] = df["currentPriceTarget"].where(df["currentPriceTarget"] > 0)
    df["prior_pt"] = df["priorPriceTarget"].where(df["priorPriceTarget"] > 0)
    # direction of a *rating change* event: upgrade +1, downgrade -1, initiation = its stance
    d = pd.Series(0.0, index=df.index)
    d[df["Action"] == "up"] = 1.0
    d[df["Action"] == "down"] = -1.0
    init = df["Action"] == "init"
    d[init] = df.loc[init, "stance"].fillna(0.0)
    df["direction"] = d
    return df.sort_values("date").reset_index(drop=True)


def score_firms(grades: pd.DataFrame, prices: pd.DataFrame, stocks: list) -> pd.DataFrame:
    """Rank firms by how their rating changes performed over the next ~6 months.

    Each upgrade / downgrade / directional initiation is judged by the stock's forward return
    minus the equal-weight universe's forward return (the universe benchmark removes most of the
    bias from only covering today's large caps), signed by the call's direction.
    """
    px = prices[stocks]
    fwd = px.shift(-HORIZON) / px - 1
    bench = fwd.mean(axis=1)
    excess = fwd.sub(bench, axis=0)

    ev = grades[grades["direction"] != 0].copy()
    pos = px.index.searchsorted(ev["date"].values, side="left")
    ok = pos < len(px.index)
    ev, pos = ev[ok], pos[ok]
    col = px.columns.get_indexer(ev["ticker"])
    ev["excess"] = excess.values[pos, col]
    ev = ev.dropna(subset=["excess"])
    ev["signed"] = ev["excess"] * ev["direction"]
    ev["hit"] = ev["signed"] > 0

    g = ev.groupby("Firm")
    out = pd.DataFrame({
        "calls": g.size(),
        "hit_rate": g["hit"].mean(),
        "avg_excess": g["signed"].mean(),
        "bull_calls": g["direction"].apply(lambda s: int((s > 0).sum())),
        "bear_calls": g["direction"].apply(lambda s: int((s < 0).sum())),
        "tickers": g["ticker"].nunique(),
        "first": g["date"].min(),
    })
    out = out[out["calls"] >= MIN_CALLS].copy()
    out["score"] = out["avg_excess"] * out["calls"] / (out["calls"] + SHRINK)
    out = out.sort_values("score", ascending=False)
    out["rank"] = range(1, len(out) + 1)
    out["top"] = out["rank"] <= TOP_N
    return out


def current_views(grades: pd.DataFrame, top_firms: set, asof: pd.Timestamp) -> dict:
    """Latest stance / price target of each firm per ticker (within VIEW_WINDOW_DAYS)."""
    recent = grades[grades["date"] >= asof - pd.Timedelta(days=VIEW_WINDOW_DAYS)]
    views = {}
    for sym, g in recent.groupby("ticker"):
        rows = []
        for firm, fg in g.groupby("Firm"):
            rated = fg.dropna(subset=["stance"])
            if rated.empty:
                continue
            last = rated.iloc[-1]
            pts = fg["pt"].dropna()
            rows.append({
                "firm": firm, "grade": last["ToGrade"], "stance": last["stance"],
                "pt": float(pts.iloc[-1]) if len(pts) else None,
                "date": last["date"].strftime("%Y-%m-%d"), "top": firm in top_firms,
            })
        rows.sort(key=lambda r: r["date"], reverse=True)
        views[sym] = rows
    return views


def summarize(rows: list, price: float) -> dict:
    if not rows:
        return {"n": 0}
    st = np.array([r["stance"] for r in rows])
    pts = [r["pt"] for r in rows if r["pt"]]
    mean_pt = float(np.mean(pts)) if pts else None
    return {
        "n": len(rows),
        "bull": int((st > 0).sum()), "neutral": int((st == 0).sum()), "bear": int((st < 0).sum()),
        "pt": mean_pt,
        "upside": (mean_pt / price - 1) if (mean_pt and price) else None,
    }


def net_upgrades(grades: pd.DataFrame, asof: pd.Timestamp, days: int = 90) -> pd.Series:
    w = grades[(grades["date"] > asof - pd.Timedelta(days=days)) & (grades["date"] <= asof)]
    return w.groupby("ticker")["direction"].sum()
