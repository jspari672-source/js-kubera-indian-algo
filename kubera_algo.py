import os
import json
import time
import csv
import math
import re
import logging
from datetime import datetime, timedelta, date
from pathlib import Path
from functools import lru_cache

import numpy as np
import pandas as pd
import requests
import yfinance as yf

# ========================================================
# CONFIG
# ========================================================
BASE_DIR = Path(__file__).resolve().parent
STATE_FILE = BASE_DIR / "guru_state.json"
JOURNAL_FILE = BASE_DIR / "guru_journal.csv"

TELEGRAM_BOT_TOKEN = (os.getenv("TELEGRAM_TOKEN") or "9052640999:AAHB6cRVO4KrgUplHhZi3vB0a70A-m9JGWE").strip()
TELEGRAM_CHAT_ID = (os.getenv("TELEGRAM_CHAT_ID") or "8614440597").strip()

CAPITAL = float(os.getenv("CAPITAL", 3000))       # your real capital
RISK_PCT = float(os.getenv("RISK_PCT", 2.0))      # 2% per trade (recommended 1-2%)
MAX_OPEN_TRADES = int(os.getenv("MAX_OPEN_TRADES", 2))
MAX_OPEN_RISK_PCT = float(os.getenv("MAX_OPEN_RISK_PCT", 5.0))
MIN_SCORE = float(os.getenv("MIN_SCORE", 8.5))    # confidence threshold
HOLD_DAYS = int(os.getenv("HOLD_DAYS", 5))        # 1 week = 5 trading days

