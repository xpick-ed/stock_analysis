"""Famous fund managers' US stock holdings from SEC 13F filings (free, official, quarterly).

13F limits worth remembering: filed up to 45 days after quarter end, long US-listed positions
only (no shorts, no cash, no foreign listings), options reported separately and ignored here.
"""
import json
import pickle
import re
import time
import urllib.request
import xml.etree.ElementTree as ET
from datetime import date, datetime

from .fetch import CACHE

# SEC asks automated clients to identify themselves; a generic string, no personal details.
UA = "personal-research-site contact@example.com"
MAX_AGE_DAYS = 200   # skip managers whose latest 13F is older than this (stopped filing)
TOP_N = 15

MANAGERS = [  # (CIK, fund, person, description)
    (1067983, "Berkshire Hathaway", "巴菲特 Warren Buffett", "價值投資的代表，長期持有少數大型股"),
    (1336528, "Pershing Square", "艾克曼 Bill Ackman", "集中持股的行動派投資人"),
    (1536411, "Duquesne Family Office", "朱肯米勒 Stanley Druckenmiller", "總體經濟出身，換股快、敢重押"),
    (1656456, "Appaloosa", "泰珀 David Tepper", "擅長在市場恐慌時逆勢買進"),
    (1709323, "Himalaya Capital", "李彔 Li Lu", "蒙格生前唯一託付資金的經理人"),
    (1350694, "Bridgewater Associates", "達利歐 Ray Dalio 創辦", "全球最大避險基金，全天候策略的發源地"),
    (1697748, "ARK Invest", "伍德 Cathie Wood", "專注破壞式創新的成長股"),
    (1167483, "Tiger Global", "柯爾曼 Chase Coleman", "科技成長股為主的老虎系基金"),
    (1135730, "Coatue Management", "拉豐 Philippe Laffont", "科技股多空基金"),
    (1061768, "Baupost Group", "克拉爾曼 Seth Klarman", "《安全邊際》作者，深度價值投資"),
    (1040273, "Third Point", "勒布 Dan Loeb", "事件驅動與行動派投資"),
    (1029160, "Soros Fund Management", "索羅斯家族辦公室", "總體經濟投資的傳奇"),
    (1103804, "Viking Global", "哈佛森 Andreas Halvorsen", "老虎系多空基金，基本面選股"),
    (1112520, "Akre Capital", "艾克雷 Chuck Akre", "長期持有高品質複利型公司"),
]

