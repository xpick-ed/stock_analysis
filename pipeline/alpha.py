"""Alpha picks: ten stock-ranking rules, each backtested over five years and each naming its
current top ten.

Every rule is a function `score(d) -> Series` that ranks the stock universe using only data
available at the close of day `d` (higher = better). The backtest buys the ten best names at each
month end, equal weight, trades them at the next day's close and charges the usual cost. The
"current picks" are the same ranking evaluated on the latest close.

All ten rules were chosen before looking at their results and all ten are reported, including
the ones that lose to the benchmark.
"""
import numpy as np
import pandas as pd

from . import backtest as B
from .config import COST_BPS, STOCKS

YEARS = 5
TOP = 10
PT_WINDOW = 90        # days of price-target changes used by the revision rule
PT_FRESH = 180        # a firm's target counts toward the consensus for this many days
PT_MIN_FIRMS = 5


def _rank(s: pd.Series) -> pd.Series:
    return s.rank(pct=True)


def make_rules(prices: pd.DataFrame, grades: pd.DataFrame) -> list:
    px = prices[STOCKS]
    rets = px.pct_change(fill_method=None)
    logp = np.log(px)
    spy = prices["SPY"].pct_change(fill_method=None)
    idx = px.index
    sma200 = px.rolling(200).mean()
    hi252 = px.rolling(252, min_periods=200).max()
    vol252 = rets.rolling(252, min_periods=200).std() * np.sqrt(252)
    mom = px.shift(21) / px.shift(252) - 1            # 12-1 month momentum
    r21 = px / px.shift(21) - 1
    r252 = px / px.shift(252) - 1

    g = grades[["ticker", "date", "Firm", "pt", "prior_pt", "direction"]].copy()
    g = g[g["ticker"].isin(STOCKS)].sort_values("date")
    day = lambda d: d.normalize() + pd.Timedelta(days=1)   # include everything dated on day d

    def momentum(d):
        return mom.loc[d]

    def risk_adj(d):
        return mom.loc[d] / vol252.loc[d]

    def near_high(d):
        # several stocks can sit exactly at their high: break the tie by momentum
        return px.loc[d] / hi252.loc[d] + 1e-6 * _rank(mom.loc[d]).fillna(0)

    def smooth_trend(d, n=90):
        """Clenow: annualised slope of a 90-day log-price regression, times its R²."""
        i = idx.get_loc(d)
        y = logp.iloc[i - n + 1:i + 1]
        x = np.arange(n) - (n - 1) / 2
        yc = y - y.mean()
        slope = (yc.mul(x, axis=0)).sum() / (x ** 2).sum()
        r2 = (slope ** 2 * (x ** 2).sum()) / (yc ** 2).sum()
        return ((np.exp(slope * 252) - 1) * r2).where(y.notna().all())

    def residual(d):
        """Blitz: momentum of what is left after removing the market's pull (12-1 months)."""
        i = idx.get_loc(d)
        y, m = rets.iloc[i - 251:i - 20], spy.iloc[i - 251:i - 20]
        mc = m - m.mean()
        beta = y.sub(y.mean()).mul(mc, axis=0).sum() / (mc ** 2).sum()
        res = y.sub(np.outer(m.values, beta.values))
        return (res.mean() / res.std()).where(y.notna().all()) * np.sqrt(252)

    def pullback(d):
        """Uptrending stocks (above the 200-day average, up over a year) that fell most this month."""
        ok = (px.loc[d] > sma200.loc[d]) & (r252.loc[d] > 0)
        return (-r21.loc[d]).where(ok)

    def upgrades(d):
        """Net upgrades over 90 days; ties broken by momentum."""
        w = g[(g["date"] > d - pd.Timedelta(days=90)) & (g["date"] < day(d)) & (g["direction"] != 0)]
        net = w.groupby("ticker")["direction"].sum().reindex(STOCKS).fillna(0.0)
        return (net + 0.5 * _rank(mom.loc[d]).fillna(0.5)).where(px.loc[d].notna())

    def pt_revision(d):
        """Average size of analysts' price-target changes over the last 90 days."""
        w = g[(g["date"] > d - pd.Timedelta(days=PT_WINDOW)) & (g["date"] < day(d))
              & (g["pt"] > 0) & (g["prior_pt"] > 0)]
        chg = (w["pt"] / w["prior_pt"] - 1).clip(-0.5, 0.5)
        grp = chg.groupby(w["ticker"])
        return grp.mean().where(grp.size() >= 3).reindex(STOCKS)

    def pt_upside(d):
        """Median of each firm's latest target (last 180 days) versus today's price."""
        w = g[(g["date"] > d - pd.Timedelta(days=PT_FRESH)) & (g["date"] < day(d)) & (g["pt"] > 0)]
        last = w.groupby(["ticker", "Firm"])["pt"].last()
        grp = last.groupby(level=0)
        med = grp.median().where(grp.size() >= PT_MIN_FIRMS).reindex(STOCKS)
        return med / px.loc[d] - 1

    base = [
        ("mom", "價格動能 (12-1)", "動能", momentum, "pct",
         "過去一年漲最多的股票，接下來幾個月通常繼續強。這是學術上最經得起檢驗的選股因子。",
         "過去 12 個月報酬（跳過最近 1 個月）最高的 10 檔", "12-1 月報酬"),
        ("riskadj", "風險調整動能", "動能", risk_adj, "num",
         "同樣是漲，漲得穩的比暴漲暴跌的更可能延續。把動能除以波動率，挑「每承擔一分風險賺最多」的股票。",
         "12-1 月報酬 ÷ 一年波動率 最高的 10 檔", "報酬/波動"),
        ("high", "接近 52 週新高", "動能", near_high, "pct0",
         "股價貼近一年高點的股票，投資人常因錨定心理而低估它；研究顯示它們之後表現優於遠離高點的股票。",
         "收盤價 ÷ 過去 252 日最高價 最高的 10 檔", "距高點"),
        ("smooth", "平滑趨勢", "趨勢", smooth_trend, "pct",
         "Andreas Clenow 的做法：找走勢像一條斜直線往上的股票，排除靠一兩天跳空撐起來的漲幅。",
         "近 90 日對數股價迴歸的年化斜率 × R² 最高的 10 檔", "斜率×R²"),
        ("resid", "殘差動能", "動能", residual, "num",
         "把大盤帶動的漲跌扣掉，只看個股自己的超額走勢。比一般動能更不容易在大盤反轉時一起崩。",
         "過去 12-1 個月對 SPY 迴歸後，殘差報酬的平均 ÷ 標準差 最高的 10 檔", "殘差 IR"),
        ("pullback", "多頭回檔", "均值回歸", pullback, "pct",
         "長線趨勢向上、但最近一個月被賣下來的股票。賭的是強勢股的短線回檔會被買回去。",
         "站上 200 日均線且一年報酬為正的股票中，近 21 日跌幅最大的 10 檔；符合的不足 10 檔時，空位放國庫券", "近月回檔"),
        ("upgrade", "分析師升評動能", "分析師", upgrades, "num",
         "多家券商在短時間內接連調升評等，通常代表基本面出現了市場還沒完全反映的變化。",
         "近 90 天「升評 − 降評」淨次數最高的 10 檔，同分時取動能較強者", "淨升評"),
        ("ptrev", "目標價上修幅度", "分析師", pt_revision, "pct",
         "比起評等，分析師更常調整目標價。看近期目標價被調高了多少，是比評等更靈敏的情緒指標。",
         f"近 {PT_WINDOW} 天各券商目標價調整幅度的平均值最高的 10 檔（至少 3 次調整）", "平均調幅"),
        ("upside", "目標價隱含漲幅", "分析師", pt_upside, "pct",
         "直接照分析師的預測排：目標價離現價最遠的股票。這是最直覺的「預估會漲最多」，但歷史上未必準，請對照回測結果。",
         f"各券商近 {PT_FRESH} 天最新目標價的中位數 ÷ 現價 − 1 最高的 10 檔（至少 {PT_MIN_FIRMS} 家）", "隱含漲幅"),
    ]

    def composite(d):
        """Average percentile rank across the nine rules above (missing = neutral)."""
        ranks = [_rank(fn(d)).reindex(STOCKS).fillna(0.5) for _, _, _, fn, *_ in base]
        return (sum(ranks) / len(ranks)).where(px.loc[d].notna())

    return base + [
        ("combo", "綜合評分", "綜合", composite, "pct0",
         "把上面九個策略的排名平均起來。單一因子都有失靈的時期，綜合起來通常比較穩。",
         "九個策略的百分位排名取平均，最高的 10 檔", "平均排名"),
    ]


