"""Strategy definitions and a daily-resolution portfolio simulator."""
import numpy as np
import pandas as pd

from .config import BACKTEST_YEARS, COST_BPS, SECTOR_ETFS, STOCKS

TOP_K = 10  # number of stocks held by the stock-selection strategies


# ----------------------------------------------------------------------------- engine
def month_ends(index: pd.DatetimeIndex) -> pd.DatetimeIndex:
    """Last trading day of each *completed* month."""
    s = pd.Series(index, index=index)
    me = pd.DatetimeIndex(s.groupby([index.year, index.month]).last().values)
    last = me[-1]
    if (last + pd.offsets.BDay(1)).month == last.month:  # final month still in progress
        me = me[:-1]
    return me


def simulate(targets: pd.DataFrame, rets: pd.DataFrame, cost_bps: float = COST_BPS,
             lag: int = 1):
    """Simulate a portfolio.

    `targets` rows are weights decided using data up to that row's close. They are traded at the
    NEXT trading day's close (lag=1, no look-ahead) and weights drift in between. lag=0 trades
    at the signal's own close, for rules that can be evaluated just before the bell.
    Returns (daily equity series, daily turnover series).
    """
    cols = list(targets.columns)
    R = rets[cols].fillna(0.0).values
    idx = rets.index
    sig_pos = idx.searchsorted(targets.index)
    exec_at = {p + lag: i for i, p in enumerate(sig_pos) if p + lag < len(idx)}
    T = targets.values
    w = np.zeros(len(cols))
    value = 1.0
    eq = np.full(len(idx), np.nan)
    to = np.zeros(len(idx))
    started = False
    for i in range(len(idx)):
        if started:
            pr = float(w @ R[i])
            value *= 1 + pr
            w = w * (1 + R[i]) / (1 + pr)
        if i in exec_at:
            tgt = T[exec_at[i]]
            turn = float(np.abs(tgt - w).sum())
            if started:
                value *= 1 - turn * cost_bps / 1e4
                to[i] = turn / 2  # one-way turnover as fraction of portfolio
            w = tgt.copy()
            started = True
        if started:
            eq[i] = value
    return pd.Series(eq, index=idx).dropna(), pd.Series(to, index=idx)


def _equal_weight(picks_by_date: dict, columns: list) -> pd.DataFrame:
    df = pd.DataFrame(0.0, index=list(picks_by_date), columns=columns)
    for d, picks in picks_by_date.items():
        for sym, wt in picks.items():
            df.at[d, sym] += wt
    return df


# ------------------------------------------------------------------------- strategies
def s_buy_hold(sym):
    def f(px, me, ctx):
        return pd.DataFrame({sym: [1.0]}, index=[me[0]])
    return f


def s_static(weights: dict):
    def f(px, me, ctx):
        return pd.DataFrame([weights] * len(me), index=me)
    return f


def s_trend(px, me, ctx):
    """SPY when above its 200-day average at month end, otherwise short-term Treasuries."""
    sma = px["SPY"].rolling(200).mean()
    on = (px["SPY"] > sma).loc[me]
    return pd.DataFrame({"SPY": on.astype(float), "SHY": (~on).astype(float)}, index=me)


def s_dual_momentum(px, me, ctx):
    """Antonacci GEM: best of SPY/EFA by 12-month return if it beats T-bills, else bonds."""
    pm = px.loc[me, ["SPY", "EFA", "BIL", "AGG"]]
    r12 = pm / pm.shift(12) - 1
    picks = {}
    for d in me[12:]:
        r = r12.loc[d]
        if r["SPY"] > r["BIL"]:
            picks[d] = {"SPY" if r["SPY"] >= r["EFA"] else "EFA": 1.0}
        else:
            picks[d] = {"AGG": 1.0}
    return _equal_weight(picks, ["SPY", "EFA", "AGG"])


def s_sector_rotation(px, me, ctx):
    """Top 3 sector ETFs by 6-month return, equal weight."""
    pm = px.loc[me, SECTOR_ETFS]
    r6 = pm / pm.shift(6) - 1
    picks = {}
    for d in me[6:]:
        top = r6.loc[d].dropna().nlargest(3).index
        picks[d] = {s: 1 / 3 for s in top}
    return _equal_weight(picks, SECTOR_ETFS)


def s_stock_momentum(px, me, ctx):
    """Top stocks by 12-1 month momentum (skip the most recent month), equal weight."""
    pm = px.loc[me, STOCKS]
    mom = pm.shift(1) / pm.shift(12) - 1
    picks = {}
    for d in me[12:]:
        top = mom.loc[d].dropna().nlargest(TOP_K).index
        picks[d] = {s: 1 / TOP_K for s in top}
    return _equal_weight(picks, STOCKS)


def s_low_vol(px, me, ctx):
    """Lowest 1-year realised volatility stocks, equal weight."""
    vol = px[STOCKS].pct_change(fill_method=None).rolling(252, min_periods=200).std()
    picks = {}
    for d in me[12:]:
        low = vol.loc[d].dropna().nsmallest(TOP_K).index
        picks[d] = {s: 1 / TOP_K for s in low}
    return _equal_weight(picks, STOCKS)


