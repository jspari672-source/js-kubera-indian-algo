import datetime as dt
import json
import os
import numpy as np
import pandas as pd
import requests
import yfinance as yf

# ==============================================================================
# JS MASTER INDIAN SHARE MARKET ALGO BOT v4 (TRUE 24x7 LIVE + NEXT-DAY PLANNER)
# Weekly Expiry Options + 1-4 Day Fast Stocks + Swing Trading + SR Channel + EMA 9/15
# ==============================================================================
CFG = {
    "telegram_token": os.getenv("TELEGRAM_TOKEN", "9052640999:AAHB6cRVO4KrgUplHhZi3vB0a70A-m9JGWE").strip(),
    "telegram_chat_id": os.getenv("TELEGRAM_CHAT_ID", "8614440597").strip(),
    "state_file": "indian_master_state.json",

    # --- BUDGET & DAILY LIMITS ---
    "opt_budget_min": 500,
    "opt_budget_max": 1000,
    "max_options_per_day": 3,
    "swing_budget_max": 1500,        # Swing trading (1-3 weeks) budget
    "fast_stock_budget_max": 2000,   # 1-4 day stock recommendation budget

    # --- TECHNICAL & SMART MONEY VOLUME FILTERS ---
    "min_adx": 18.0,
    "min_vol_surge": 1.25,
    "swing_lookback": 15,            # Pichhli 15 candles ke retail SL zones
    "base_hunt_buffer_atr": 0.90,    # 4-Layer Anti-Hunt SL buffer
    "min_sl_atr": 1.35,
    "rr_targets": (1.5, 2.5, 4.0),

    # --- COOLDOWNS (24x7 Spam Control) ---
    "option_cooldown_mins": 90,
    "stock_cooldown_hours": 6,
    "swing_cooldown_hours": 12,
    "after_hours_cooldown_mins": 180,  # Market band hone ke baad har 3 ghante mein Next-Day Plan
}

# --- WEEKLY EXPIRY INDICES ONLY (₹500 - ₹1,000 BUDGET FRIENDLY) ---
INDICES = {
    "NIFTY 50": {"yf": "^NSEI",  "step": 50,  "lot": 75, "expiry": "Weekly Expiry (Thursday)"},
    "SENSEX":   {"yf": "^BSESN", "step": 100, "lot": 20, "expiry": "Weekly Expiry (Tuesday)"},
}

# --- COMPLETE NIFTY 50 UNIVERSE ---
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
    if ist.weekday() >= 5:
        return False
    mins = ist.hour * 60 + ist.minute
    return (9 * 60 + 15) <= mins <= (15 * 60 + 30)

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
        r = requests.post(
            url,
            json={"chat_id": CFG["telegram_chat_id"], "text": msg, "parse_mode": "HTML"},
            timeout=15,
        )
        print("Telegram Status:", r.status_code)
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
        return df.iloc[:-1].copy() if (interval in ("15m", "1h") and is_indian_market_open()) else df.copy()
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
# ADDED: SR CHANNEL (10) + EMA CROSS (9, 15) ENGINE
# ==============================================================================
def get_sr_channel_and_ema915(df):
    lookback = df.iloc[-11:-1]
    res_top = round(float(lookback["high"].max()), 2)
    res_bot = round(float(lookback[["open", "close"]].max(axis=1).max()), 2)
    sup_bot = round(float(lookback["low"].min()), 2)
    sup_top = round(float(lookback[["open", "close"]].min(axis=1).min()), 2)

    curr = df.iloc[-1]
    prev = df.iloc[-2]
    close_v = float(curr["close"])
    ema9_now, ema15_now = float(curr["ema9"]), float(curr["ema15"])
    ema9_prev, ema15_prev = float(prev["ema9"]), float(prev["ema15"])

    bull_cross = (ema9_prev <= ema15_prev) and (ema9_now > ema15_now)
    bear_cross = (ema9_prev >= ema15_prev) and (ema9_now < ema15_now)
    res_break = close_v > res_top
    sup_break = close_v < sup_bot

    if res_break and ema9_now > ema15_now:
        status = "SR RESISTANCE BREAKOUT + EMA 9/15 BUY 🚀"
    elif sup_break and ema9_now < ema15_now:
        status = "SR SUPPORT BREAKDOWN + EMA 9/15 SELL 📉"
    elif bull_cross:
        status = "FRESH EMA 9/15 BULLISH CROSS ⚡"
    elif bear_cross:
        status = "FRESH EMA 9/15 BEARISH CROSS ⚡"
    elif ema9_now > ema15_now:
        status = "EMA 9 > EMA 15 BULLISH (SR Channel Active) ✅"
    else:
        status = "EMA 9 < EMA 15 BEARISH (SR Channel Active) 🔻"

    return {
        "res_zone": f"{res_bot}–{res_top}",
        "sup_zone": f"{sup_bot}–{sup_top}",
        "res_break": res_break,
        "sup_break": sup_break,
        "bull_cross": bull_cross,
        "bear_cross": bear_cross,
        "status": status
    }