# ========================================================
# 500 NSE STOCKS WATCHLIST
# ========================================================
WATCHLIST = [
    # LARGE CAP
    "ABB", "ADANIENSOL", "ADANIENT", "ADANIGREEN", "ADANIPORTS", "ADANIPOWER", "AMBUJACEM",
    "APOLLOHOSP", "ASIANPAINT", "AXISBANK", "BAJAJ-AUTO", "BAJAJFINSV", "BAJAJHLDNG",
    "BAJFINANCE", "BANKBARODA", "BEL", "BHARTIARTL", "BOSCHLTD", "BPCL", "BRITANNIA",
    "CANBK", "CGPOWER", "CHOLAFIN", "CIPLA", "COALINDIA", "DABUR", "DIVISLAB", "DLF",
    "DMART", "DRREDDY", "EICHERMOT", "ETERNAL", "GAIL", "GODREJCP", "GRASIM", "HAL",
    "HAVELLS", "HCLTECH", "HDFCAMC", "HDFCBANK", "HDFCLIFE", "HEROMOTOCO", "HINDALCO",
    "HINDUNILVR", "HINDZINC", "ICICIBANK", "ICICIGI", "ICICIPRULI", "INDHOTEL", "INDIGO",
    "INDUSINDBK", "INFY", "IOC", "IRCTC", "IRFC", "ITC", "JINDALSTEL", "JIOFIN",
    "JSWENERGY", "JSWSTEEL", "KOTAKBANK", "LICI", "LODHA", "LT", "LTIM", "M&M",
    "MARICO", "MARUTI", "MAXHEALTH", "MAZDOCK", "MOTHERSON", "NAUKRI", "NESTLEIND",
    "NHPC", "NTPC", "ONGC", "PFC", "PIDILITIND", "PNB", "POWERGRID", "RECLTD",
    "RELIANCE", "SBILIFE", "SBIN", "SHREECEM", "SHRIRAMFIN", "SIEMENS", "SOLARINDS",
    "SUNPHARMA", "TATACONSUM", "TATAPOWER", "TATASTEEL", "TCS", "TECHM", "TITAN",
    "TORNTPHARM", "TRENT", "TVSMOTOR", "ULTRACEMCO", "UNIONBANK", "UNITDSPR", "VBL",
    "VEDL", "WIPRO", "ZYDUSLIFE",
    # MID CAP
    "ABCAPITAL", "ACC", "AJANTPHARM", "ALKEM", "APLAPOLLO", "ASHOKLEY", "ASTRAL",
    "ATGL", "AUBANK", "AUROPHARMA", "BALKRISIND", "BANDHANBNK", "BANKINDIA", "BERGEPAINT",
    "BHARATFORG", "BHEL", "BIOCON", "BLUESTARCO", "BSE", "COFORGE", "COLPAL",
    "CONCOR", "COROMANDEL", "CUMMINSIND", "DALBHARAT", "DEEPAKNTR", "DELHIVERY", "DIXON",
    "ENDURANCE", "ESCORTS", "EXIDEIND", "FEDERALBNK", "FORTIS", "GLAND", "GLENMARK",
    "GMRAIRPORT", "GODREJPROP", "GUJGASLTD", "HINDCOPPER", "HINDPETRO", "HONAUT", "HUDCO",
    "IDFCFIRSTB", "IGL", "INDIANB", "INDUSTOWER", "IPCALAB", "IREDA", "JKCEMENT",
    "JUBLFOOD", "KALYANKJIL", "KEI", "KPITTECH", "LALPATHLAB", "LAURUSLABS", "LICHSGFIN",
    "LTF", "LTTS", "LUPIN", "M&MFIN", "MAHABANK", "MANKIND", "MFSL",
    "MPHASIS", "MRF", "MUTHOOTFIN", "NATIONALUM", "NMDC", "NYKAA", "OBEROIRLTY",
    "OFSS", "OIL", "PAGEIND", "PATANJALI", "PAYTM", "PERSISTENT", "PETRONET",
    "PHOENIXLTD", "PIIND", "PNBHOUSING", "POLICYBZR", "POLYCAB", "POONAWALLA", "PRESTIGE",
    "RVNL", "SAIL", "SBICARD", "SJVN", "SONACOMS", "SRF", "STARHEALTH",
    "SUNDARMFIN", "SUPREMEIND", "SUZLON", "SYNGENE", "TATACHEM", "TATACOMM", "TATAELXSI",
    "TATATECH", "THERMAX", "TIINDIA", "TORNTPOWER", "UBL", "UPL", "VOLTAS",
    "YESBANK",
    # SMALL CAP
    "AARTIIND", "ACE", "AEGISLOG", "AFFLE", "AMARAJABAT", "AMBER", "ANGELONE",
    "APARINDS", "APTUS", "ASTERDM", "AVANTIFEED", "BALRAMCHIN", "BATAINDIA", "BEML",
    "BIRLACORPN", "BLS", "BRIGADE", "BSOFT", "CAMPUS", "CANFINHOME", "CASTROLIND",
    "CEATLTD", "CDSL", "CENTURYTEX", "CESC", "CHAMBLFERT", "CHOLAHLDNG", "COCHINSHIP",
    "CRAFTSMAN", "CROMPTON", "CUB", "CYIENT", "DATAPATTNS", "DEEPAKFERT", "DEVYANI",
    "ECLERX", "EIDPARRY", "ELECON", "ELGIEQUIP", "EMAMILTD", "ENGINERSIN", "EQUITASBNK",
    "FINCABLES", "FINPIPE", "FSL", "GILLETTE", "GMDCLTD", "GNFC", "GPPL",
    "GRANULES", "GRAPHITE", "GRSE", "GSPL", "HBLENGINE", "HEG", "HFCL",
    "IDBI", "IEX", "IFCI", "IIFL", "INTELLECT", "IRB", "ITI",
    "J&KBANK", "JBCHEPHARM", "JINDALSAW", "JMFINANCIL", "JSL", "JWL", "KAJARIACER",
    "KALPATPOWR", "KARURVYSYA", "KFINTECH", "KIRLOSENG", "KPIL", "KSB", "LATENTVIEW",
    "MANAPPURAM", "MCX", "METROPOLIS", "MGL", "MINDACORP", "NATCOPHARM", "NBCC",
    "NCC", "NLCINDIA", "OLECTRA", "PCBL", "PPLPHARMA", "RADICO", "RAILTEL",
    "RBLBANK", "REDINGTON", "RITES", "ROUTE", "SAREGAMA", "SONATSOFTW", "SWANENERGY",
    "TANLA", "TEJASNET", "TITAGARH", "TRIDENT", "TRIVENI", "TTML", "UCOBANK",
    "USHAMART", "WELCORP", "WELSPUNLIV", "ZENSARTECH",
    # NIFTY 500 EXPANSION
    "360ONE", "3MINDIA", "AAVAS", "ABBOTINDIA", "ABREL", "ABSLAMC", "ADANIWILMAR",
    "AIAENG", "AKUMS", "ALOKINDS", "ANANDRATHI", "ANANTRAJ", "ARVIND", "ASAHIINDIA",
    "ASTRAZEN", "ATUL", "AWL", "BASF", "BAYERCROP", "BECTORFOOD",
    "BIKAJI", "BLUEDART", "BORORENEW", "CAMS", "CAPLIPOINT", "CARBORUNIV", "CCL",
    "CENTRALBK", "CENTURYPLY", "CERA", "CHALET", "CHENNPETRO", "CIEINDIA", "CLEAN",
    "CONCORDBIO", "CREDITACC", "CRISIL", "DCMSHRIRAM", "DEEPAKNI", "DELTACORP",
    "DOMS", "EASEMYTRIP", "EDELWEISS", "EIHOTEL", "EMBDL", "EMCURE",
    "ENRIN", "ERIS", "ESABINDIA", "FACT", "FINOPB", "FIRSTCRY", "FLUOROCHEM",
    "FORCEMOT", "GALAXYSURF", "GARFIBRES", "GESHIP", "GICRE", "GLAXO",
    "GODFRYPHLP", "GODIGIT", "GOKEX", "GPIL", "GRAVITA", "GREENPANEL", "GRINDWELL",
    "GUJALKALI", "HAPPSTMNDS", "HATHWAY", "HCG", "HEIDELBERG", "HERITGFOOD",
    "HIKAL", "HINDOILEXP", "HOMEFIRST", "HONASA", "HSCL", "ICRA", "INDIACEM",
    "INDIAMART", "INDGN", "INGERRAND", "INOXGREEN", "INOXWIND", "IOB",
    "IRCON", "ISEC", "ITDCEM", "JAIBALAJI", "JAMNAAUTO", "JINDALDRILL", "JKIL",
    "JKLAKSHMI", "JKPAPER", "JKTYRE", "JPPOWER", "JUBLINGREA", "JUBLPHARMA", "JUSTDIAL",
    "JYOTHYLAB", "JYOTICNC", "KALYANI", "KANSAINER", "KAYNES", "KEC", "KIMS",
    "KIRLOSBROS", "KNRCON", "KPIGREEN", "KRBL", "KSL", "LEMONTREE", "LINDEINDIA",
    "LLOYDSME", "LUXIND", "MAHLIFE", "MAHSEAMLES", "MANINFRA", "MAPMYINDIA", "MARKSANS",
    "MASTEK", "MEDANTA", "MIDHANI", "MMTC", "MOIL", "MOTILALOFS", "MSUMI",
    "MTARTECH", "MUKANDLTD", "NAM-INDIA", "NAVA", "NAVINFLUOR", "NETWORK18", "NEULANDLAB",
    "NEWGEN", "NIACL", "NUVAMA", "NUVOCO", "ORIENTELEC", "PARADEEP",
    "PGEL", "PFIZER", "POLYMED", "PRAJIND", "PREMIERENE", "PRINCEPIPE",
    "PRSMJOHNSN", "PTC", "PVRINOX", "QUESS", "RAIN", "RAINBOW", "RAJESHEXPO",
    "RALLIS", "RAMCOCEM", "RATNAMANI", "RAYMOND", "RCF", "RELAXO", "RELINFRA",
    "RENUKA", "RHIM", "RKFORGE", "RPOWER", "RRKABEL", "SAFARI", "SAGILITY",
    "SAMMAANCAP", "SANOFI", "SAPPHIRE", "SARDAEN", "SBFC", "SCHAEFFLER", "SCHNEIDER",
    "SCI", "SENCO", "SEQUENT", "SHARDACROP", "SHAREINDIA", "SHILPAMED", "SHOPERSTOP",
    "SHYAMMETL", "SIGNATURE", "SKFINDIA", "SOBHA", "SOUTHBANK", "SPARC",
    "STLTECH", "SUBROS", "SUDARSCHEM", "SUMICHEM", "SUNDRMFAST", "SUNTECK", "SUPRAJIT",
    "SURYAROSNI", "SUVENPHAR", "SWIGGY", "SYRMA", "TARSONS", "TASTYBITE", "TATVA",
    "TCI", "TCIEXP", "TDPS", "TEAMLEASE", "TECHNOE", "TEXRAIL", "THANGAMAYL",
    "THYROCARE", "TIMKEN", "TINPLATE", "TIPSMUSIC", "TMB", "TNPETRO",
    "TRIL", "TRITURBINE", "TTKPRESTIG", "TV18BRDCST", "TVSSCS", "UJJIVANSFB", "UNOMINDA",
    "UTIAMC", "VAIBHAVGBL", "VAKRANGEE", "VARROC", "VENKEYS", "VESUVIUS", "VGUARD",
    "VIJAYA", "VINATIORGA", "VIPIND", "VMART", "VSTIND", "WABAG", "WAAREEENER",
    "WELENT", "WESTLIFE", "WHIRLPOOL", "WOCKPHARMA", "WONDERLA", "ZEEL", "ZFCVINDIA"
]
WATCHLIST = list(dict.fromkeys(WATCHLIST))

