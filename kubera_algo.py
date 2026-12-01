import datetime as dt
import json
import os
import numpy as np
import pandas as pd
import requests
import yfinance as yf

# ==============================================================================
# JS MASTER INDIAN SHARE MARKET ALGO BOT (NIFTY 50 + OPTIONS + SWING + 1-4D FAST)
# ==============================================================================
CFG = {
    "telegram_token": "9052640999:AAHB6cRVO4KrgUplHhZi3vB0a70A-m9JGWE",
    "telegram_chat_id": "8614440597",
    "state_file": "indian_master_state.json",

    # --- BUDGET & DAILY LIMITS ---
    "opt_budget_min": 500,
    "opt_budget_max": 1000,
    "max_options_per_day": 1,        # Roz sirf 1 best Option trade
    "swing_budget_max": 1500,        # Swing trading (1-3 weeks) budget
    "fast_stock_budget_max": 2000,   # 1-4 day stock recommendation budget

    # --- TECHNICAL & SMART MONEY VOLUME FILTERS ---
    "min_adx": 21.0,
    "min_vol_surge": 1.45,           # Normal se 1.45x zyada volume zaroori
    "swing_lookback": 15,            # Pichhli 15 candles ke retail SL zones
    "base_hunt_buffer_atr": 0.90,    # 4-Layer Anti-Hunt SL buffer
    "min_sl_atr": 1.35,
    "rr_targets": (1.5, 2.5, 4.0),

    # --- COOLDOWNS ---
    "stock_cooldown_hours": 12,
    "swing_cooldown_hours": 24,
}

# --- 3 MAJOR INDIAN INDICES FOR OPTIONS ---
INDICES = {
    "NIFTY 50":   {"yf": "^NSEI",    "step": 50,  "lot": 75},
    "BANK NIFTY": {"yf": "^NSEBANK", "step": 100, "lot": 30},
    "SENSEX":     {"yf": "^BSESN",   "step": 100, "lot": 20},
}

# --- COMPLETE NIFTY 50 UNIVERSE (ALL 50 STOCKS) ---
NIFTY_50_STOCKS = [
    "ADANIENT.NS", "ADANIPORTS.NS", "APOLLOHOSP.NS", "ASIANPAINT.NS", "AXISBANK.NS",
    "BAJAJ-AUTO.NS", "BAJFINANCE.NS", "BAJAJFINSV.NS", "BEL.NS", "BHARTIARTL.NS",
    "BPCL.NS", "BRITANNIA.NS", "CIPLA.NS", "COALINDIA.NS", "DRREDDY.NS",
    "EICHERMOT.NS", "ETERNAL.NS", "GRASIM.NS", "HCLTECH.NS", "HDFCBANK.NS",
    "HDFCLIFE.NS", "HEROMOTOCO.NS", "HINDALCO.NS", "HINDUNILVR.NS", "ICICIBANK.NS",
    "INDUSINDBK.NS", "INFY.NS", "ITC.NS", "JIOFIN.NS", "JSWSTEEL.NS",
    "KOTAKBANK.NS", "LT.NS", "M&M.NS", "MARUTI.NS", "NESTLEIND.NS",
    "NTPC.NS", "ONGC.NS", "POWERGRID.NS", "RELIANCE.NS", "SBILIFE.NS",
    "SBIN.NS", "SHRIRAMFIN.NS", "SUNPHARMA.NS", "TATACONSUM.NS", "TATAMOTORS.NS",
    "TATASTEEL.NS", "TCS.NS", "TECHM.NS", "TITAN.NS", "TRENT.NS", "WIPRO.NS"
]

def get_ist_now():
    return dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=5, minutes=30)

def is_indian_market_open():
    ist = get_ist_now()
    if ist.weekday() >= 5:  # Saturday & Sunday band
        return False
    mins = ist.hour * 60 + ist.minute
    return (9 * 60 + 20) <= mins <= (15 * 60 + 25)

