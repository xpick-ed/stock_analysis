"""Which stocks the 股癌 (Gooaye) podcast talked about, from a fan-made transcript archive.

Source: https://whatmkreallysaid.com — unofficial, AI-transcribed, non-commercial use only; its
robots.txt allows crawling. We keep only: episode number, date, title, which tickers were named,
how often, and one short quote per ticker, always linking back to the source page. Full transcripts
are never stored or republished.

This is keyword matching, not understanding: it says a stock was *mentioned*, not whether the host
was bullish or bearish.
"""
import html
import os
import json
import re
import time
import urllib.request
from pathlib import Path

from .config import STOCKS

BASE = "https://whatmkreallysaid.com"
UA = "personal-research-site"
OUT = Path(__file__).resolve().parent.parent / "site" / "data" / "gooaye.json"
KEEP = 40            # most recent episodes shown on the site
DELAY = 1.0          # seconds between requests: be gentle with a volunteer-run site
SNIPPET = 80         # max characters quoted per ticker per episode

# ticker -> names to look for. Latin names match case-insensitively on word boundaries, Chinese
# names as substrings. Short or ambiguous tickers (T, V, C, MA...) are matched by name only.
ALIASES = {
    "AAPL": ["蘋果", "Apple", "AAPL"], "MSFT": ["微軟", "Microsoft", "MSFT"],
    "NVDA": ["輝達", "NVIDIA", "NVDA"], "GOOGL": ["谷歌", "Google", "Alphabet", "GOOGL"],
    "AMZN": ["亞馬遜", "Amazon", "AWS", "AMZN"], "META": ["Meta", "臉書", "Facebook"],
    "AVGO": ["博通", "Broadcom", "AVGO"], "TSLA": ["特斯拉", "Tesla", "TSLA"],
    "ORCL": ["甲骨文", "Oracle", "ORCL"], "CRM": ["Salesforce"], "ADBE": ["Adobe"],
    "AMD": ["AMD", "(?<!美)超微"], "INTC": ["英特爾", "Intel", "INTC"], "CSCO": ["思科", "Cisco"],
    "QCOM": ["高通", "Qualcomm"], "TXN": ["德儀", "德州儀器"], "IBM": ["IBM"],
    "NFLX": ["Netflix", "網飛"], "DIS": ["迪士尼", "Disney"], "CMCSA": ["Comcast"],
    "T": ["AT&T"], "VZ": ["Verizon"], "PLTR": ["Palantir", "PLTR"], "UBER": ["Uber"],
    "NOW": ["ServiceNow"], "MU": ["美光", "Micron"], "AMAT": ["應材", "應用材料", "AMAT"],
    "JPM": ["摩根大通", "小摩", "JPMorgan", "JP Morgan"], "BAC": ["美國銀行", "美銀"],
    "WFC": ["富國銀行"], "GS": ["高盛"], "MS": ["摩根士丹利", "大摩"], "C": ["花旗"],
    "BLK": ["貝萊德", "BlackRock"], "AXP": ["美國運通"], "V": ["Visa"],
    "MA": ["Mastercard", "萬事達"], "BRK-B": ["波克夏"], "SCHW": ["嘉信"],
    "LLY": ["禮來"], "UNH": ["聯合健康", "UnitedHealth"], "JNJ": ["嬌生"], "MRK": ["默克", "默沙東"],
    "ABBV": ["艾伯維"], "PFE": ["輝瑞"], "TMO": ["賽默飛"], "ABT": ["亞培"], "AMGN": ["安進"],
    "ISRG": ["直覺外科", "達文西手術"], "WMT": ["沃爾瑪", "Walmart"], "COST": ["好市多", "Costco"],
    "HD": ["家得寶", "Home Depot"],
    "PG": ["寶僑", "P&G"],
    "BKNG": ["Booking"], "CAT": ["開拓重工", "Caterpillar"], "BA": ["波音"],
    "GE": ["奇異", "GE Aerospace"], "HON": ["漢威", "Honeywell"], "RTX": ["雷神"],
    "DE": ["強鹿", "John Deere"], "LMT": ["洛克希德", "洛馬"], "XOM": ["埃克森", "Exxon"],
    "CVX": ["雪佛龍"], "COP": ["康菲"], "LIN": ["林德"], "NEE": ["NextEra"],
    # frequently discussed names outside the site's stock universe (shown, but not linked)
    "TSM": ["台積電", "TSMC"], "ASML": ["艾司摩爾", "ASML"], "ARM": ["安謀", "Arm Holdings"],
    "SMCI": ["美超微", "Supermicro"], "CRWV": ["CoreWeave"], "MRVL": ["邁威爾", "Marvell"],
    "DELL": ["戴爾", "Dell"], "LRCX": ["科林研發", "Lam Research"], "KLAC": ["科磊"],
    "ANET": ["Arista"], "VRT": ["Vertiv"], "COIN": ["Coinbase"], "MSTR": ["微策略", "MicroStrategy"],
    "HOOD": ["Robinhood"], "RKLB": ["Rocket Lab"], "APP": ["AppLovin"], "SNOW": ["Snowflake"],
}
# Everyday brands that come up in chit-chat: need more hits before we call it a stock discussion.
# Pure consumer brands he mentions as a shopper, not an investor (McDonald's, Starbucks, Nike,
# Coca-Cola, Pepsi, UPS) are left out of ALIASES altogether.
NOISY = {"AAPL", "GOOGL", "META", "COST", "DIS", "NFLX", "UBER", "V", "BKNG", "AMZN", "HD", "WMT", "DELL"}
MIN_HITS, MIN_HITS_NOISY = 2, 4


