"""Download prices and analyst data from Yahoo Finance into data/cache/."""
import pickle
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd
import yfinance as yf

from .config import ETFS, PRICE_START, STOCKS

CACHE = Path(__file__).resolve().parent.parent / "data" / "cache"

INFO_KEYS = [
    "shortName", "sector", "industry", "marketCap", "currentPrice", "trailingPE", "forwardPE",
    "targetMeanPrice", "targetMedianPrice", "targetHighPrice", "targetLowPrice",
    "numberOfAnalystOpinions", "recommendationMean", "recommendationKey",
    "fiftyTwoWeekHigh", "fiftyTwoWeekLow", "dividendYield", "beta",
]


def fetch_prices() -> pd.DataFrame:
    tickers = STOCKS + ETFS
    raw = yf.download(tickers, start=PRICE_START, auto_adjust=True, progress=False, threads=True)
    close = raw["Close"].dropna(how="all")
    # drop a trailing partial row (market open / not all tickers reported yet)
    while len(close) and close.iloc[-1].isna().mean() > 0.5:
        close = close.iloc[:-1]
    missing = [t for t in tickers if t not in close or close[t].dropna().empty]
    if missing:
        raise RuntimeError(f"no price data for: {missing}")
    return close[tickers]


def _fetch_one(sym: str) -> dict:
    last = None
    for attempt in range(3):
        try:
            t = yf.Ticker(sym)
            info = t.info or {}
            ud = t.upgrades_downgrades
            rec = t.recommendations
            rev = t.eps_revisions
            return {
                "info": {k: info.get(k) for k in INFO_KEYS},
                "grades": ud.reset_index() if ud is not None else pd.DataFrame(),
                "rec": rec if rec is not None else pd.DataFrame(),
                "eps_rev": rev if rev is not None else pd.DataFrame(),
            }
        except Exception as e:  # network / rate limit: back off and retry
            last = e
            time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"analyst fetch failed for {sym}: {last}")


def fetch_analysts() -> dict:
    with ThreadPoolExecutor(max_workers=6) as ex:
        return dict(zip(STOCKS, ex.map(_fetch_one, STOCKS)))


def main():
    CACHE.mkdir(parents=True, exist_ok=True)
    prices = fetch_prices()
    prices.to_pickle(CACHE / "prices.pkl")
    print(f"prices: {prices.shape}, {prices.index[0].date()} -> {prices.index[-1].date()}")
    analysts = fetch_analysts()
    with open(CACHE / "analysts.pkl", "wb") as f:
        pickle.dump(analysts, f)
    n = sum(len(v["grades"]) for v in analysts.values())
    print(f"analysts: {len(analysts)} tickers, {n} rating records")


if __name__ == "__main__":
    main()