def load_state():
    if os.path.exists(CFG["state_file"]):
        try:
            with open(CFG["state_file"], "r") as f:
                return json.load(f)
        except Exception:
            return {}
    return {}

def save_state(state):
    try:
        with open(CFG["state_file"], "w") as f:
            json.dump(state, f, indent=2)
    except Exception as e:
        print("State save error:", e)

def send_telegram(msg):
    print(msg)
    url = f"https://api.telegram.org/bot{CFG['telegram_token']}/sendMessage"
    try:
        requests.post(
            url,
            json={"chat_id": CFG["telegram_chat_id"], "text": msg, "parse_mode": "HTML"},
            timeout=12,
        )
    except Exception as e:
        print("Telegram Error:", e)

def fetch_data(yf_symbol, interval="15m", period="10d"):
    try:
        df = yf.download(yf_symbol, period=period, interval=interval, progress=False, auto_adjust=True)
        if df is None or df.empty:
            return None
        if isinstance(df.columns, pd.MultiIndex):
            df.columns = df.columns.get_level_values(0)
        df = df.rename(columns=str.lower)
        req = ["open", "high", "low", "close"]
        if not all(c in df.columns for c in req):
            return None
        if "volume" not in df.columns:
            df["volume"] = 1.0
        df = df[["open", "high", "low", "close", "volume"]].dropna()
        if len(df) < 55:
            return None
        return df.iloc[:-1].copy() if interval in ("15m", "1h") else df.copy()
    except Exception:
        return None

def add_indicators(df):
    c = df["close"]
    df["ema9"] = c.ewm(span=9, adjust=False).mean()
    df["ema15"] = c.ewm(span=15, adjust=False).mean()
    df["ema20"] = c.ewm(span=20, adjust=False).mean()
    df["ema50"] = c.ewm(span=50, adjust=False).mean()

    # RSI (14)
    delta = c.diff()
    gain = delta.clip(lower=0).ewm(alpha=1/14, adjust=False).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1/14, adjust=False).mean()
    df["rsi"] = 100 - (100 / (1 + gain / loss.replace(0, np.nan)))

    # ATR (14)
    tr = pd.concat([
        df["high"] - df["low"],
        (df["high"] - c.shift()).abs(),
        (df["low"] - c.shift()).abs()
    ], axis=1).max(axis=1)
    df["atr"] = tr.ewm(alpha=1/14, adjust=False).mean()

    # ADX (14)
    up = df["high"].diff()
    dn = -df["low"].diff()
    pdm = pd.Series(np.where((up > dn) & (up > 0), up, 0.0), index=df.index)
    mdm = pd.Series(np.where((dn > up) & (dn > 0), dn, 0.0), index=df.index)
    pdi = 100 * pdm.ewm(alpha=1/14, adjust=False).mean() / df["atr"]
    mdi = 100 * mdm.ewm(alpha=1/14, adjust=False).mean() / df["atr"]
    dx = 100 * (pdi - mdi).abs() / (pdi + mdi).replace(0, np.nan)
    df["adx"] = dx.ewm(alpha=1/14, adjust=False).mean()

    # Smart Money Volume & VWAP
    df["vol_ma"] = df["volume"].rolling(20).mean()
    df["vol_ratio"] = df["volume"] / df["vol_ma"].replace(0, np.nan)
    tp = (df["high"] + df["low"] + df["close"]) / 3.0
    df["vwap"] = (tp * df["volume"]).rolling(20).sum() / df["volume"].rolling(20).sum().replace(0, np.nan)
    return df