# ========================================================
# KNOWLEDGE BASE (Glossary + Sector guide)
# ========================================================
GLOSSARY = {
    "bull": "Bull market = market upar ja raha hai, log khareed rahe hain",
    "bear": "Bear market = market gir raha hai (20%+ girawat)",
    "support": "Wo price jahan se stock bar bar upar palatta hai (buyers aate hain)",
    "resistance": "Wo price jahan se stock bar bar neeche aata hai (sellers aate hain)",
    "breakout": "Price resistance ke upar volume ke saath nikle to breakout",
    "breakdown": "Price support ke neeche volume ke saath toote to breakdown",
    "stoploss": "Pehle se tay price jahan loss kaat kar nikal jao - sabse zaroori rule",
    "target": "Wo price jahan profit book karna hai (T1/T2/T3 = alag hisse)",
    "rr": "Risk:Reward - 1:2 matlab 1 rupya risk, 2 rupay reward",
    "rsi": "0-100 momentum - 70+ overbought, 30- oversold",
    "macd": "Trend + momentum - MACD line signal ke upar = bullish",
    "ema": "Exponential Moving Average - 9/21 short, 50 medium, 200 long term",
    "bollinger": "Price ke aas-paas upper/lower band - squeeze = bada move aane wala",
    "adx": "Trend ki taqat - 25 se upar strong trend",
    "atr": "Average True Range - stock roz kitna hilta hai (SL ke liye)",
    "volume": "Kitne shares trade hue - volume ke bina breakout par bharosa kam",
    "obv": "On Balance Volume - paisa andar ja raha hai ya bahar",
    "pe": "Price/Earnings - kam PE sasta, lekin sector se compare karo",
    "pb": "Price/Book - company ki book value se price ka ratio",
    "roe": "Return on Equity - 15%+ achha maana jata hai",
    "debt": "Debt/Equity - kam ho to behtar (zyada debt = zyada risk)",
    "eps": "Earnings Per Share - har share ka profit",
    "dividend": "Company profit ka hissa shareholders ko deti hai",
    "marketcap": "Company ki total value - Large/Mid/Small cap",
    "swing": "1 se 4 din ka fast momentum trade, trend ka ek hissa pakadna",
    "intraday": "Usi din khareed ke usi din bechna",
    "delivery": "Shares demat mein rakhna - agle din ya lambe time ke liye",
    "short": "Pehle bechna, baad mein sasta khareedna - girawat se profit",
    "fii": "Foreign Institutional Investors - inka net buying market ko support",
    "dii": "Domestic Institutions (mutual funds, insurance)",
    "vix": "Fear index - 20-25 se upar = market mein dar, risk kam rakho",
    "smc": "Smart Money Concept - bade players ki chaal pakadna",
    "bos": "Break of Structure - trend continuation ka signal",
    "choch": "Change of Character - trend reversal ka pehla ishara",
    "fvg": "Fair Value Gap - price ne tezi se move kiya, beech mein gap chhod diya",
    "orderblock": "Wo zone jahan bade players ne orders lagaye (support/resistance)",
    "liquidity": "Stop-loss ka jhund - bade players isko hunt karte hain",
    "pivot": "Pichle din ke High/Low/Close se nikle support-resistance levels",
    "fibonacci": "38.2%, 50%, 61.8% retracement levels jahan pullback ruk sakta hai",
    "diversification": "Sab paise ek stock mein mat lagao",
    "psychology": "Lalach aur dar sabse bade dushman - plan par tikke raho",
}