# ==============================================================================
# 1. LIVE MARKET PULSE & INDIA VIX SENTIMENT ENGINE
# ==============================================================================
def get_market_pulse():
    vix_val = 14.0
    vix_status = "CALM & TRENDING"
    buffer_mult = 1.0

    vix_df = fetch_data("^INDIAVIX", interval="1d", period="1mo")
    if vix_df is not None and len(vix_df) > 0:
        vix_val = round(float(vix_df.iloc[-1]["close"]), 2)
        if vix_val >= 20:
            vix_status = "HIGH FEAR (Wide SL Protection)"
            buffer_mult = 1.30
        elif vix_val >= 16:
            vix_status = "MODERATE VOLATILITY"
            buffer_mult = 1.15

    nifty_trend = "SIDEWAYS / RANGE 🟡"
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
# 2. FUNDAMENTAL QUALITY CHECK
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
    if pd.isna(atr) or atr <= 0:
        atr = entry * 0.012
    lookback = df_main.iloc[-CFG["swing_lookback"]:]
    r1, r2, r3 = CFG["rr_targets"]
    eff_buffer = CFG["base_hunt_buffer_atr"] * buffer_mult

    pdh = float(df_daily.iloc[-2]["high"]) if df_daily is not None and len(df_daily) >= 2 else None
    pdl = float(df_daily.iloc[-2]["low"]) if df_daily is not None and len(df_daily) >= 2 else None

    if direction == "BUY":
        retail_sl = float(lookback["low"].min())
        raw_sl = min(retail_sl - atr * eff_buffer, entry - atr * CFG["min_sl_atr"])
        if pdl and abs(raw_sl - pdl) < atr * 0.6:
            raw_sl = min(raw_sl, pdl - atr * 0.45)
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
# 4. WEEKLY EXPIRY OPTION SCANNER (NIFTY 50 & SENSEX + SR CHANNEL + EMA 9/15)
# ==============================================================================
def get_best_option_trade(vix_val, vix_status, buffer_mult, nifty_trend, market_live):
    candidates = []

    for name, meta in INDICES.items():
        df_15m = fetch_data(meta["yf"], interval="15m", period="10d")
        df_1h = fetch_data(meta["yf"], interval="1h", period="20d")
        df_1d = fetch_data(meta["yf"], interval="1d", period="1mo")
        if df_15m is None or df_1h is None or len(df_15m) < 15:
            continue

        df_15m = add_indicators(df_15m)
        df_1h = add_indicators(df_1h)
        sr_ema = get_sr_channel_and_ema915(df_15m)
        c15 = df_15m.iloc[-1]
        c1h = df_1h.iloc[-1]
        recent_15 = df_15m.iloc[-4:]

        adx_val = float(c15["adx"]) if not pd.isna(c15["adx"]) else 15.0
        rsi_val = float(c15["rsi"]) if not pd.isna(c15["rsi"]) else 50.0

        bull_score = 0
        bear_score = 0

        if c1h["close"] > c1h["ema50"]: bull_score += 20
        else: bear_score += 20

        if c1h["ema9"] > c1h["ema20"]: bull_score += 15
        else: bear_score += 15

        if c15["ema9"] > c15["ema15"]: bull_score += 20
        else: bear_score += 20

        if c15["close"] > c15["vwap"]: bull_score += 15
        else: bear_score += 15

        if (recent_15["ema9"] <= recent_15["ema15"]).any() and c15["ema9"] > c15["ema15"]:
            bull_score += 25
        if (recent_15["ema9"] >= recent_15["ema15"]).any() and c15["ema9"] < c15["ema15"]:
            bear_score += 25

        # SR Channel (10) Breakout / Breakdown Bonus
        if sr_ema["res_break"]: bull_score += 15
        if sr_ema["sup_break"]: bear_score += 15

        if 52 <= rsi_val <= 74: bull_score += 15
        elif 26 <= rsi_val <= 48: bear_score += 15

        bull_score += min(adx_val, 35)
        bear_score += min(adx_val, 35)

        if bull_score >= bear_score:
            direction, score = "BUY", bull_score
        else:
            direction, score = "SELL", bear_score

        setup_grade = "A+ CONFIRM BREAKOUT 🔥" if score >= 85 else "A-GRADE MOMENTUM SETUP ✅"
        candidates.append((score, setup_grade, name, meta, df_15m, df_1d, c15, direction, sr_ema))

    if not candidates:
        return None

    candidates.sort(key=lambda x: x[0], reverse=True)
    score, setup_grade, name, meta, df_15m, df_1d, c15, direction, sr_ema = candidates[0]

    spot = round(float(c15["close"]), 2)
    sl, t1, t2, t3, trap_note = calc_anti_hunt_levels(df_15m, df_1d, spot, direction, buffer_mult)

    lot = meta["lot"]
    step = meta["step"]
    target_prem = round(850 / lot, 1)
    atm = int(round(spot / step) * step)

    if direction == "BUY":
        strike = atm + (step * 2 if name == "NIFTY 50" else step * 3)
        opt_label = f"{strike} CE (CALL) 🟢"
    else:
        strike = atm - (step * 2 if name == "NIFTY 50" else step * 3)
        opt_label = f"{strike} PE (PUT) 🔴"

    ist_str = get_ist_now().strftime("%d-%b %I:%M %p IST")
    session_tag = "LIVE MARKET SIGNAL 🟢" if market_live else "KAL KE LIYE ADVANCE PLAN 🌙"

    return (
        f"🏆 <b>1. OPTION TRADING SIGNAL ({name})</b>\n"
        f"📅 <b>Expiry Type:</b> {meta['expiry']}\n"
        f"📡 <b>Mode:</b> {session_tag}\n"
        f"⭐ <b>Quality:</b> {setup_grade} (Score: {int(score)}/145)\n"
        f"💰 <b>Budget Plan:</b> ₹500 – ₹1,000 (1 Lot = {lot} Qty | Target Prem ~₹{target_prem})\n"
        f"🎯 <b>Action:</b> BUY <b>{opt_label}</b>\n"
        f"⏰ <b>Scan Time:</b> {ist_str}\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"📍 <b>{name} Spot Level:</b> {spot}\n"
        f"🛡️ <b>Smart Anti-Hunt Spot SL:</b> {sl}\n"
        f"   <i>(Protected beyond {trap_note})</i>\n"
        f"✅ <b>Spot Target 1:</b> {t1}\n"
        f"✅ <b>Spot Target 2:</b> {t2}\n"
        f"✅ <b>Spot Target 3:</b> {t3}\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"🧱 <b>SR Channel (10):</b> {sr_ema['status']}\n"
        f"   <i>(Res: {sr_ema['res_zone']} | Sup: {sr_ema['sup_zone']})</i>\n"
        f"🌐 <b>Market Pulse:</b> Nifty {nifty_trend} | VIX {vix_val} ({vix_status})\n"
        f"📊 <b>ADX:</b> {c15['adx']:.1f} | <b>RSI:</b> {c15['rsi']:.1f} | <b>EMA9/15:</b> {c15['ema9']:.1f}/{c15['ema15']:.1f}\n"
        f"⚠️ <i>Note: Weekly expiry mein ₹{CFG['opt_budget_min']}–₹{CFG['opt_budget_max']} premium confirm karke entry lein.</i>"
    )