# 13F issuer names are abbreviated inconsistently, so universe tickers are matched by name prefix
# (after upper-casing and stripping punctuation).
NAME_PREFIX = {
    "AAPL": ["APPLE INC"], "MSFT": ["MICROSOFT CORP"], "NVDA": ["NVIDIA CORP", "NVIDIA CORPORATION"], "GOOGL": ["ALPHABET INC"],
    "AMZN": ["AMAZON COM INC", "AMAZONCOM INC"], "META": ["META PLATFORMS INC"], "AVGO": ["BROADCOM INC"],
    "TSLA": ["TESLA INC"], "ORCL": ["ORACLE CORP"], "CRM": ["SALESFORCE INC", "SALESFORCE COM INC"], "ADBE": ["ADOBE INC"],
    "AMD": ["ADVANCED MICRO DEVICES INC"], "INTC": ["INTEL CORP"], "CSCO": ["CISCO SYS INC", "CISCO SYSTEMS INC"],
    "QCOM": ["QUALCOMM INC"], "TXN": ["TEXAS INSTRS INC", "TEXAS INSTRUMENTS INC"], "IBM": ["INTERNATIONAL BUSINESS MACHS", "INTERNATIONAL BUSINESS MACHINES"],
    "NFLX": ["NETFLIX INC"], "DIS": ["DISNEY WALT CO", "WALT DISNEY CO"], "CMCSA": ["COMCAST CORP"],
    "T": ["AT&T INC"], "VZ": ["VERIZON COMMUNICATIONS INC"], "PLTR": ["PALANTIR TECHNOLOGIES INC"], "UBER": ["UBER TECHNOLOGIES INC"],
    "NOW": ["SERVICENOW INC"], "MU": ["MICRON TECHNOLOGY INC"], "AMAT": ["APPLIED MATLS INC", "APPLIED MATERIALS INC"],
    "JPM": ["JPMORGAN CHASE & CO", "JPMORGAN CHASE CO"], "BAC": ["BANK AMER CORP", "BANK OF AMER CORP", "BANK AMERICA CORP", "BANK OF AMERICA CORP"],
    "WFC": ["WELLS FARGO & CO", "WELLS FARGO CO"], "GS": ["GOLDMAN SACHS GROUP INC"], "MS": ["MORGAN STANLEY"],
    "C": ["CITIGROUP INC"], "BLK": ["BLACKROCK INC"], "AXP": ["AMERICAN EXPRESS CO", "AMERN EXPRESS CO"],
    "V": ["VISA INC"], "MA": ["MASTERCARD INC", "MASTERCARD INCORPORATED"], "BRK-B": ["BERKSHIRE HATHAWAY INC"],
    "SCHW": ["SCHWAB CHARLES CORP", "CHARLES SCHWAB CORP"],
    "LLY": ["LILLY ELI & CO", "ELI LILLY & CO", "LILLY ELI CO", "ELI LILLY CO"], "UNH": ["UNITEDHEALTH GROUP INC"], "JNJ": ["JOHNSON & JOHNSON"],
    "MRK": ["MERCK & CO INC", "MERCK CO INC"], "ABBV": ["ABBVIE INC"], "PFE": ["PFIZER INC"], "TMO": ["THERMO FISHER SCIENTIFIC INC"],
    "ABT": ["ABBOTT LABS", "ABBOTT LABORATORIES"], "AMGN": ["AMGEN INC"], "ISRG": ["INTUITIVE SURGICAL INC"],
    "WMT": ["WALMART INC"], "COST": ["COSTCO WHSL CORP", "COSTCO WHOLESALE CORP", "COSTCO WHOLESALE CORPORATION"], "HD": ["HOME DEPOT INC"], "MCD": ["MCDONALDS CORP"],
    "NKE": ["NIKE INC"], "SBUX": ["STARBUCKS CORP"], "LOW": ["LOWES COS INC", "LOWES COMPANIES INC"],
    "PG": ["PROCTER & GAMBLE CO", "PROCTER AND GAMBLE CO", "PROCTER GAMBLE CO"], "KO": ["COCA COLA CO", "COCA-COLA CO"], "PEP": ["PEPSICO INC"],
    "PM": ["PHILIP MORRIS INTL INC", "PHILIP MORRIS INTERNATIONAL INC"], "BKNG": ["BOOKING HOLDINGS INC", "BOOKING HLDGS INC"],
    "CAT": ["CATERPILLAR INC"], "BA": ["BOEING CO"], "GE": ["GE AEROSPACE", "GENERAL ELECTRIC CO"],
    "HON": ["HONEYWELL INTL INC", "HONEYWELL INTERNATIONAL INC"], "UPS": ["UNITED PARCEL SERVICE INC"], "RTX": ["RTX CORP", "RTX CORPORATION"], "DE": ["DEERE & CO", "DEERE CO"],
    "LMT": ["LOCKHEED MARTIN CORP"], "XOM": ["EXXON MOBIL CORP", "EXXONMOBIL HOLDINGS CORP"], "CVX": ["CHEVRON CORP", "CHEVRON CORPORATION"], "COP": ["CONOCOPHILLIPS"],
    "LIN": ["LINDE PLC"], "NEE": ["NEXTERA ENERGY INC"], "SO": ["SOUTHERN CO"],
    "AMT": ["AMERICAN TOWER CORP", "AMERN TOWER CORP"], "PLD": ["PROLOGIS INC"],
}


def _norm(name: str) -> str:
    n = re.sub(r"\(THE\)", " ", name.upper())
    n = re.sub(r"\s+", " ", re.sub(r"[.,']", "", n)).strip()
    return re.sub(r"( (NEW|DEL))+$", "", n)


def match_ticker(issuer: str):
    n = _norm(issuer)
    for t, prefixes in NAME_PREFIX.items():
        for p in prefixes:
            p = _norm(p)
            # whole-word prefix: "COCA COLA CO" must not match "COCA COLA CONS INC"
            if n == p or n.startswith(p + " "):
                return t
    return None