SECTOR_GUIDE = {
    "Technology": "IT companies software services deti hain - US/Europe se revenue",
    "Financial Services": "Banks/NBFC - interest se kamate hain, economy se juda",
    "Energy": "Oil/Gas/Power - crude price aur demand par depend",
    "Consumer Defensive": "FMCG - roz ki cheezein (soap, food) - recession-proof",
    "Consumer Cyclical": "Auto, retail - economy strong ho to bikta hai",
    "Healthcare": "Pharma/hospitals - defensive sector",
    "Industrials": "Manufacturing, defense - capex cycle par depend",
    "Basic Materials": "Metals, chemicals - commodity cycle",
    "Real Estate": "Property - interest rate par sensitive",
    "Communication Services": "Telecom, media - subscription model",
    "Utilities": "Power, water - stable dividend stocks",
}

# ========================================================
# TELEGRAM
# ========================================================
def send_telegram(msg, silent=False):
    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID or "YOUR_NEW" in TELEGRAM_BOT_TOKEN:
        logging.warning("Telegram token/chat missing")
        return
    try:
        r = requests.post(
            f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage",
            json={"chat_id": TELEGRAM_CHAT_ID, "text": msg, "parse_mode": "HTML",
                  "disable_notification": silent},
            timeout=15
        )
        if r.status_code != 200:
            logging.error(f"TG error {r.status_code}: {r.text[:200]}")
    except Exception as e:
        logging.error(f"TG connection error: {e}")

# ========================================================
# INDICATORS
# ========================================================
def ema(s, n):
    return s.ewm(span=n, adjust=False).mean()

def rsi(s, n=14):
    d = s.diff()
    up, dn = d.clip(lower=0), -d.clip(upper=0)
    rs = up.ewm(alpha=1/n, adjust=False).mean() / dn.ewm(alpha=1/n, adjust=False).mean()
    return 100 - 100 / (1 + rs)

def atr(df, n=14):
    pc = df["Close"].shift()
    tr = pd.concat([df["High"]-df["Low"], (df["High"]-pc).abs(), (df["Low"]-pc).abs()], axis=1).max(axis=1)
    return tr.ewm(alpha=1/n, adjust=False).mean()

def adx(df, n=14):
    up, dn = df["High"].diff(), -df["Low"].diff()
    pdm = pd.Series(np.where((up>dn)&(up>0), up, 0.0), index=df.index)
    mdm = pd.Series(np.where((dn>up)&(dn>0), dn, 0.0), index=df.index)
    a = atr(df, n)
    pdi = 100 * pdm.ewm(alpha=1/n, adjust=False).mean() / a
    mdi = 100 * mdm.ewm(alpha=1/n, adjust=False).mean() / a
    dx = 100 * (pdi-mdi).abs() / (pdi+mdi).replace(0, np.nan)
    return dx.ewm(alpha=1/n, adjust=False).mean(), pdi, mdi