def s_equal_weight(px, me, ctx):
    picks = {}
    for d in me:
        avail = px.loc[d, STOCKS].dropna().index
        picks[d] = {s: 1 / len(avail) for s in avail}
    return _equal_weight(picks, STOCKS)


def s_analyst_upgrades(px, me, ctx):
    """Stocks with the most net upgrades over the trailing 90 days; empty slots sit in SPY."""
    g = ctx["grades"]
    g = g[g["direction"] != 0]
    picks = {}
    for d in me:
        w = g[(g["date"] > d - pd.Timedelta(days=90)) & (g["date"] <= d)]
        net = w.groupby("ticker")["direction"].sum()
        net = net[(net > 0) & net.index.isin(px.loc[d, STOCKS].dropna().index)]
        top = net.sort_values(ascending=False, kind="stable").head(TOP_K).index
        p = {s: 1 / TOP_K for s in top}
        if len(top) < TOP_K:
            p["SPY"] = (TOP_K - len(top)) / TOP_K
        picks[d] = p
    return _equal_weight(picks, STOCKS + ["SPY"])


def s_rsi2(px, me, ctx):
    """Connors RSI(2) dip buying on SPY: enter when RSI(2)<10 above the 200-day average,
    exit when price closes above its 5-day average. Cash (T-bills) otherwise."""
    p = px["SPY"]
    delta = p.diff()
    up = delta.clip(lower=0).ewm(alpha=0.5, adjust=False).mean()
    dn = (-delta.clip(upper=0)).ewm(alpha=0.5, adjust=False).mean()
    rsi = 100 - 100 / (1 + up / dn.replace(0, np.nan))
    sma200, sma5 = p.rolling(200).mean(), p.rolling(5).mean()
    rows, dates, holding, prev = [], [], False, None
    for d in p.index[200:]:
        if not holding and rsi[d] < 10 and p[d] > sma200[d]:
            holding = True
        elif holding and p[d] > sma5[d]:
            holding = False
        if holding != prev:
            dates.append(d)
            rows.append({"SPY": float(holding), "BIL": float(not holding)})
            prev = holding
    return pd.DataFrame(rows, index=dates)


STRATEGIES = [
    # id, name, category, fn, description, rule
    ("spy", "S&P 500 買進持有", "基準", s_buy_hold("SPY"),
     "大盤基準：買進 SPY 後不動。所有策略都應該跟它比較。", "100% SPY，不再平衡"),
    ("qqq", "Nasdaq 100 買進持有", "基準", s_buy_hold("QQQ"),
     "科技股為主的大盤基準。", "100% QQQ，不再平衡"),
    ("ew", "股票池等權重", "基準", s_equal_weight,
     "把本站追蹤的全部個股等權重持有。選股策略應該跟這條線比，因為股票池本身就帶有存活者偏差。",
     "所有個股等權重，每月再平衡"),
    ("6040", "60/40 股債配置", "資產配置", s_static({"SPY": 0.6, "IEF": 0.4}),
     "經典的股債平衡組合，用中期公債降低波動。", "60% SPY + 40% IEF，每月再平衡"),
    ("allweather", "全天候組合", "資產配置",
     s_static({"SPY": 0.30, "TLT": 0.40, "IEF": 0.15, "GLD": 0.075, "DBC": 0.075}),
     "Ray Dalio 的全天候概念：分散到股票、長短債、黃金與商品，目標是任何景氣環境都撐得住。",
     "30% SPY / 40% TLT / 15% IEF / 7.5% GLD / 7.5% DBC，每月再平衡"),
    ("trend", "200 日均線趨勢跟隨", "趨勢", s_trend,
     "月底檢查 SPY 是否站上 200 日均線：在上方持有股票，跌破就轉進短期公債，目的是避開大空頭。",
     "月底 SPY > 200 日均線 → SPY，否則 → SHY"),
    ("gem", "雙動能 (GEM)", "趨勢", s_dual_momentum,
     "Gary Antonacci 的 Global Equities Momentum：比較美股與海外股票的 12 個月報酬，強者勝出；"
     "若連國庫券都贏不了就退守債券。",
     "12 個月報酬：SPY > BIL 時持有 SPY/EFA 較強者，否則持有 AGG"),
    ("sector", "類股動能輪動", "動能", s_sector_rotation,
     "每月買進過去 6 個月表現最強的 3 檔 SPDR 類股 ETF。", "11 檔類股 ETF 取 6 個月報酬前 3 名，等權重"),
    ("mom", "個股動能 (12-1)", "選股", s_stock_momentum,
     "學術界最經典的動能因子：買進過去 12 個月（跳過最近 1 個月）漲最多的 10 檔個股。",
     "股票池中 12-1 個月動能前 10 名，等權重，每月換股"),
    ("lowvol", "低波動選股", "選股", s_low_vol,
     "低波動異常：持有過去一年波動最小的 10 檔個股，通常跌得少、長期報酬不差。",
     "股票池中 252 日波動率最低 10 檔，等權重，每月換股"),
    ("analyst", "分析師升評動能", "選股", s_analyst_upgrades,
     "跟著分析師走：買進近 90 天「升評 − 降評」淨次數最多的個股。"
     "評等資料在 2019 年以前不完整，早期多半停在 SPY，請以近 5 年績效為準。",
     "近 90 天淨升評數前 10 名（需 > 0），不足的部位放 SPY，每月換股"),
    ("rsi2", "RSI(2) 逢低買進", "均值回歸", s_rsi2,
     "Larry Connors 的短線均值回歸：多頭趨勢中 SPY 急跌時買進，反彈就賣，其餘時間持有國庫券。",
     "SPY 在 200 日均線上且 RSI(2) < 10 買進；收盤站上 5 日均線賣出（以訊號當日收盤價成交）"),
]