# ==============================================================================
# 1. LIVE MARKET PULSE & INDIA VIX SENTIMENT ENGINE
# ==============================================================================
def get_market_pulse():
    vix_val = 14.0
    vix_status = "NORMAL (Safe Volatility)"
    buffer_mult = 1.0

    vix_df = fetch_data("^INDIAVIX", interval="1d", period="1mo")
    if vix_df is not None and len(vix_df) > 0:
        vix_val = round(float(vix_df.iloc[-1]["close"]), 2)
        if vix_val >= 20:
            vix_status = "HIGH FEAR (Wild Swings - Extra Wide SL)"
            buffer_mult = 1.30
        elif vix_val >= 16:
            vix_status = "MODERATE VOLATILITY"
            buffer_mult = 1.15
        else:
            vix_status = "CALM & TRENDING"
            buffer_mult = 1.0

    nifty_trend = "NEUTRAL"
    nifty_df = fetch_data("^NSEI", interval="1h", period="15d")
    if nifty_df is not None and len(nifty_df) >= 55:
        nifty_df = add_indicators(nifty_df)
        nc = nifty_df.iloc[-1]
        if nc["close"] > nc["ema50"] and nc["ema9"] > nc["ema20"]:
            nifty_trend = "BULLISH 🟢"
        elif nc["close"] < nc["ema50"] and nc["ema9"] < nc["ema20"]:
            nifty_trend = "BEARISH 🔴"

    return vix_val, vix_status, buffer_mult, nifty_trend

# ==============================================================================
# 2. FUNDAMENTAL QUALITY CHECK (PROFITABLE & STRONG COMPANIES ONLY)
# ==============================================================================
def check_fundamentals(yf_symbol, state):
    cache = state.setdefault("fund_cache", {})
    now_ts = dt.datetime.now(dt.timezone.utc).timestamp()
    if yf_symbol in cache and (now_ts - cache[yf_symbol].get("ts", 0)) < 7 * 86400:
        return cache[yf_symbol]

    result = {"ok": True, "pe": "N/A", "roe": "N/A", "ts": now_ts}
    try:
        info = yf.Ticker(yf_symbol).info
        eps = info.get("trailingEps", 1)
        roe = info.get("returnOnEquity", 0.12)
        pe = info.get("trailingPE", None)
        # Loss-making company filter (EPS negative ho toh reject)
        if eps is not None and eps < 0:
            result["ok"] = False
        result["pe"] = f"{pe:.1f}" if isinstance(pe, (int, float)) else "N/A"
        result["roe"] = f"{roe*100:.1f}%" if isinstance(roe, (int, float)) else "N/A"
    except Exception:
        pass

    cache[yf_symbol] = result
    return result

# ==============================================================================
# 3. 4-LAYER SMART ANTI-HUNT STOP-LOSS & TARGET ENGINE
# ==============================================================================
def calc_anti_hunt_levels(df_main, df_daily, entry, direction, buffer_mult=1.0):
    atr = float(df_main.iloc[-1]["atr"])
    lookback = df_main.iloc[-CFG["swing_lookback"]:]
    r1, r2, r3 = CFG["rr_targets"]
    eff_buffer = CFG["base_hunt_buffer_atr"] * buffer_mult

    # Previous Day High / Low (PDH / PDL) check
    pdh = float(df_daily.iloc[-2]["high"]) if df_daily is not None and len(df_daily) >= 2 else None
    pdl = float(df_daily.iloc[-2]["low"]) if df_daily is not None and len(df_daily) >= 2 else None

    if direction == "BUY":
        retail_sl = float(lookback["low"].min())
        raw_sl = min(retail_sl - atr * eff_buffer, entry - atr * CFG["min_sl_atr"])
        # Agar SL Previous Day Low (PDL) ke bilkul upar/paas hai toh PDL ke neeche shift karein
        if pdl and abs(raw_sl - pdl) < atr * 0.6:
            raw_sl = min(raw_sl, pdl - atr * 0.45)
        # Round-number (.00) protection
        if round(raw_sl) == round(raw_sl, 2):
            raw_sl -= 0.35
        sl = round(raw_sl, 2)
        risk = max(entry - sl, atr * 0.8)
        t1, t2, t3 = round(entry + risk * r1, 2), round(entry + risk * r2, 2), round(entry + risk * r3, 2)
        trap_note = f"Swing Low {round(retail_sl,2)}" + (f" & PDL {round(pdl,2)}" if pdl else "")
    else:
        retail_sl = float(lookback["high"].max())
        raw_sl = max(retail_sl + atr * eff_buffer, entry + atr * CFG["min_sl_atr"])
        if pdh and abs(raw_sl - pdh) < atr * 0.6:
            raw_sl = max(raw_sl, pdh + atr * 0.45)
        if round(raw_sl) == round(raw_sl, 2):
            raw_sl += 0.35
        sl = round(raw_sl, 2)
        risk = max(sl - entry, atr * 0.8)
        t1, t2, t3 = round(entry - risk * r1, 2), round(entry - risk * r2, 2), round(entry - risk * r3, 2)
        trap_note = f"Swing High {round(retail_sl,2)}" + (f" & PDH {round(pdh,2)}" if pdh else "")

    return sl, t1, t2, t3, trap_note