def supertrend(df, period=10, mult=3.0):
    h, l, c = df["High"], df["Low"], df["Close"]
    hl2 = (h + l) / 2
    a = atr(df, period)
    ub = hl2 + mult * a
    lb = hl2 - mult * a
    ub_v, lb_v = ub.copy(), lb.copy()
    st = pd.Series(1, index=df.index)
    for i in range(1, len(df)):
        if ub.iloc[i] < ub_v.iloc[i-1] or c.iloc[i-1] > ub_v.iloc[i-1]:
            ub_v.iloc[i] = ub.iloc[i]
        else:
            ub_v.iloc[i] = ub_v.iloc[i-1]
        if lb.iloc[i] > lb_v.iloc[i-1] or c.iloc[i-1] < lb_v.iloc[i-1]:
            lb_v.iloc[i] = lb.iloc[i]
        else:
            lb_v.iloc[i] = lb_v.iloc[i-1]
        if st.iloc[i-1] == 1:
            st.iloc[i] = -1 if c.iloc[i] < lb_v.iloc[i] else 1
        else:
            st.iloc[i] = 1 if c.iloc[i] > ub_v.iloc[i] else -1
    return st

# ========================================================
# CANDLESTICK PATTERNS
# ========================================================
def candle_patterns(df):
    o, h, l, c = df["Open"], df["High"], df["Low"], df["Close"]
    body = (c - o).abs()
    rng = (h - l).replace(0, np.nan)
    upper = h - np.maximum(o, c)
    lower = np.minimum(o, c) - l
    po, pc = o.shift(), c.shift()
    o2, c2 = o.shift(2), c.shift(2)
    pats = {
        "Doji (market confused)": (body <= 0.1 * rng, 0),
        "Hammer (bullish reversal)": ((lower >= 2*body) & (upper <= 0.25*rng) & (body > 0), 1),
        "Shooting Star (bearish reversal)": ((upper >= 2*body) & (lower <= 0.25*rng) & (body > 0), -1),
        "Bullish Engulfing": ((pc < po) & (c > o) & (c >= po) & (o <= pc), 2),
        "Bearish Engulfing": ((pc > po) & (c < o) & (c <= po) & (o >= pc), -2),
        "Morning Star (bullish)": ((c2 < o2) & (body.shift() < 0.3*(o2-c2).abs()) & (c > o) & (c > (o2+c2)/2), 2),
        "Evening Star (bearish)": ((c2 > o2) & (body.shift() < 0.3*(c2-o2).abs()) & (c < o) & (c < (o2+c2)/2), -2),
        "Bullish Marubozu": ((body >= 0.9*rng) & (c > o), 1),
        "Bearish Marubozu": ((body >= 0.9*rng) & (c < o), -1),
    }
    score = 0
    names = []
    for name, (cond, val) in pats.items():
        try:
            if bool(cond.iloc[-1]):
                score += val
                names.append(name)
        except Exception:
            pass
    return score, names

# ========================================================
# SMC
# ========================================================
def smc_analysis(df):
    notes, score = [], 0
    if len(df) < 40:
        return 0, notes
    c = float(df["Close"].iloc[-1])
    hi, lo = df["High"].to_numpy(), df["Low"].to_numpy()
    op, cl = df["Open"].to_numpy(), df["Close"].to_numpy()
    for i in range(len(df)-10, len(df)-1):
        if lo[i+1] > hi[i-1] and hi[i-1] <= c <= lo[i+1]*1.015:
            score += 1
            notes.append(f"Bullish FVG {hi[i-1]:.1f}-{lo[i+1]:.1f}")
            break
        if hi[i+1] < lo[i-1] and hi[i+1]*0.985 <= c <= lo[i-1]:
            score -= 1
            notes.append(f"Bearish FVG {hi[i+1]:.1f}-{lo[i-1]:.1f}")
            break
    prev_hi = float(df["High"].iloc[-25:-5].max())
    prev_lo = float(df["Low"].iloc[-25:-5].min())
    if c > prev_hi:
        is_choch = cl[-6] < cl[-20]
        score += 2 if is_choch else 1
        notes.append(f"Bullish {'CHoCH' if is_choch else 'BOS'} above {prev_hi:.1f}")
    elif c < prev_lo:
        is_choch = cl[-6] > cl[-20]
        score -= 2 if is_choch else 1
        notes.append(f"Bearish {'CHoCH' if is_choch else 'BOS'} below {prev_lo:.1f}")
    for i in range(len(df)-15, len(df)-2):
        if cl[i] < op[i] and (cl[i+1]-op[i+1]) > 1.5*(op[i]-cl[i]) and lo[i] <= c <= hi[i]*1.01:
            score += 1
            notes.append(f"Bullish Order Block {lo[i]:.1f}-{hi[i]:.1f}")
            break
        if cl[i] > op[i] and (op[i+1]-cl[i+1]) > 1.5*(cl[i]-op[i]) and lo[i]*0.99 <= c <= hi[i]:
            score -= 1
            notes.append(f"Bearish Order Block {lo[i]:.1f}-{hi[i]:.1f}")
            break
    return int(np.clip(score, -3, 3)), notes