# Strategies whose signal is tradable at the same close (intraday rule known before the bell).
LAGS = {"rsi2": 0}


# ---------------------------------------------------------------------------- metrics
def metrics(eq: pd.Series, rf: pd.Series) -> dict:
    r = eq.pct_change().dropna()
    if len(r) < 20:
        return {}
    years = (eq.index[-1] - eq.index[0]).days / 365.25
    cagr = (eq.iloc[-1] / eq.iloc[0]) ** (1 / years) - 1
    ex = r - rf.reindex(r.index).fillna(0)
    vol = r.std() * np.sqrt(252)
    downside = np.sqrt((np.minimum(ex, 0) ** 2).mean()) * np.sqrt(252)
    dd = eq / eq.cummax() - 1
    mdd = dd.min()
    monthly = eq.resample("ME").last().pct_change().dropna()
    return {
        "total": float(eq.iloc[-1] / eq.iloc[0] - 1),
        "cagr": float(cagr), "vol": float(vol),
        "sharpe": float(ex.mean() * 252 / vol) if vol > 0 else None,
        "sortino": float(ex.mean() * 252 / downside) if downside > 0 else None,
        "mdd": float(mdd), "calmar": float(cagr / -mdd) if mdd < 0 else None,
        "win_months": float((monthly > 0).mean()) if len(monthly) else None,
        "worst_month": float(monthly.min()) if len(monthly) else None,
    }


def run_all(prices: pd.DataFrame, grades: pd.DataFrame) -> dict:
    rets = prices.pct_change(fill_method=None)
    me = month_ends(prices.index)
    end = prices.index[-1]
    start = prices.index[prices.index.searchsorted(end - pd.DateOffset(years=BACKTEST_YEARS))]
    rf = rets["BIL"]
    ctx = {"grades": grades}
    windows = {"10y": start, "5y": end - pd.DateOffset(years=5),
               "3y": end - pd.DateOffset(years=3), "1y": end - pd.DateOffset(years=1)}

    out, curves = [], {}
    for sid, name, cat, fn, desc, rule in STRATEGIES:
        targets = fn(prices, me, ctx)
        lag = LAGS.get(sid, 1)
        eq_full, to = simulate(targets, rets, lag=lag)
        eq = eq_full[start:]
        if eq.index[0] != start:
            raise RuntimeError(f"{sid}: equity starts {eq.index[0].date()}, expected {start.date()}")
        eq = eq / eq.iloc[0]
        latest = targets.iloc[-1]
        asof = end if sid in ("spy", "qqq", "rsi2") else targets.index[-1]
        holdings = {k: round(float(v), 4) for k, v in latest[latest > 1e-9]
                    .sort_values(ascending=False).items()}
        yearly = eq.resample("YE").last()
        yr = (yearly / yearly.shift(1) - 1).dropna()  # drops the partial first year
        out.append({
            "id": sid, "name": name, "category": cat, "desc": desc, "rule": rule,
            "metrics": {k: metrics(eq[s:], rf) for k, s in windows.items()},
            "yearly": {str(d.year): round(float(v), 4) for d, v in yr.items()},
            "turnover": float(to[start:].sum() / BACKTEST_YEARS),
            "holdings": holdings,
            "holdings_asof": asof.strftime("%Y-%m-%d"),
        })
        curves[sid] = eq

    eqdf = pd.DataFrame(curves)
    wk = eqdf.resample("W-FRI").last().dropna(how="all")
    wk.index = [min(d, end) for d in wk.index]
    # Drawdown per window from daily data (weekly minimum), aligned to the tail of `dates`.
    drawdown = {}
    for k, s in windows.items():
        e = eqdf[s:]
        wdd = (e / e.cummax() - 1).resample("W-FRI").min().dropna(how="all")
        drawdown[k] = {c: [round(float(v) * 100, 2) for v in wdd[c]] for c in wdd}
    return {
        "start": start.strftime("%Y-%m-%d"), "end": end.strftime("%Y-%m-%d"),
        "cost_bps": COST_BPS, "top_k": TOP_K,
        "dates": [d.strftime("%Y-%m-%d") for d in wk.index],
        "equity": {k: [round(float(v) * 100, 2) for v in wk[k]] for k in wk},
        "drawdown": drawdown,
        "strategies": out,
    }