def _picks(score: pd.Series) -> pd.Series:
    return score.dropna().sort_values(ascending=False, kind="stable").head(TOP)


def run(prices: pd.DataFrame, grades: pd.DataFrame) -> dict:
    rets = prices.pct_change(fill_method=None)
    end = prices.index[-1]
    start = prices.index[prices.index.searchsorted(end - pd.DateOffset(years=YEARS))]
    me = B.month_ends(prices.index)
    me = me[me >= start - pd.DateOffset(months=2)]     # a little warm-up before the window
    rf = rets["BIL"]
    rules = make_rules(prices, grades)

    def curve(eq):
        eq = eq[start:]
        return eq / eq.iloc[0]

    ew = curve(B.simulate(B.s_equal_weight(prices, me, {}), rets)[0])
    spy = curve(prices["SPY"])
    monthly = lambda e: e.resample("ME").last().pct_change().dropna()
    yearly = lambda e: (lambda y: (y / y.shift(1) - 1).dropna())(e.resample("YE").last())
    ew_m = monthly(ew)

    out, curves, chosen = [], {"ew": ew, "spy": spy}, {}
    for rid, name, kind, fn, unit, desc, rule, label in rules:
        picks_by_date = {}
        for d in me:
            p = {s: 1 / TOP for s in _picks(fn(d)).index}
            if len(p) < TOP:           # not enough qualifying stocks: the empty slots wait in T-bills
                p["BIL"] = (TOP - len(p)) / TOP
            picks_by_date[d] = p
        eq_full, to = B.simulate(B._equal_weight(picks_by_date, STOCKS + ["BIL"]), rets, cost_bps=COST_BPS)
        eq = curve(eq_full)
        m = B.metrics(eq, rf)
        em = monthly(eq)
        now, prev = _picks(fn(end)), set(picks_by_date[me[-1]])
        chosen[rid] = list(now.index)
        out.append({
            "id": rid, "name": name, "kind": kind, "desc": desc, "rule": rule,
            "unit": unit, "label": label,
            "metrics": m,
            "excess": m["cagr"] - B.metrics(ew, rf)["cagr"],
            "beat_months": float((em > ew_m.reindex(em.index)).mean()),
            "yearly": {str(d.year): round(float(v), 4) for d, v in yearly(eq).items()},
            "turnover": float(to[start:].sum() / YEARS),
            "picks": [{"t": t, "v": float(v), "new": t not in prev} for t, v in now.items()],
        })
        curves[rid] = eq

    votes = {}
    for rid, ts in chosen.items():
        if rid == "combo":
            continue
        for t in ts:
            votes.setdefault(t, []).append(rid)
    consensus = sorted(({"t": t, "n": len(v), "by": v, "combo": t in chosen["combo"]}
                        for t, v in votes.items()), key=lambda r: (-r["n"], r["t"]))

    eqdf = pd.DataFrame(curves)
    wk = eqdf.resample("W-FRI").last().dropna(how="all")
    wk.index = [min(d, end) for d in wk.index]
    bench = {k: {"metrics": B.metrics(curves[k], rf),
                 "yearly": {str(d.year): round(float(v), 4) for d, v in yearly(curves[k]).items()}}
             for k in ("ew", "spy")}
    return {
        "start": start.strftime("%Y-%m-%d"), "end": end.strftime("%Y-%m-%d"),
        "last_rebalance": me[-1].strftime("%Y-%m-%d"), "years": YEARS, "top": TOP,
        "cost_bps": COST_BPS,
        "dates": [d.strftime("%Y-%m-%d") for d in wk.index],
        "equity": {k: [round(float(v) * 100, 2) for v in wk[k]] for k in wk},
        "bench": bench, "strategies": out, "consensus": consensus,
    }


if __name__ == "__main__":
    from . import analysts as A
    from .fetch import CACHE
    p = pd.read_pickle(CACHE / "prices.pkl")
    r = run(p, A.all_grades(pd.read_pickle(CACHE / "analysts.pkl")))
    print(f"{r['start']} -> {r['end']}   EW {r['bench']['ew']['metrics']['cagr']:.1%}  SPY {r['bench']['spy']['metrics']['cagr']:.1%}")
    for s in r["strategies"]:
        m = s["metrics"]
        print(f"{s['id']:9s} CAGR {m['cagr']:6.1%} ex {s['excess']:+6.1%} Sh {m['sharpe']:.2f} MDD {m['mdd']:6.1%} "
              f"beat {s['beat_months']:.0%} TO {s['turnover']:.0%}  {' '.join(x['t'] for x in s['picks'])}")
    print([(c["t"], c["n"]) for c in r["consensus"][:12]])