# ========================================================
# MARKET CONTEXT
# ========================================================
@lru_cache(maxsize=1)
def market_context():
    ctx = {"nifty_trend": None, "vix": None}
    try:
        n = yf.Ticker("^NSEI").history(period="1y")["Close"].dropna()
        if len(n) > 200:
            ctx["nifty_trend"] = "Bullish" if n.iloc[-1] > ema(n, 200).iloc[-1] else "Bearish"
    except Exception:
        pass
    try:
        v = yf.Ticker("^INDIAVIX").history(period="5d")["Close"].dropna()
        if len(v):
            ctx["vix"] = float(v.iloc[-1])
    except Exception:
        pass
    return ctx

# ========================================================
# FUNDAMENTALS + COMPANY PROFILE
# ========================================================
def fundamentals(tk):
    try:
        i = tk.info
    except Exception:
        return None, [], "", ""
    pts, n = 0, [], "", ""
    # Business summary
    biz = (i.get("longBusinessSummary") or "").strip()
    biz_words = biz.split()
    biz = " ".join(biz_words[:40]) + ("..." if len(biz_words) > 40 else "")
    sector = i.get("sector", "NA")
    industry = i.get("industry", "NA")
    pe, pb, roe = i.get("trailingPE"), i.get("priceToBook"), i.get("returnOnEquity")
    de, eg, rg = i.get("debtToEquity"), i.get("earningsGrowth"), i.get("revenueGrowth")
    pm, dy, ins = i.get("profitMargins"), i.get("dividendYield"), i.get("heldPercentInsiders")
    tgt = i.get("targetMeanPrice")
    mc = i.get("marketCap")
    hi52 = i.get("fiftyTwoWeekHigh")
    lo52 = i.get("fiftyTwoWeekLow")
    
    if pe:
        n.append(f"PE {pe:.1f}"); pts += 1 if pe < 30 else -1
    if pb:
        n.append(f"PB {pb:.1f}")
    if roe is not None:
        n.append(f"ROE {roe*100:.1f}%"); pts += 1 if roe > 0.15 else 0
    if de is not None:
        n.append(f"Debt/Eq {de:.0f}%"); pts += 1 if de < 100 else -1
    if eg is not None:
        n.append(f"EPS growth {eg*100:.1f}%"); pts += 1 if eg > 0 else -1
    if rg is not None:
        n.append(f"Rev growth {rg*100:.1f}%"); pts += 1 if rg > 0 else -1
    if pm is not None:
        n.append(f"Margin {pm*100:.1f}%")
    if dy:
        n.append(f"Div yield {dy*100:.2f}%")
    if ins:
        n.append(f"Promoter {ins*100:.1f}%")
    if tgt:
        n.append(f"Target ₹{tgt:.0f}")
    if mc:
        mc_cr = mc / 1e7
        if mc_cr > 50000: n.append("Large Cap")
        elif mc_cr > 10000: n.append("Mid Cap")
        else: n.append("Small Cap")
    label = "Strong" if pts >= 4 else "Average" if pts >= 1 else "Weak"
    if sector != "NA":
        n.append(f"Sector: {sector}")
    return label, n, biz, industry

# ========================================================
# HIT PROBABILITY (historical)
# ========================================================
def hit_probability(df, side, target_pct, days=5):
    """Past 2 saal mein kitni baar is stock ne 5 din mein target_pct move kiya"""
    closes = df["Close"].dropna().values
    if len(closes) < days + 30:
        return None
    hits = 0
    total = 0
    for i in range(len(closes) - days):
        window = closes[i+1:i+1+days]
        if side == "BUY":
            move = (window.max() - closes[i]) / closes[i] * 100
        else:
            move = (closes[i] - window.min()) / closes[i] * 100
        if move >= target_pct:
            hits += 1
        total += 1
    return round(hits / total * 100, 1) if total > 0 else None