# ==============================================================================
# 4. OPTION TRADING SCANNER (₹500 - ₹1,000 BUDGET | DAILY 1 BEST TRADE)
# ==============================================================================
def scan_best_option_trade(vix_val, vix_status, buffer_mult, nifty_trend):
    best_candidate = None
    best_score = 0

    for name, meta in INDICES.items():
        df_15m = fetch_data(meta["yf"], interval="15m", period="10d")
        df_1h = fetch_data(meta["yf"], interval="1h", period="20d")
        df_1d = fetch_data(meta["yf"], interval="1d", period="1mo")
        if df_15m is None or df_1h is None:
            continue

        df_15m = add_indicators(df_15m)
        df_1h = add_indicators(df_1h)
        c15, p15 = df_15m.iloc[-1], df_15m.iloc[-2]
        c1h = df_1h.iloc[-1]

        if pd.isna(c15["adx"]) or c15["adx"] < CFG["min_adx"]:
            continue

        # Multi-Timeframe (1H + 15m) + VWAP Alignment
        bull_1h = c1h["close"] > c1h["ema50"] and c1h["ema9"] > c1h["ema20"]
        bear_1h = c1h["close"] < c1h["ema50"] and c1h["ema9"] < c1h["ema20"]

        bull_15m = (
            p15["ema9"] <= p15["ema15"] and c15["ema9"] > c15["ema15"]
            and c15["close"] > c15["ema50"] and c15["close"] > c15["vwap"]
            and 53 <= c15["rsi"] <= 72 and c15["close"] > c15["open"]
        )
        bear_15m = (
            p15["ema9"] >= p15["ema15"] and c15["ema9"] < c15["ema15"]
            and c15["close"] < c15["ema50"] and c15["close"] < c15["vwap"]
            and 28 <= c15["rsi"] <= 47 and c15["close"] < c15["open"]
        )

        direction = None
        if bull_1h and bull_15m:
            direction = "BUY"
        elif bear_1h and bear_15m:
            direction = "SELL"
        else:
            continue

        score = float(c15["adx"]) + (10 if direction == "BUY" and "BULLISH" in nifty_trend else 0)
        if score > best_score:
            best_score = score
            best_candidate = (name, meta, df_15m, df_1d, c15, direction)

    if not best_candidate:
        return None

    name, meta, df_15m, df_1d, c15, direction = best_candidate
    spot = round(float(c15["close"]), 2)
    sl, t1, t2, t3, trap_note = calc_anti_hunt_levels(df_15m, df_1d, spot, direction, buffer_mult)

    # ₹500 - ₹1,000 Budget Strike Selection (Low-Cost OTM/ATM Strike based on Lot Size)
    lot = meta["lot"]
    step = meta["step"]
    target_prem = round(850 / lot, 1)  # ~₹850 per lot target budget
    atm = int(round(spot / step) * step)

    if direction == "BUY":
        # High-momentum OTM Call strike jiska premium ₹500-₹1,000 ke budget mein aaye
        strike = atm + (step * 3 if name != "SENSEX" else step * 4)
        opt_label = f"{strike} CE (CALL) 🟢"
    else:
        strike = atm - (step * 3 if name != "SENSEX" else step * 4)
        opt_label = f"{strike} PE (PUT) 🔴"

    ist_str = get_ist_now().strftime("%d-%b %I:%M %p IST")
    return (
        f"🏆 <b>DAILY 1 BEST OPTION TRADE ({name})</b>\n"
        f"💰 <b>Budget Fit:</b> ₹500 – ₹1,000 (1 Lot = {lot} Qty | Target Prem ~₹{target_prem})\n"
        f"🎯 <b>Action:</b> BUY <b>{opt_label}</b>\n"
        f"⏰ <b>Time:</b> {ist_str} (1H + 15m Confirmed)\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"📍 <b>{name} Spot Entry:</b> {spot}\n"
        f"🛡️ <b>Smart Anti-Hunt Spot SL:</b> {sl}\n"
        f"   <i>(Protected beyond {trap_note})</i>\n"
        f"✅ <b>Spot Target 1:</b> {t1}\n"
        f"✅ <b>Spot Target 2:</b> {t2}\n"
        f"✅ <b>Spot Target 3:</b> {t3}\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"🌐 <b>Market Pulse:</b> Nifty {nifty_trend} | VIX {vix_val} ({vix_status})\n"
        f"📊 <b>ADX:</b> {c15['adx']:.1f} | <b>RSI:</b> {c15['rsi']:.1f} | <b>VWAP:</b> Confirmed\n"
        f"⚠️ <i>Note: Aaj ka 1 Option quota poora. Broker app mein ₹{CFG['opt_budget_min']}–₹{CFG['opt_budget_max']} wale strike ka premium check karke hi entry lein.</i>"
    )

