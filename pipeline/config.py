"""Universe and global settings."""

# Large-cap US stocks across all 11 GICS sectors (today's constituents -> survivorship bias,
# see README / site notes).
STOCKS = [
    # Tech / communication
    "AAPL", "MSFT", "NVDA", "GOOGL", "AMZN", "META", "AVGO", "TSLA", "ORCL", "CRM",
    "ADBE", "AMD", "INTC", "CSCO", "QCOM", "TXN", "IBM", "NFLX", "DIS", "CMCSA",
    "T", "VZ", "PLTR", "UBER", "NOW", "MU", "AMAT",
    # Financials
    "JPM", "BAC", "WFC", "GS", "MS", "C", "BLK", "AXP", "V", "MA", "BRK-B", "SCHW",
    # Health care
    "LLY", "UNH", "JNJ", "MRK", "ABBV", "PFE", "TMO", "ABT", "AMGN", "ISRG",
    # Consumer
    "WMT", "COST", "HD", "MCD", "NKE", "SBUX", "LOW", "PG", "KO", "PEP", "PM", "BKNG",
    # Industrials / energy / materials / utilities / real estate
    "CAT", "BA", "GE", "HON", "UPS", "RTX", "DE", "LMT",
    "XOM", "CVX", "COP", "LIN", "NEE", "SO", "AMT", "PLD",
]

SECTOR_ETFS = ["XLK", "XLF", "XLV", "XLY", "XLP", "XLE", "XLI", "XLB", "XLU", "XLRE", "XLC"]
ASSET_ETFS = ["SPY", "QQQ", "IWM", "EFA", "EEM", "AGG", "IEF", "TLT", "SHY", "BIL", "GLD", "DBC"]
ETFS = ASSET_ETFS + SECTOR_ETFS

PRICE_START = "2014-06-01"   # extra history for 12-month lookbacks
BACKTEST_YEARS = 10
COST_BPS = 10                # one-way transaction cost per unit of turnover