# ========================================================
# MAIN ANALYSIS
# ========================================================
def analyze_stock(symbol):
    sym = symbol.strip().upper()
    if not sym.endswith(".NS"):
        sym = sym + ".NS"
    try:
        tk = yf.Ticker(sym)
        df = tk.history(period="2y").dropna(subset=["Close"])
    except Exception as e:
        return {"sym": sym, "error": str(e)}
    if len(df) < 210:
        return {"sym": sym, "error": "Data kam hai"}
    
    c = df["Close"]
    price = float(c.iloc[-1])
    e9, e21, e50, e200 = ema(c,9), ema(c,21), ema(c,50), ema(c,200)
    macd = ema(c,12) - ema(c,26)
    sig = ema(macd,9)
    r = rsi(c)
    a = atr(df)
    ax, pdi, mdi = adx(df)
    st = supertrend(df)
    vol_avg = df["Volume"].rolling(20).mean()
    vol_ratio = float(df["Volume"].iloc[-1] / vol_avg.iloc[-1]) if vol_avg.iloc[-1] > 0 else 1.0
    
    # Technical score
    tech = 0
    if price > e200.iloc[-1]: tech += 2
    else: tech -= 2
    if e50.iloc[-1] > e200.iloc[-1]: tech += 1
    else: tech -= 1
    if price > e50.iloc[-1]: tech += 1
    else: tech -= 1
    if e9.iloc[-1] > e21.iloc[-1]: tech += 1
    else: tech -= 1
    if macd.iloc[-1] > sig.iloc[-1]: tech += 1
    else: tech -= 1
    if r.iloc[-1] > 75: tech -= 2
    elif r.iloc[-1] < 30: tech += 1
    elif 50 <= r.iloc[-1] <= 70: tech += 1
    elif r.iloc[-1] < 45: tech -= 1
    if ax.iloc[-1] > 25: tech += 1 if pdi.iloc[-1] > mdi.iloc[-1] else -1
    if st.iloc[-1] == 1: tech += 1
    else: tech -= 1
    if vol_ratio > 1.5: tech += 1
    elif vol_ratio < 0.7: tech -= 1
    
    # SMC
    smc_score, smc_notes = smc_analysis(df)
    tech += smc_score
    
    # Candles
    candle_score, candle_names = candle_patterns(df)
    tech += candle_score
    
    # Fundamentals
    fund_label, fund_notes, biz, industry = fundamentals(tk)
    fund_bonus = {"Strong": 2, "Average": 0, "Weak": -2}.get(fund_label, 0)
    
    total = tech + fund_bonus
    signal = "BUY" if total >= 5 else "SELL" if total <= -5 else "WAIT"
    
    # Support/Resistance
    sr_support = float(df["Low"].iloc[-20:].min())
    sr_resist = float(df["High"].iloc[-20:].max())
    
    result = {
        "sym": sym, "price": round(price, 2), "signal": signal,
        "tech_score": tech, "total_score": total,
        "fund_label": fund_label, "fund_notes": fund_notes,
        "biz": biz, "industry": industry,
        "rsi": round(float(r.iloc[-1]), 1),
        "adx": round(float(ax.iloc[-1]), 1),
        "atr": round(float(a.iloc[-1]), 2),
        "vol_ratio": round(vol_ratio, 2),
        "smc_notes": smc_notes, "candle_names": candle_names,
        "support": round(sr_support, 2), "resistance": round(sr_resist, 2),
        "ema200": round(float(e200.iloc[-1]), 2),
        "ema50": round(float(e50.iloc[-1]), 2),
        "st": int(st.iloc[-1]),
    }
    
    # 1-Week Swing Plan
    if signal in ("BUY", "SELL"):
        a_val = float(a.iloc[-1])
        if a_val <= 0: a_val = price * 0.015
        risk = 1.2 * a_val
        sgn = 1 if signal == "BUY" else -1
        sl = price - sgn * risk
        t1 = price + sgn * risk * 1.5
        t2 = price + sgn * risk * 2.5
        t3 = price + sgn * risk * 4.0
        
        # Hit probability
        t1_pct = abs(t1 - price) / price * 100
        t2_pct = abs(t2 - price) / price * 100
        hit_t1 = hit_probability(df, signal, t1_pct, days=HOLD_DAYS)
        hit_t2 = hit_probability(df, signal, t2_pct, days=HOLD_DAYS)
        
        qty = int(CAPITAL * RISK_PCT / 100 / risk) if risk > 0 else 0
        
        # Confidence score (0-10)
        conf = 7.5
        if fund_label == "Strong": conf += 0.8
        if ax.iloc[-1] > 25: conf += 0.5
        if vol_ratio > 1.5: conf += 0.5
        if abs(total) >= 8: conf += 0.5
        if candle_score >= 2: conf += 0.3
        if abs(smc_score) >= 2: conf += 0.3
        conf = min(10.0, round(conf, 1))
        
        result.update({
            "sl": round(sl, 2), "t1": round(t1, 2), "t2": round(t2, 2), "t3": round(t3, 2),
            "t1_pct": round(t1_pct, 2), "t2_pct": round(t2_pct, 2),
            "hit_t1": hit_t1, "hit_t2": hit_t2,
            "qty": qty, "confidence": conf,
        })
    return result