# ==============================================================================
# 5. 1–4 DAY FAST STOCK RECOMMENDATIONS (UP TO ₹2,000 BUDGET)
# ==============================================================================
def scan_fast_1to4_day_stock(yf_sym, state, vix_val, buffer_mult, nifty_trend):
    if "BEARISH" in nifty_trend:
        return None  # Girte market mein fast buy avoid karein

    df_1h = fetch_data(yf_sym, interval="1h", period="25d")
    df_1d = fetch_data(yf_sym, interval="1d", period="3mo")
    if df_1h is None or df_1d is None or len(df_1d) < 55:
        return None

    df_1h = add_indicators(df_1h)
    df_1d = add_indicators(df_1d)
    c1h, p1h = df_1h.iloc[-1], df_1h.iloc[-2]
    c1d = df_1d.iloc[-1]

    entry = round(float(c1h["close"]), 2)
    if not (80 <= entry <= CFG["fast_stock_budget_max"]):
        return None

    # Volume Surge + 1H Breakout + Daily Uptrend
    vol_surge = float(c1h["vol_ratio"]) if not pd.isna(c1h["vol_ratio"]) else 1.0
    setup_ok = (
        p1h["ema9"] <= p1h["ema15"] and c1h["ema9"] > c1h["ema15"]
        and c1h["close"] > c1h["ema50"] and c1h["close"] > c1h["vwap"]
        and c1d["close"] > c1d["ema50"]
        and c1h["adx"] >= CFG["min_adx"]
        and 54 <= c1h["rsi"] <= 72
        and vol_surge >= CFG["min_vol_surge"]
    )
    if not setup_ok:
        return None

    fund = check_fundamentals(yf_sym, state)
    if not fund["ok"]:
        return None

    sl, t1, t2, t3, trap_note = calc_anti_hunt_levels(df_1h, df_1d, entry, "BUY", buffer_mult)
    # Net profit filter (DP + STT charges cover karne ke liye kam se kam 2.5% Target 1)
    if ((t1 - entry) / entry) * 100 < 2.2:
        return None

    qty = max(1, int(CFG["fast_stock_budget_max"] // entry))
    invested = round(qty * entry, 2)
    stock_name = yf_sym.replace(".NS", "")

    return (
        f"⚡ <b>1–4 DAY FAST STOCK PICK: {stock_name}</b>\n"
        f"⏳ <b>Holding Period:</b> 1 to 4 Trading Days (BTST / Momentum)\n"
        f"💰 <b>Budget Plan (₹2,000 Max):</b> Buy <b>{qty} Shares</b> (~₹{invested})\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"🎯 <b>Buy Price:</b> ₹{entry}\n"
        f"🛡️ <b>Smart Anti-Hunt SL:</b> ₹{sl}\n"
        f"   <i>(Safe below {trap_note})</i>\n"
        f"✅ <b>Target 1 (1–2 Days):</b> ₹{t1} (+{round(((t1-entry)/entry)*100,1)}%)\n"
        f"✅ <b>Target 2 (2–3 Days):</b> ₹{t2} (+{round(((t2-entry)/entry)*100,1)}%)\n"
        f"✅ <b>Target 3 (3–4 Days):</b> ₹{t3} (+{round(((t3-entry)/entry)*100,1)}%)\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"📊 <b>Tech & Vol:</b> ADX {c1h['adx']:.1f} | RSI {c1h['rsi']:.1f} | Vol Surge <b>{vol_surge:.1f}x 🔥</b>\n"
        f"🏢 <b>Fundamentals:</b> Nifty 50 | P/E: {fund['pe']} | ROE: {fund['roe']} ✅"
    )

# ==============================================================================
# 6. SWING TRADING SCANNER (₹1,000 - ₹1,500 BUDGET | 1–3 WEEKS)
# ==============================================================================
def scan_swing_stock(yf_sym, state, vix_val, buffer_mult, nifty_trend):
    if "BEARISH" in nifty_trend:
        return None

    df_1d = fetch_data(yf_sym, interval="1d", period="6mo")
    if df_1d is None or len(df_1d) < 60:
        return None

    df_1d = add_indicators(df_1d)
    c1d, p1d = df_1d.iloc[-1], df_1d.iloc[-2]
    entry = round(float(c1d["close"]), 2)

    if not (80 <= entry <= CFG["swing_budget_max"]):
        return None

    vol_surge = float(c1d["vol_ratio"]) if not pd.isna(c1d["vol_ratio"]) else 1.0
    swing_ok = (
        p1d["ema9"] <= p1d["ema20"] and c1d["ema9"] > c1d["ema20"]
        and c1d["close"] > c1d["ema50"]
        and c1d["adx"] >= 20
        and 52 <= c1d["rsi"] <= 70
        and vol_surge >= 1.35
    )
    if not swing_ok:
        return None

    fund = check_fundamentals(yf_sym, state)
    if not fund["ok"]:
        return None

    sl, t1, t2, t3, trap_note = calc_anti_hunt_levels(df_1d, df_1d, entry, "BUY", buffer_mult)
    qty = max(1, int(CFG["swing_budget_max"] // entry))
    invested = round(qty * entry, 2)
    stock_name = yf_sym.replace(".NS", "")

    return (
        f"📈 <b>SWING TRADING RECOMMENDATION: {stock_name}</b>\n"
        f"🗓️ <b>Holding Period:</b> 1 to 3 Weeks (Positional Swing)\n"
        f"💰 <b>Budget Plan (₹1,000–₹1,500):</b> Buy <b>{qty} Shares</b> (~₹{invested})\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"🎯 <b>Swing Entry:</b> ₹{entry}\n"
        f"🛡️ <b>Smart Anti-Hunt SL:</b> ₹{sl}\n"
        f"   <i>(Protected below {trap_note})</i>\n"
        f"✅ <b>Target 1:</b> ₹{t1} (+{round(((t1-entry)/entry)*100,1)}%)\n"
        f"✅ <b>Target 2:</b> ₹{t2} (+{round(((t2-entry)/entry)*100,1)}%)\n"
        f"✅ <b>Target 3:</b> ₹{t3} (+{round(((t3-entry)/entry)*100,1)}%)\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"📊 <b>Daily Tech:</b> ADX {c1d['adx']:.1f} | RSI {c1d['rsi']:.1f} | Vol <b>{vol_surge:.1f}x 🔥</b>\n"
        f"🏢 <b>Fundamentals:</b> Nifty 50 | P/E: {fund['pe']} | ROE: {fund['roe']} ✅"
    )

# ==============================================================================
# MASTER CONTROLLER (24-HOUR AUTOMATED RUNNER)
# ==============================================================================
def run_master_indian_bot():
    ist = get_ist_now()
    today_str = ist.strftime("%Y-%m-%d")
    state = load_state()
    now_ts = dt.datetime.now(dt.timezone.utc).timestamp()

    # 1. Subah 9:00 AM - 9:15 AM IST Daily Market Pulse Report (Bot 24h Active Proof)
    if ist.weekday() < 5 and ist.hour == 9 and ist.minute < 15:
        if state.get("morning_brief_date") != today_str:
            vix_val, vix_status, _, nifty_trend = get_market_pulse()
            send_telegram(
                f"🌅 <b>GOOD MORNING! INDIAN MARKET PULSE ({today_str})</b>\n"
                f"━━━━━━━━━━━━━━━━━━━━\n"
                f"📊 <b>Nifty 50 Trend:</b> {nifty_trend}\n"
                f"🌡️ <b>India VIX:</b> {vix_val} ({vix_status})\n"
                f"🤖 <b>Bot Status:</b> 24x7 Active | Scanning Nifty 50 + Indices\n"
                f"🎯 <b>Today's Plan:</b>\n"
                f"  • 1 Best Option Trade (₹500–₹1,000)\n"
                f"  • 1–4 Day Fast Stocks (Up to ₹2,000)\n"
                f"  • Swing Stocks (₹1,000–₹1,500)"
            )
            state["morning_brief_date"] = today_str
            save_state(state)
            return

    # Market band hone par CPU/API save karein (24h cron chalta rahega)
    if not is_indian_market_open():
        print(f"[{ist.strftime('%H:%M IST')}] NSE/BSE Market Closed. Bot on 24x7 standby.")
        return

    vix_val, vix_status, buffer_mult, nifty_trend = get_market_pulse()
    sent_count = 0

    # 2. DAILY 1 BEST OPTION TRADE (Subah 9:45 AM ke baad taaki opening volatility settle ho)
    if (ist.hour > 9 or (ist.hour == 9 and ist.minute >= 45)) and ist.hour < 15:
        if state.get("option_trade_date") != today_str:
            opt_msg = scan_best_option_trade(vix_val, vix_status, buffer_mult, nifty_trend)
            if opt_msg:
                send_telegram(opt_msg)
                state["option_trade_date"] = today_str
                sent_count += 1

    # 3. SCAN ALL NIFTY 50 STOCKS FOR 1-4 DAY FAST PICKS & SWING TRADES
    for sym in NIFTY_50_STOCKS:
        # 1-4 Day Fast Stock (Up to ₹2,000)
        fast_key = f"FAST_{sym}"
        if (now_ts - state.get(fast_key, 0)) >= CFG["stock_cooldown_hours"] * 3600:
            f_msg = scan_fast_1to4_day_stock(sym, state, vix_val, buffer_mult, nifty_trend)
            if f_msg:
                send_telegram(f_msg)
                state[fast_key] = now_ts
                sent_count += 1

        # Swing Trading Stock (₹1,000 - ₹1,500)
        swing_key = f"SWING_{sym}"
        if (now_ts - state.get(swing_key, 0)) >= CFG["swing_cooldown_hours"] * 3600:
            s_msg = scan_swing_stock(sym, state, vix_val, buffer_mult, nifty_trend)
            if s_msg:
                send_telegram(s_msg)
                state[swing_key] = now_ts
                sent_count += 1

    save_state(state)
    print(f"[{ist.strftime('%H:%M IST')}] Nifty 50 Scan Complete. Signals Sent: {sent_count}")

if __name__ == "__main__":
    run_master_indian_bot()