# ==============================================================================
# 5 & 6. UNIFIED NIFTY 50 SCANNER (FAST STOCK + SWING TRADING + SR + EMA 9/15)
# ==============================================================================
def scan_best_stocks_and_swing(state, vix_val, buffer_mult, nifty_trend, now_ts, market_live):
    fast_candidates = []
    swing_candidates = []

    fast_cd = CFG["stock_cooldown_hours"] * 3600 if market_live else CFG["after_hours_cooldown_mins"] * 60
    swing_cd = CFG["swing_cooldown_hours"] * 3600 if market_live else CFG["after_hours_cooldown_mins"] * 60

    for yf_sym in NIFTY_50_STOCKS:
        df_1d = fetch_data(yf_sym, interval="1d", period="6mo")
        if df_1d is None or len(df_1d) < 60:
            continue

        df_1d = add_indicators(df_1d)
        sr_1d = get_sr_channel_and_ema915(df_1d)
        c1d = df_1d.iloc[-1]
        recent_1d = df_1d.iloc[-4:]
        price_1d = round(float(c1d["close"]), 2)

        # --- A. SWING TRADING SCORE (₹80 to ₹1,500) ---
        swing_key = f"SWING_{yf_sym}"
        if (80 <= price_1d <= CFG["swing_budget_max"]) and (now_ts - state.get(swing_key, 0)) >= swing_cd:
            vol_1d = float(c1d["vol_ratio"]) if not pd.isna(c1d["vol_ratio"]) else 1.0
            adx_1d = float(c1d["adx"]) if not pd.isna(c1d["adx"]) else 15.0
            rsi_1d = float(c1d["rsi"]) if not pd.isna(c1d["rsi"]) else 50.0

            if c1d["close"] > c1d["ema50"] and c1d["ema9"] > c1d["ema15"] and c1d["ema9"] > c1d["ema20"] and 45 <= rsi_1d <= 75:
                s_score = adx_1d + (vol_1d * 15) + (20 if (recent_1d["ema9"] <= recent_1d["ema15"]).any() else 0) + (15 if sr_1d["res_break"] else 0)
                swing_candidates.append((s_score, yf_sym, df_1d, price_1d, adx_1d, rsi_1d, vol_1d, sr_1d))

        # --- B. 1-4 DAY FAST STOCK SCORE (₹80 to ₹2,000) ---
        fast_key = f"FAST_{yf_sym}"
        if (80 <= price_1d <= CFG["fast_stock_budget_max"]) and (now_ts - state.get(fast_key, 0)) >= fast_cd:
            df_1h = fetch_data(yf_sym, interval="1h", period="25d")
            if df_1h is not None and len(df_1h) >= 55:
                df_1h = add_indicators(df_1h)
                sr_1h = get_sr_channel_and_ema915(df_1h)
                c1h = df_1h.iloc[-1]
                recent_1h = df_1h.iloc[-4:]
                entry_1h = round(float(c1h["close"]), 2)
                vol_1h = float(c1h["vol_ratio"]) if not pd.isna(c1h["vol_ratio"]) else 1.0
                adx_1h = float(c1h["adx"]) if not pd.isna(c1h["adx"]) else 15.0
                rsi_1h = float(c1h["rsi"]) if not pd.isna(c1h["rsi"]) else 50.0

                if c1h["close"] > c1h["ema50"] and c1h["ema9"] > c1h["ema15"] and 48 <= rsi_1h <= 75:
                    f_score = adx_1h + (vol_1h * 18) + (25 if (recent_1h["ema9"] <= recent_1h["ema15"]).any() else 0) + (15 if sr_1h["res_break"] else 0)
                    fast_candidates.append((f_score, yf_sym, df_1h, df_1d, entry_1h, adx_1h, rsi_1h, vol_1h, sr_1h))

    session_tag = "LIVE MARKET PICK 🟢" if market_live else "KAL KE LIYE STOCK PLAN 🌙"

    fast_msg = None
    if fast_candidates:
        fast_candidates.sort(key=lambda x: x[0], reverse=True)
        for f_score, yf_sym, df_1h, df_1d, entry, adx_1h, rsi_1h, vol_1h, sr_1h in fast_candidates[:5]:
            fund = check_fundamentals(yf_sym, state)
            if not fund["ok"]:
                continue
            sl, t1, t2, t3, trap_note = calc_anti_hunt_levels(df_1h, df_1d, entry, "BUY", buffer_mult)
            qty = max(1, int(CFG["fast_stock_budget_max"] // entry))
            invested = round(qty * entry, 2)
            stock_name = yf_sym.replace(".NS", "")
            state[f"FAST_{yf_sym}"] = now_ts
            fast_msg = (
                f"⚡ <b>2. 1–4 DAY FAST STOCK PICK: {stock_name}</b>\n"
                f"📡 <b>Mode:</b> {session_tag}\n"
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
                f"🧱 <b>SR Channel (10) & EMA 9/15:</b> {sr_1h['status']}\n"
                f"   <i>(Res: ₹{sr_1h['res_zone']} | Sup: ₹{sr_1h['sup_zone']})</i>\n"
                f"📊 <b>Tech & Vol:</b> ADX {adx_1h:.1f} | RSI {rsi_1h:.1f} | Vol <b>{vol_1h:.1f}x 🔥</b>\n"
                f"🏢 <b>Fundamentals:</b> Nifty 50 | P/E: {fund['pe']} | ROE: {fund['roe']} ✅"
            )
            break

    swing_msg = None
    if swing_candidates:
        swing_candidates.sort(key=lambda x: x[0], reverse=True)
        for s_score, yf_sym, df_1d, entry, adx_1d, rsi_1d, vol_1d, sr_1d in swing_candidates[:5]:
            fund = check_fundamentals(yf_sym, state)
            if not fund["ok"]:
                continue
            sl, t1, t2, t3, trap_note = calc_anti_hunt_levels(df_1d, df_1d, entry, "BUY", buffer_mult)
            qty = max(1, int(CFG["swing_budget_max"] // entry))
            invested = round(qty * entry, 2)
            stock_name = yf_sym.replace(".NS", "")
            state[f"SWING_{yf_sym}"] = now_ts
            swing_msg = (
                f"📈 <b>3. SWING TRADING PICK: {stock_name}</b>\n"
                f"📡 <b>Mode:</b> {session_tag}\n"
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
                f"🧱 <b>SR Channel (10) & EMA 9/15:</b> {sr_1d['status']}\n"
                f"   <i>(Res: ₹{sr_1d['res_zone']} | Sup: ₹{sr_1d['sup_zone']})</i>\n"
                f"📊 <b>Daily Tech:</b> ADX {adx_1d:.1f} | RSI {rsi_1d:.1f} | Vol <b>{vol_1d:.1f}x 🔥</b>\n"
                f"🏢 <b>Fundamentals:</b> Nifty 50 | P/E: {fund['pe']} | ROE: {fund['roe']} ✅"
            )
            break

    return fast_msg, swing_msg

# ==============================================================================
# MAIN 24x7 EXECUTION ENGINE
# ==============================================================================
def main():
    state = load_state()
    ist_now = get_ist_now()
    today_str = ist_now.strftime("%Y-%m-%d")
    now_ts = dt.datetime.now(dt.timezone.utc).timestamp()
    market_live = is_indian_market_open()

    if state.get("date") != today_str:
        state["date"] = today_str
        state["options_sent_today"] = 0

    vix_val, vix_status, buffer_mult, nifty_trend = get_market_pulse()

    opt_cd = CFG["option_cooldown_mins"] * 60 if market_live else CFG["after_hours_cooldown_mins"] * 60
    if (now_ts - state.get("last_opt_ts", 0)) >= opt_cd:
        if not market_live or state.get("options_sent_today", 0) < CFG["max_options_per_day"]:
            opt_msg = get_best_option_trade(vix_val, vix_status, buffer_mult, nifty_trend, market_live)
            if opt_msg:
                send_telegram(opt_msg)
                state["last_opt_ts"] = now_ts
                if market_live:
                    state["options_sent_today"] = state.get("options_sent_today", 0) + 1

    fast_msg, swing_msg = scan_best_stocks_and_swing(state, vix_val, buffer_mult, nifty_trend, now_ts, market_live)
    if fast_msg:
        send_telegram(fast_msg)
    if swing_msg:
        send_telegram(swing_msg)

    save_state(state)

if __name__ == "__main__":
    main()