def _pattern(alias: str) -> re.Pattern:
    if alias.startswith("(?"):
        return re.compile(alias)
    if re.search(r"[A-Za-z]", alias):
        return re.compile(rf"(?<![A-Za-z0-9]){re.escape(alias)}(?![A-Za-z0-9])", re.I)
    return re.compile(re.escape(alias))


PATTERNS = {t: [_pattern(a) for a in al] for t, al in ALIASES.items()}


def _get(url: str) -> str:
    last = None
    for attempt in range(3):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.read().decode("utf-8", "replace")
        except Exception as e:
            last = e
            time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"request failed: {url}: {last}")


def episode_index() -> list:
    """[(number, date)] from the sitemap, newest first."""
    xml = _get(f"{BASE}/sitemap.xml")
    found = re.findall(r"<loc>[^<]*/episodes_static/ep(\d+)</loc>\s*(?:<lastmod>([^<]+)</lastmod>)?", xml)
    return sorted(((int(n), d[:10] if d else None) for n, d in found), reverse=True)


def parse_episode(page: str) -> tuple:
    """Return (title, transcript text without the sponsor section)."""
    m = re.search(r"<h1>(.*?)</h1>", page, re.S)
    title = html.unescape(re.sub(r"<[^>]+>", "", m.group(1))).strip() if m else ""
    title = re.sub(r"^EP\d+\s*[-–]\s*", "", title)
    m = re.search(r'<div class="transcript">(.*?)</div>\s*</article>', page, re.S)
    if not m:
        raise RuntimeError("transcript block not found")
    text = html.unescape(re.sub(r"<br\s*/?>", "\n", m.group(1)))
    text = re.sub(r"<[^>]+>", "", text)
    # drop the sponsor read: from a "## 贊助..." heading to the next "## " heading
    text = re.sub(r"^##\s*贊助.*?(?=^##\s)", "", text, flags=re.S | re.M)
    return title, text


def find_mentions(text: str) -> list:
    sentences = [s.strip() for s in re.split(r"(?<=[。！？!?])|\n", text) if s and s.strip()]
    out = []
    for t, pats in PATTERNS.items():
        hits, quote = 0, None
        for s in sentences:
            if s.startswith("#"):
                continue
            for p in pats:
                ms = list(p.finditer(s))
                if not ms:
                    continue
                hits += len(ms)
                if quote is None:
                    a = max(0, ms[0].start() - SNIPPET // 3)
                    q = s[a:a + SNIPPET]
                    quote = ("…" if a > 0 else "") + q + ("…" if a + SNIPPET < len(s) else "")
        if hits >= (MIN_HITS_NOISY if t in NOISY else MIN_HITS):
            out.append({"t": t, "count": hits, "quote": quote, "tracked": t in STOCKS})
    return sorted(out, key=lambda m: -m["count"])


def main():
    known = {}
    if OUT.exists() and not os.environ.get("GOOAYE_REFRESH"):   # set to re-scan every episode
        known = {e["n"]: e for e in json.loads(OUT.read_text())["episodes"]}
    index = episode_index()[:KEEP]
    episodes = []
    for n, d in index:
        if n in known:
            episodes.append(known[n])
            continue
        url = f"{BASE}/episodes_static/ep{n}"
        try:
            title, text = parse_episode(_get(url))
        except Exception as e:   # skip a broken page rather than lose the whole refresh
            print(f"  EP{n}: FAILED {e}")
            continue
        m = find_mentions(text)
        episodes.append({"n": n, "date": d, "title": title, "url": url, "mentions": m})
        print(f"  EP{n} {d} {title[:24]} -> {', '.join(x['t'] for x in m[:8]) or '(no stocks)'}")
        time.sleep(DELAY)
    if not episodes:
        raise RuntimeError("no episodes fetched")
    episodes.sort(key=lambda e: -e["n"])
    OUT.write_text(json.dumps({"source": BASE, "episodes": episodes}, ensure_ascii=False, separators=(",", ":")))
    print(f"gooaye.json: {len(episodes)} episodes, newest EP{episodes[0]['n']}")


if __name__ == "__main__":
    main()