# ========================================================
# KUNDLI — COMPLETE STOCK PROFILE
# ========================================================
def build_kundli(r):
    if "error" in r:
        return f"❌ {r['sym']}: {r['error']}"
    
    sig_emoji = "🟢" if r["signal"] == "BUY" else "🔴" if r["signal"] == "SELL" else "🟡"
    lines = [
        f"📜 <b>STOCK KUNDLI — {r['sym'].replace('.NS','')}</b>",
        "━━━━━━━━━━━━━━━━━━━━━━",
        "",
        f"🏢 <b>BUSINESS</b>",
        f"<i>{r['biz'] or 'Company info available nahi'}</i>",
        f"🏭 Industry: {r['industry']}",
        "",
        f"📊 <b>FUNDAMENTALS</b> ({r['fund_label']})",
        " • " + " | ".join(r["fund_notes"][:8]),
        "",
        f"📈 <b>TECHNICALS</b>",
        f" • Signal: <b>{sig_emoji} {r['signal']}</b>",
        f" • Price: ₹{r['price']} | EMA50: ₹{r['ema50']} | EMA200: ₹{r['ema200']}",
        f" • RSI: {r['rsi']} | ADX: {r['adx']} | Volume: {r['vol_ratio']}x",
        f" • Score: Tech {r['tech_score']} | Total {r['total_score']}",
        "",
        f"🧠 <b>SMART MONEY (SMC)</b>",
        " • " + (" | ".join(r["smc_notes"]) if r["smc_notes"] else "Koi khaas SMC setup nahi"),
        "",
        f"⚡ <b>CANDLESTICKS</b>",
        " • " + (" | ".join(r["candle_names"]) if r["candle_names"] else "Koi special pattern nahi"),
        "",
        f"🏗️ <b>SUPPORT/RESISTANCE</b>",
        f" • Support: ₹{r['support']} | Resistance: ₹{r['resistance']}",
    ]
    
    if "sl" in r:
        lines.extend([
            "",
            f"🎯 <b>1-WEEK SWING PLAN (Confidence: {r['confidence']}/10)</b>",
            f"💰 Entry: <b>₹{r['price']}</b>",
            f"🛡️ SL: <b>₹{r['sl']}</b> ({r['signal']} side)",
            f"⚡ T1: <b>₹{r['t1']}</b> (+{r['t1_pct']}%) — 50% book",
            f"⚡ T2: <b>₹{r['t2']}</b> (+{r['t2_pct']}%) — 25% book",
            f"⚡ T3: <b>₹{r['t3']}</b> — 25% hold",
            f"📦 Qty (₹{CAPITAL} capital, {RISK_PCT}% risk): <b>{r['qty']} shares</b>",
        ])
        if r.get("hit_t1") is not None:
            lines.append(f"📊 <b>Historical Hit</b>: past 2 saal mein aise setup se T1 5-din mein {r['hit_t1']}% baar hit hua")
        if r.get("hit_t2") is not None:
            lines.append(f"📊 T2 5-din mein {r['hit_t2']}% baar")
    
    lines.extend([
        "",
        "⚠️ <i>Educational only. No guarantee. SL zaroor lagao.</i>",
    ])
    return "\n".join(lines)

# ========================================================
# JOURNAL (CSV)
# ========================================================
JF = ["id", "date", "sym", "side", "entry", "sl", "t1", "t2", "t3", "qty", "conf", "status", "exit", "pnl"]

def jload():
    if not JOURNAL_FILE.exists():
        return []
    with open(JOURNAL_FILE, newline="") as f:
        return list(csv.DictReader(f))

def jsave(rows):
    with open(JOURNAL_FILE, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=JF)
        w.writeheader()
        w.writerows(rows)

def journal_add(r):
    rows = jload()
    if any(x["sym"] == r["sym"] and x["status"] == "OPEN" for x in rows):
        return False
    rows.append({
        "id": len(rows)+1, "date": date.today().isoformat(),
        "sym": r["sym"], "side": r["signal"],
        "entry": f"{r['price']:.2f}", "sl": f"{r['sl']:.2f}",
        "t1": f"{r['t1']:.2f}", "t2": f"{r['t2']:.2f}", "t3": f"{r['t3']:.2f}",
        "qty": r["qty"], "conf": r["confidence"],
        "status": "OPEN", "exit": "", "pnl": ""
    })
    jsave(rows)
    return True

# ========================================================
# SCAN
# ========================================================
def scan_watchlist(send_top=2):
    logging.info(f"Scanning {len(WATCHLIST)} stocks...")
    results = []
    for i, sym in enumerate(WATCHLIST):
        try:
            r = analyze_stock(sym)
            if "error" not in r and r["signal"] in ("BUY", "SELL") and r.get("confidence", 0) >= MIN_SCORE:
                results.append(r)
        except Exception as e:
            logging.warning(f"{sym}: {e}")
        time.sleep(0.15)
    
    results.sort(key=lambda x: (-x["confidence"], -abs(x["total_score"])))
    
    for r in results[:send_top]:
        kundli = build_kundli(r)
        send_telegram(kundli)
        journal_add(r)
        time.sleep(1)
    
    if not results:
        send_telegram(f"⚪ <b>Stock Guru Pro scan:</b> Aaj {len(WATCHLIST)} stocks mein se koi 8.5+ confidence setup nahi mila. Wait karein.")
    
    logging.info(f"Found {len(results)} confirmed setups, sent top {min(send_top, len(results))}")

# ========================================================
# MAIN
# ========================================================
def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    import sys
    if "--scan" in sys.argv:
        scan_watchlist(send_top=2)
        return
    # Manual mode: single stock kundli
    sym = input("Stock symbol (e.g. TCS): ").strip()
    if sym:
        r = analyze_stock(sym)
        print(build_kundli(r))

if __name__ == "__main__":
    main()