def _get(url: str) -> bytes:
    last = None
    for attempt in range(3):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=30) as r:
                data = r.read()
            time.sleep(0.15)  # stay well under SEC's 10 requests/second limit
            return data
        except Exception as e:
            last = e
            time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"SEC request failed: {url}: {last}")


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def parse_infotable(xml: bytes) -> dict:
    """Aggregate a 13F information table by CUSIP (share positions only, options skipped)."""
    out = {}
    for row in ET.fromstring(xml).iter():
        if _local(row.tag) != "infoTable":
            continue
        f = {}
        for el in row.iter():
            f[_local(el.tag)] = (el.text or "").strip()
        if f.get("putCall"):
            continue
        if f.get("sshPrnamtType", "SH") != "SH":
            continue  # bonds reported by principal amount
        cusip = f.get("cusip", "").upper()
        h = out.setdefault(cusip, {"name": f.get("nameOfIssuer", ""), "value": 0.0, "shares": 0.0})
        h["value"] += float(f.get("value") or 0)
        h["shares"] += float(f.get("sshPrnamt") or 0)
    # Values are meant to be in dollars (since 2023) but some filers still report thousands:
    # detect it from the implied share price.
    px = sorted(h["value"] / h["shares"] for h in out.values() if h["shares"] > 0 and h["value"] > 0)
    if px and px[len(px) // 2] < 1.0:
        for h in out.values():
            h["value"] *= 1000
    return out


def fetch_filing(cik: int, accession: str) -> dict:
    base = f"https://www.sec.gov/Archives/edgar/data/{cik}/{accession.replace('-', '')}"
    idx = json.loads(_get(f"{base}/index.json"))
    names = [i["name"] for i in idx["directory"]["item"]]
    xmls = [n for n in names if n.lower().endswith(".xml") and "primary_doc" not in n.lower()]
    for n in xmls:
        table = parse_infotable(_get(f"{base}/{n}"))
        if table:
            return table
    raise RuntimeError(f"no information table in {base}")


def fetch_manager(cik: int) -> dict | None:
    sub = json.loads(_get(f"https://data.sec.gov/submissions/CIK{cik:010d}.json"))
    r = sub["filings"]["recent"]
    filings = [(d, a, p) for f, d, a, p in
               zip(r["form"], r["filingDate"], r["accessionNumber"], r["reportDate"]) if f == "13F-HR"]
    if not filings:
        return None
    filed, acc, period = filings[0]
    if (date.today() - datetime.strptime(filed, "%Y-%m-%d").date()).days > MAX_AGE_DAYS:
        return None
    cur = fetch_filing(cik, acc)
    prev = fetch_filing(cik, filings[1][1]) if len(filings) > 1 else {}
    return {"filed": filed, "period": period, "cur": cur, "prev": prev,
            "prev_period": filings[1][2] if len(filings) > 1 else None}


def _merge_classes(table: dict) -> dict:
    """Combine share classes of the same universe company (GOOG + GOOGL) into one position."""
    out = {}
    for cusip, h in table.items():
        key = match_ticker(h["name"]) or cusip
        o = out.setdefault(key, {"name": h["name"], "value": 0.0, "shares": 0.0})
        o["value"] += h["value"]
        o["shares"] += h["shares"]
    return out


def summarize(raw: dict) -> dict:
    """raw: {cik: fetch_manager() result}. Returns the JSON structure for the site."""
    meta = {m[0]: m for m in MANAGERS}
    managers, by_ticker = [], {}
    for cik, d in raw.items():
        _, fund, person, desc = meta[cik]
        cur, prev = d["cur"], d["prev"]
        total = sum(h["value"] for h in cur.values()) or 1.0
        cur, prev = _merge_classes(cur), _merge_classes(prev)
        rows = []
        for cusip, h in cur.items():
            p = prev.get(cusip)
            if not prev:
                act, chg = None, None
            elif p is None or p["shares"] == 0:
                act, chg = "new", None
            else:
                chg = h["shares"] / p["shares"] - 1
                act = "add" if chg > 0.05 else "trim" if chg < -0.05 else "hold"
            rows.append({"name": h["name"].title(), "t": match_ticker(h["name"]),
                         "value": h["value"], "pct": h["value"] / total, "action": act, "chg": chg})
        rows.sort(key=lambda x: -x["value"])
        exits = sorted(({"name": p["name"].title(), "t": match_ticker(p["name"]), "value": p["value"]}
                        for c, p in prev.items() if c not in cur), key=lambda x: -x["value"])
        managers.append({
            "fund": fund, "person": person, "desc": desc, "filed": d["filed"], "period": d["period"],
            "total": total, "n": len(rows), "top": rows[:TOP_N],
            "new": [r for r in rows if r["action"] == "new"][:8], "exits": exits[:8],
        })
        seen = {}
        for r in rows:   # merge share classes (e.g. GOOG + GOOGL) per ticker
            if r["t"]:
                s = seen.setdefault(r["t"], {"fund": fund, "person": person, "pct": 0.0, "action": r["action"]})
                s["pct"] += r["pct"]
        for t, s in seen.items():
            by_ticker.setdefault(t, []).append(s)
        for e in exits:
            if e["t"] and e["t"] not in seen:
                by_ticker.setdefault(e["t"], []).append({"fund": fund, "person": person, "pct": 0.0, "action": "exit"})
    managers.sort(key=lambda m: -m["total"])
    for v in by_ticker.values():
        v.sort(key=lambda s: -s["pct"])
    return {"managers": managers, "by_ticker": by_ticker}


def main():
    raw = {}
    for cik, fund, *_ in MANAGERS:
        try:
            d = fetch_manager(cik)
        except Exception as e:   # one manager failing should not sink the rest
            print(f"  {fund}: FAILED {e}")
            continue
        if d is None:
            print(f"  {fund}: no recent 13F, skipped")
            continue
        raw[cik] = d
        print(f"  {fund}: {d['period']} filed {d['filed']}, {len(d['cur'])} positions")
    if not raw:
        raise RuntimeError("no 13F data fetched")
    CACHE.mkdir(parents=True, exist_ok=True)
    with open(CACHE / "gurus.pkl", "wb") as f:
        pickle.dump(raw, f)


if __name__ == "__main__":
    main()
