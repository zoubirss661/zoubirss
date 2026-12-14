import os, io, re, json, time, asyncio, logging, threading, functools, hashlib, hmac, copy
import datetime as dt
from concurrent.futures import ThreadPoolExecutor
import numpy as np, pandas as pd, requests, ccxt, matplotlib
import urllib.parse, concurrent.futures
# Optional adaptive-ML stack. Core bot remains available if not installed.
try:
    import joblib as _joblib
except Exception:
    _joblib = None
try:
    from sklearn.cluster import KMeans as _KMeans
    from sklearn.preprocessing import StandardScaler as _StandardScaler
except Exception:
    _KMeans = _StandardScaler = None
# ===================== RYMA HYBRID SIGNAL CORE =====================
# The live direction/entry decision is the deterministic 2H + 1H + 15M rules engine.
# Optional local ML features are auxiliary and are never presented as calibrated confidence.
matplotlib.use("Agg")
matplotlib.rcParams["font.family"] = ["DejaVu Sans", "Noto Naskh Arabic", "Amiri", "sans-serif"]
from matplotlib.figure import Figure
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.patches import FancyBboxPatch, Rectangle, Polygon, Circle, RegularPolygon
import matplotlib.patheffects as pe
from matplotlib.colors import LinearSegmentedColormap
try:
    import arabic_reshaper
    from bidi.algorithm import get_display
    def _ar_shape(s): return get_display(arabic_reshaper.reshape(s))
except Exception:
    def _ar_shape(s): return s
from telegram import (Update, InlineKeyboardButton, InlineKeyboardMarkup,
                      BotCommand, LinkPreviewOptions, CopyTextButton)
from telegram.constants import ParseMode
from telegram.ext import (ApplicationBuilder, CommandHandler, MessageHandler,
                          ContextTypes, filters, CallbackQueryHandler, TypeHandler)
try:
    from aiohttp import web as _aiohttp_web
except Exception:
    _aiohttp_web = None

def _e(k, d=""): return (os.getenv(k, d) or d).strip()
def _int(k, d=0):
    try: return int(_e(k, str(d)))
    except Exception: return d
def _chat(v):
    v = (v or "").strip()
    if not v: return None
    return int(v) if re.fullmatch(r"-?\d+", v) else v

BOT_TOKEN = _e("BOT_TOKEN")
CHANNEL_ID = _chat(_e("CHANNEL_ID"))
VIP_CHANNEL_ID = _chat(_e("VIP_CHANNEL_ID"))
ADMIN_ID = _int("ADMIN_ID", 0)  
GIST_ID = _e("GIST_ID")
GITHUB_TOKEN = _e("GITHUB_TOKEN")
WHALE_ALERT_KEY = _e("WHALE_ALERT_KEY")
ETHERSCAN_KEY = _e("ETHERSCAN_API_KEY")
ETH_WATCH = [a.strip().lower() for a in _e("ETH_EXCHANGE_ADDRESSES").split(",") if a.strip()]
ETH_MIN_TX = 100
CONTACT_LINK = _e("CONTACT_LINK")
CHANNEL_LINK = _e("CHANNEL_LINK", "https://t.me/rym_rima16")
VIP_INVITE_LINK = _e("VIP_INVITE_LINK", "https://t.me/+gTMJiBiiC_IyZjZk")
CONTACT_URL = f"https://t.me/{CONTACT_LINK.lstrip('@')}" if CONTACT_LINK else CHANNEL_LINK
PAYMENT_INFO = _e("PAYMENT_INFO")
PROTECT = _e("PROTECT_CONTENT", "1") == "1"
FREE_MIRROR_DELAY_SECONDS = max(60, min(86400, _int("FREE_MIRROR_DELAY_SECONDS", 900)))
# Adaptive AI layer (optional until a properly walk-forward-trained model is deployed)
RYMA_AI_ENABLED = _e("RYMA_AI_ENABLED", "1") == "1"
RYMA_AI_PROVIDER = "hybrid_rules"  # local deterministic MTF rules; optional ML is auxiliary
RYMA_AI_API_KEY = _e("RYMA_AI_API_KEY", _e("OPENAI_API_KEY"))
RYMA_AI_BASE_URL = _e("RYMA_AI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
RYMA_AI_MODEL = "Ryma SYS 2H long/short rules"
RYMA_AI_TIMEOUT = max(15, _int("RYMA_AI_TIMEOUT", 45))
RYMA_AI_MAX_TOKENS = max(300, min(3000, _int("RYMA_AI_MAX_TOKENS", 600)))
# Free-tier protection: serialize calls, keep below the observed 8 RPM ceiling,
# and cap daily requests. Values can be overridden in Railway if Google changes quotas.
RYMA_AI_MIN_INTERVAL = max(5, _int("RYMA_AI_MIN_INTERVAL", 8))
RYMA_AI_DAILY_CALL_CAP = max(1, _int("RYMA_AI_DAILY_CALL_CAP", 20))
RYMA_AI_USAGE_PATH = _e("RYMA_AI_USAGE_PATH", os.path.join(os.path.dirname(os.path.abspath(__file__)), "ryma_ai_usage.json"))
RYMA_AI_BACKTEST_MAX_CALLS = max(100, min(3000, _int("RYMA_AI_BACKTEST_MAX_CALLS", 1200)))
RYMA_AI_TEMPERATURE = 0.1
RYMA_ML_ENABLED = True  # optional auxiliary classifier; the MTF rules engine controls live decisions
RYMA_ML_MODEL_PATH = "models/ryma_local_model.joblib"
RYMA_ML_MIN_PROB = 0.55
RYMA_AI_CACHE_TTL = max(60, _int("RYMA_AI_CACHE_TTL", 300))
RYMA_AI_DECISION_CACHE_TTL = max(300, _int("RYMA_AI_DECISION_CACHE_TTL", 21600))
RYMA_CVD_TRADES = max(100, min(1000, _int("RYMA_CVD_TRADES", 500)))
MAINTENANCE = _e("MAINTENANCE", "0") == "1"
BRAND = "💎 Ryma Crypto 💎"
BOT_VERSION = "Ryma Crypto RC8.9.7-2H · SYS primary TF=2h · engines/channels on 2H · 2026-12-14"
# PRINCIPLE: alerts & analysis only — never places exchange orders
CYCLE_RADAR = 900
WHALE_MIN_USD = 500000

# Optional TrendSpider -> Ryma webhook bridge. Disabled until Railway variables are set.
TRENDSPIDER_ENABLED = _e("TRENDSPIDER_ENABLED", "0") == "1"
TRENDSPIDER_SECRET = _e("TRENDSPIDER_SECRET")
TRENDSPIDER_PORT = max(1, min(65535, _int("PORT", _int("TRENDSPIDER_PORT", 8080))))
TRENDSPIDER_MAX_SKEW_SEC = max(30, min(1800, _int("TRENDSPIDER_MAX_SKEW_SEC", 300)))
TRENDSPIDER_QUEUE_MAX = max(10, min(1000, _int("TRENDSPIDER_QUEUE_MAX", 100)))

RISK_WARNING_AR = "⚠️ <i>التداول ينطوي على مخاطر عالية. البوت للتنبيه والتحليل فقط ولا ينفّذ صفقات. ليست نصيحة مالية.</i>"
RISK_WARNING_EN = "⚠️ <i>Trading involves high risk. This bot is alerts/analysis only and does not execute trades. Not financial advice.</i>"
NO_PREVIEW = LinkPreviewOptions(is_disabled=True)

def _btn(text, style=None, **kw):
    """أزرار بمظهر سكانر: 🟢 أخضر / 🔵 أزرق / 🟡 ذهبي / 🔴 خطر.
    تيليجرام لا يدعم ألوان CSS؛ نعتمد إيموجي + style إن توفر."""
    t = text or ""
    if style is None:
        if t.startswith("❌") or "إغلاق" in t or "Close" in t:
            style = "danger"
        elif any(x in t for x in ("اشترك", "Subscribe", "VIP", "ذهبية", "سبوت", "أرباح", "🚀", "🌱")):
            style = "success"
        elif any(x in t for x in ("شارت", "Chart", "تحديث", "Refresh", "تحليل", "رادار", "فحص", "⚡", "📊")):
            style = "primary"
        elif any(x in t for x in ("ذهبي", "💎", "⭐", "🏆")):
            style = "primary"
    # بادئات لونية إن لم تكن موجودة
    if style == "success" and not any(t.startswith(e) for e in ("🟢", "✅", "🌱", "🚀", "💎")):
        t = "🟢 " + t
    elif style == "primary" and not any(t.startswith(e) for e in ("🔵", "⚡", "📊", "🔮", "🐋")):
        t = "🔵 " + t
    elif style == "danger" and not t.startswith(("❌", "🔴")):
        t = "🔴 " + t
    try:
        return InlineKeyboardButton(t, style=style, **kw) if style else InlineKeyboardButton(t, **kw)
    except TypeError:
        return InlineKeyboardButton(t, **kw)

EXCLUDE_TICKERS = {"MU","SPCX","SNXX","SOXS","CL","TSLA","AAPL","NVDA","META","GOOG","AMZN","MSFT","NFLX","AMD","INTC","BABA","COIN","MSTR","GME","AMC"}

# Tokenised equities / commodities listed on crypto venues (OKX, Gate, ...).
# They are NOT crypto pairs: never scan, grade or publish them as coin signals.
TOKENIZED_TRADFI = {
    "XNVDA","XTSLA","XAAPL","XMSFT","XGOOGL","XAMZN","XMETA","XAMD","XINTC","XNFLX",
    "XQQQ","XSPY","XSPCX","XSOXL","XCRCL","XMSTR","XSNDK","XSKHY","XMU","XCOIN",
    "XHOOD","XPLTR","XAVGO","XTSM","XBRK","XJPM","XGS","XBA","XAU","XAUT","PAXG",
    "XAG","XPT","XCL","XNG","XEUR","XGBP","XJPY",
}
EXCLUDE_TICKERS |= TOKENIZED_TRADFI

REFERRAL_LINKS = {
    "binance": ("Binance","https://www.binance.com/register?ref=WELCOMBAKC"),
    "okx":     ("OKX","https://okx.com/join/QW22UB2Y"),
    "bybit":   ("Bybit","https://www.bybit.com/invite?ref=A3YBDWZ"),
    "gateio":  ("Gate","https://www.gate.com/ar/referral/registry?ref=VANEUF1XBW"),
    "mexc":    ("MEXC","https://s.mexc.com/referral/o0HbNZxKxg"),
    "kucoin":  ("KuCoin","https://www.kucoin.com/r/rf/CXEJQGFK"),
    "bitget":  ("Bitget","https://www.bitget.com/ar/referral/register?clacCode=UX7TVDCT"),
    "bingx":   ("BingX","https://bingxdao.com/invite/6Y2TXMV4/"),
}

PLATFORM_META = {
    "binance":{"emoji":"🟡","name":"Binance Square","tags":"#Binance","ref":"binance"},
    "bybit":{"emoji":"🔵","name":"Bybit","tags":"#Bybit","ref":"bybit"},
    "okx":{"emoji":"⚫","name":"OKX","tags":"#OKX","ref":"okx"},
    "bitget":{"emoji":"🟢","name":"Bitget","tags":"#Bitget","ref":"bitget"},
    "kucoin":{"emoji":"🟢","name":"KuCoin","tags":"#KuCoin","ref":"kucoin"},
    "gateio":{"emoji":"⚪","name":"Gate.io","tags":"#Gate","ref":"gateio"},
    "twitter":{"emoji":"🐦","name":"Twitter (X)","tags":"#Crypto","ref":"binance"},
    "telegram":{"emoji":"📱","name":"Telegram","tags":"#Crypto","ref":"binance"},
    "facebook":{"emoji":"📘","name":"Facebook","tags":"#Crypto","ref":"binance"},
    "whatsapp":{"emoji":"💬","name":"WhatsApp","tags":"#Crypto","ref":"binance"},
    "reddit":{"emoji":"🔴","name":"Reddit","tags":"#Crypto","ref":"binance"},
    "discord":{"emoji":"🎮","name":"Discord","tags":"#Crypto","ref":"binance"},
}

def referral_for(source):
    s = (source or "binance").lower()
    if s.startswith("binance"): s = "binance"
    return REFERRAL_LINKS.get(s, REFERRAL_LINKS["binance"])

def display_source(src):
    s = (src or "binance_fut").lower()
    if s in ("binance","binance_fut","binance_usdm"): return "BINANCE FUTURES"
    if s == "binance_spot_mirror": return "BINANCE SPOT (DEGRADED)"
    if s.endswith("_linear_swap"): return f"{s.split('_',1)[0].upper()} USDT-M FUTURES"
    if "future" in s or "swap" in s or "perp" in s: return s.upper()
    return f"{s.upper()} (CHECK MARKET TYPE)"

def coin_link(sym, source="binance_fut"):
    s = (source or "binance").lower(); u = sym.upper()
    if s.endswith("_linear_swap"): s=s.split("_",1)[0]
    if s in ("binance_fut", "binance_usdm", "binance"): return f"https://www.binance.com/futures/{u}USDT?ref=WELCOMBAKC"
    if s == "okx": return f"https://www.okx.com/trade-swap/{u.lower()}-usdt-swap"
    if s == "bybit": return f"https://www.bybit.com/trade/usdt/{u}USDT"
    if s == "gateio": return f"https://www.gate.com/futures/USDT/{u}_USDT"
    if s == "mexc": return f"https://futures.mexc.com/exchange/{u}_USDT"
    if s == "kucoin": return f"https://www.kucoin.com/futures/trade/{u}USDTM"
    if s == "bitget": return f"https://www.bitget.com/futures/usdt/{u}USDT"
    if s == "bingx": return f"https://bingx.com/en-us/perpetual/{u}-USDT/"
    return REFERRAL_LINKS["binance"][1]

FAST_EXCHANGES = ["okx","bybit","gateio","mexc","kucoin","bitget","htx","binance"]
EXCHANGES = ["okx","bybit","gateio","mexc","kucoin","bitget","htx","binance","bingx","lbank","bitmart","poloniex"]
BINANCE_FAPI_BASE = "https://fapi.binance.com"
BINANCE_SPOT_MIRRORS = ["https://data-api.binance.vision","https://api1.binance.com","https://api2.binance.com","https://api3.binance.com"]
BINANCE_INTERVAL_MAP = {"15m":"15m","30m":"30m","1h":"1h","2h":"2h","4h":"4h","1d":"1d"}

MAJORS = {"BTC","ETH","BNB","SOL","XRP","ADA","DOGE","AVAX","LINK","DOT","LTC","TRX"}
CORE_COINS = ["BTC","ETH","BNB","XRP","ADA","DOGE","AVAX","LTC","NEAR","SUI","ATOM","TRX","BONK","OP"]
MEME_COINS = ["TIA","FLOKI","INJ"] 
ALPHA_COINS = ["ETH","BNB","SOL","SUI","NEAR","INJ","TIA","FLOKI","APT","ARB"]
COINS = CORE_COINS + MEME_COINS
WEAK_COINS = {"TRUMP","FIL","WLD","WLFI","TRX"}   # backtest (2y): worst performers by far — excluded from autopost entirely. TRX was already soft-tagged "weak" (grade B, SHORT) in SYS_CFG but the fixed-universe /bt ALL backtest confirmed it is net negative (-11.0R/74 trades, PF well under 1), so it is now fully excluded rather than just downgraded
DAILY_EXCLUDE = {"BTC","ETH","BNB","SOL","XRP","DOGE","ADA","TRX","LTC","DOT","LINK","AVAX","TON","SHIB","PEPE","USDC","FDUSD","TUSD","USDT","DAI","BUSD","USDP","USDD","USDE","PYUSD","EUR","AEUR"} | EXCLUDE_TICKERS
STABLES = {"USDC","FDUSD","TUSD","USDT","DAI","BUSD","USDP","USDD","USDE","PYUSD","EUR","AEUR"}

POINTS_DAILY = 1; POINTS_PROMO = 5; POINTS_REFERRAL = 20
VIP_THRESHOLD = 200; VIP_REWARD_DAYS = 1
ALPHA_MAJORS_EXCLUDE = {"BTC","ETH","BNB","SOL","XRP","ADA","DOGE","AVAX","LINK","DOT","LTC","TRX","TON","SHIB","PEPE","USDC","FDUSD","TUSD","USDT","DAI","BUSD","USDP","USDD","USDE","PYUSD"}
TRIAL_DAYS = 7
VIP_FORCE_DAY = 12 
FEE, SLIP = 0.0008, 0.0005
TF_MS = {"15m":900_000,"30m":1_800_000,"1h":3_600_000,"2h":7_200_000,"4h":14_400_000,"1d":86_400_000}
CANDLE_TTL, PRICE_TTL = 180, 10  # live trade events need a fresh quote on each tracker pass
MIN_BARS = 215; CHART_BARS = 90; SCAN_WORKERS = 4; MAX_OPEN = 100
VIP_POSTS_PER_CYCLE=3; FREE_POSTS_PER_CYCLE=5; FREE_MAX_PER_DAY=16; VIP_MAX_PER_DAY=12  # owner targets: FREE 10-16 / VIP 7-12 per day (caps; minimums are reached only by real setups)
CYCLE_AUTOPOST=300; CYCLE_SHORT_FREE=14400; CYCLE_MARKET_SUMMARY=16200  # scan for fresh entries every 5 minutes
CYCLE_PREDICT=1800; CYCLE_ALPHA_SUMMARY=14400; CYCLE_BOTTOMS_AUTO=21600   # tightened from 4h to 30min per owner request: catch forming setups sooner, closer to real-time
CYCLE_GOLDEN=18000; CYCLE_PROMO=604800; CROSS_CHECK_INTERVAL=3600
SMART_PROFIT_DAYS=99; SMART_MAX_AGE_DAYS=99; SMART_FORCE_DAYS=99   # live-only early exits OFF (RC8 fix: the old value 3 closed trades after 72h with a stale R); only the 96h time stop applies
SMART_FILL_TRIGGER=0.8; CLEANUP_EVERY_CYCLES=12
BE_OFFSET_R=0.05; TRAIL_ATR=2.0; MAX_HOLD_HOURS=96; MAX_HOLD=48   # hard cap: 96 hours (48 x 2H bars)
HARD_MAX_HOLD_HOURS=96      # no trade may live longer than this (enforced in _sys_clean, new_trade and the tracker)
ALLOW_TREND_MODE=False  # keep unlimited multi-week trend mode OFF; daily trend is used for ranking while trade alerts remain capped at 96h
MIN_SIGNAL_VOL_USDT=50_000.0  # minimum 24h USDT-M Futures quote volume requested by owner
ALLOW_DEGRADED_SOURCE=os.getenv("ALLOW_DEGRADED_SOURCE","1").strip().lower() in ("1","true","yes")  # owner-approved: linear-Futures fallback venues (OKX/Bybit/...) are used when Binance is blocked; spot candles are never used for signals
DRIFT_AGAINST_ATR=0.8; DRIFT_CHASE_ATR=1.1                        # price vs signal-bar close, in 2H ATR: moved against us / already ran in our direction (relaxed: fewer valid signals were being cancelled by small drift)
SIGNAL_MAX_AGE_MIN=120  # publish any valid signal of the closed 2H bar: window = the full 2 hours (drift/entry filters still reject stale entries)

# ===== Ryma v10: single source of truth (live signals, radars, tracking and /bt all read THESE numbers) =====
V10_RR=(1.0,1.7,2.6,3.8); V10_FRACS=(0.35,0.30,0.20,0.15)      # targets in R and the share closed at each
V10_ATR_MULT=1.6; V10_RISK_MIN_PCT=0.0035; V10_RISK_MAX_PCT=0.025  # stop = 1.6*ATR(15m) clamped to 0.35%..2.5%
V10_EXEC_TF="15m"; V10_MAX_HOLD_BARS=384                          # 384 x 15m = 96 hours maximum
# ===== SYS: independent LONG / SHORT systems (research files systems.py / final_systems.py) =====
SYS_TF="2h"; SYS_MIN_BARS=640; SYS_FETCH_BARS=900; SYS_RVOL_MIN=1.2
SYS_CFG={1:dict(name="L_vol_break",stop=4.0,trail=5.0,vol=0.20,weak={"LTC","DOT"}),
         -1:dict(name="S_keltner",stop=3.0,trail=4.0,vol=0.30,weak={"TRX"})}
SYS_MARGIN_PCT=0.10          # every trade uses 10% of capital as margin
SYS_LEV_MAX=20               # absolute leverage ceiling
SYS_LIQ_FRAC=0.6             # stop must sit within 60% of the liquidation distance (1/lev)
SYS_REF_ATR=(1.0,2.0,3.0,4.0)  # informational reference levels in 2H ATR units (swing exits by trailing stop, no fixed target)
SYS_DEFAULTS=dict(lev=3,cap_h=96,long=True,short=True,mode="dyn",stop_k=1.2,tp_k=1.0,long_engine="vol_break",short_engine="keltner",regime="off")   # default = dynamic 2H LONG/SHORT alerts; daily trend is a priority filter, max hold remains 96h
# ===== RC8 dynamic exit plan ("dyn"): stop from structure+ATR, 4 real targets, BE after TP1, trailing after TP2, 96h cap =====
DYN_STOP_ATR=(1.8,2.8)       # initial stop distance clamp in 2H ATR (widened from 1.5-2.5: backtest showed 839/2216 trades = 37.9% hit the hard stop outright — a large share look like normal-volatility noise catching a too-tight stop, not a wrong direction)
DYN_STOP_PCT=(0.025,0.065)   # ...and never tighter than 2.5% nor (unless the ATR distance itself is wider) wider than 6.5% of price
DYN_TP_MIN_PCT=0.025         # RC8.1: TP1 is never closer than 2.5% of entry price
DYN_TP_MAX_PCT=0.080         # tightened per owner request: TP4 is never farther than 8% of entry price (was 12% — too far/slow to realistically hit)
DYN_TP_MAX_ATR_REACH=4.5     # ...nor farther than 4.5 ATR(2H) (so it is reachable sooner, inside 96h, on low-volatility coins)
DYN_MIN_GAP_PCT=0.008        # minimum 0.8% between consecutive targets
DYN_MAX_STOP_PCT=8.0         # a dyn setup whose stop would be wider than 8% of price is NOT published (raised from 7%: the wider swing-stop buffer was pushing ~28% of setups past the old 7% cutoff, so they were silently dropped instead of published — this recovers that volume while keeping the noise-reduction benefit)
DYN_TP_R=(1.0,1.8,2.8,4.0)   # base target distances in units of the stop distance (then scaled by trend strength / compressed to stay reachable)
DYN_FRACS=(0.30,0.25,0.25,0.20)   # share of the position closed at TP1..TP4
DYN_TP_MIN_R=0.8             # TP1 is never closer than 0.8R
DYN_TP_MAX_ATR=8.0           # TP4 is never farther than 8 ATR (reachable inside 96h)
DYN_MIN_GAP_ATR=0.35         # minimum gap between consecutive targets
DYN_SNAP_R=0.30              # a target within 0.30R of a swing level is placed just before that level
DYN_BE_R=0.05                # stop moves to entry+0.05R after TP1
DYN_TRAIL_ATR=2.5            # after TP2 the remainder trails the extreme by 2.5 ATR (stop only ever tightens)
DYN_PIV=3; DYN_LOOKBACK=300  # fractal swing pivots (3 bars each side) over the last 300 closed 2H bars
LONG_ENGINES=("vol_break","keltner","ema_adx","donchian_ens"); SHORT_ENGINES=("keltner","adx_obv","donchian_ens")
DONCH_LENS=(10,20,40,60,90,120); DONCH_MIN=4       # research engine: fresh signal when >=4 of 6 Donchian(close) channels break at once (ensemble idea, 2H bars)
REGIMES=("off","btc200")                          # optional market-regime gate: LONG only when BTC>EMA200(2H), SHORT only when BTC<EMA200
TREND_NS=(20,40,80)          # adaptive Donchian look-backs (days); n* = the largest one the close breaks
TREND_GATE_N=200             # BTC daily SMA gate: longs only while BTC close > SMA200
TREND_MIN_BARS=25            # new listings allowed from 25 closed daily bars (20d channel needs 21); under 80 days gets an explicit "new coin" warning
SYS_MIN_BARS_TREND=300       # 2H context frame for the trend plan (chart / patterns only)
TREND_WARM=210               # replay warm-up (gate needs 200 daily bars)
TREND_REF_PCT=(0.02,0.04,0.08,0.12)   # reference levels (+2/+4/+8/+12%): shown as targets and ticked when touched; the trend trade itself exits only by the trailing stop
TREND_NAME="T_trend1d"
SHOW_SIZING=_e("SHOW_SIZING","0")=="1"   # default OFF: no margin / leverage / capital-risk text in signals or /bt (results in R and price % only). SHOW_SIZING=1 brings it back
LADDER_STOP=0.03                    # ladder plan: hard stop 3% under entry (2% was too tight on your data: PF 1.2, avg +0.2%)
LADDER_TPS=(0.02,0.04,0.08,0.12)    # real targets 2/4/8/12% ; 40/30/20/10% of the position ; stop -> entry after TP1
LADDER_FRACS=(0.40,0.30,0.20,0.10)
LADDER_NAME="T_ladder"
SCALP_TP_ATR=(0.6,1.0,1.5,2.0)      # targets in units of ATR(14) on 1H (x tp_k)
SCALP_FRACS=(0.40,0.30,0.20,0.10)   # share of the position closed at each target
SCALP_STOP_PCT=(0.25,3.0)           # stop distance clamp, % of price
SCALP_BE_R=0.05
FUNDING_8H=0.0001                                                # funding estimate charged per 8h held (live + /bt)
ALLOW_C_POSTS=True  # publish grade-C forming/watch alerts with an explicit higher-risk disclaimer
FREE_TP_COUNT=2; VIP_TP_COUNT=4                                  # FREE gets 2 targets; VIP gets all 4
VIP_B_PER_DAY=_int("VIP_B_PER_DAY",4); VIP_B_MIN_SCORE=_int("VIP_B_MIN_SCORE",7)   # best B setups are ALSO sent to VIP (4 targets)
VIP_RESULTS_IN_FREE=_e("VIP_RESULTS_IN_FREE","1")=="1"         # mirror VIP results (wins AND losses) into FREE as teasers
VIP_CHART_MODE=_e("VIP_CHART_MODE","pattern").lower()           # pattern = chart only for A trades / when a pattern is detected
RYMA_AUTOPOST=not TRENDSPIDER_ENABLED   # one switch only: TRENDSPIDER_ENABLED=1 -> TrendSpider alone; 0 -> internal scanner alone (no separate override, so the two engines can never run together)
SHORT_FREE_LOOP=_e("SHORT_FREE_LOOP","0")=="1"                  # legacy RSI-only short list for FREE: off by default
BT_MAX_DECISIONS=max(200,min(50000,_int("BT_MAX_DECISIONS",20000)))
SHADOW_MAX_OPEN=60

# ===== v10 tunables: ONE parameter set shared by live signals, tracking and every backtest ========================
V10_RR_SETS={"base":(1.0,1.7,2.6,3.8),"runner":(1.5,2.5,4.0,6.0)}
REAL_FEE=0.0005; REAL_SLIP=0.0002     # realistic majors cost (taker 0.05% + 0.02% slippage per side), shown next to the configured one

def in_cooldown(sym): return False   # SYS systems have no cooldown rule (not part of the researched rules)
MIN_DAILY_VOLUME_USD=MIN_SIGNAL_VOL_USDT; VIP_MIN_LIQUIDITY=MIN_SIGNAL_VOL_USDT; RISK_SIZE={"A+":0.10,"A":0.10,"B":0.08,"C":0.05}
PREDICT_BB_SQZ=0.75; PREDICT_VOL_BUILDUP=1.4; PREDICT_RSI_NEUTRAL=(42,58)
PREDICT_OI_CHANGE_MIN=3.0; PREDICT_FUNDING_EXTREME=0.05; PREDICT_TOP_N=10; PREDICT_TF="2h"
BOTTOM_MIN_DIFF=-60; BOTTOM_MAX_DIFF=-10; BOTTOM_RSI_RANGE=(25,55)
BOTTOM_MIN_VOL_RATIO=0.8; BOTTOM_MIN_REBOUND=1.5; BOTTOM_AVOID_BREAK=0.98
SR_LOOKBACK=50; SR_MERGE_PCT=0.5
FIB_LEVELS=[0.236,0.382,0.5,0.618,0.786,1.272,1.618]
MACD_FAST,MACD_SLOW,MACD_SIGNAL=12,26,9
DAILY_LONGS=2; DAILY_SHORTS=2; DAILY_TP_COUNT=4; DAILY_TOP_N=20
DAILY_MIN_CHANGE=10.0; DAILY_MIN_VOLUME=50_000  # 24h movers: start monitoring from +/-10% with >=$50k quote volume

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("ryma")
# httpx يطبع رابط كل طلب وفيه التوكن كاملاً: نخفضه حتى لا يتسرب التوكن في الـlogs ولتقليل الضجيج
for _n in ("httpx","httpcore","telegram.ext.Updater"): logging.getLogger(_n).setLevel(logging.WARNING)
START_TS = time.time(); DAY = 86400
def now_s(): return int(time.time())

KEYS = ["users","vip","signals","history","posted","settings","portfolios"]
DEFAULTS = {"users":{},"vip":{},"signals":[],"history":[],"posted":{},"portfolios":{},
    "settings":{"maintenance":_e("MAINTENANCE","0")=="1","multi_exchange":True}}

class Store:
    def __init__(self, local_path="data_local.json"):
        self.lock=threading.RLock(); self.local_path=local_path
        self.data=json.loads(json.dumps(DEFAULTS)); self.dirty=set()
        self.fname={k:k+".json" for k in KEYS}
        self.remote_ok,self.remote_msg=False,"in-memory"; self._load()
    def _hdr(self): return {"Authorization":f"Bearer {GITHUB_TOKEN}","Accept":"application/vnd.github+json"}
    def _load(self):
        if GIST_ID and GITHUB_TOKEN:
            try:
                r=requests.get(f"https://api.github.com/gists/{GIST_ID}",headers=self._hdr(),timeout=20)
                r.raise_for_status(); files=r.json().get("files",{})
                for k in KEYS:
                    f=files.get(k+".json")
                    if not f: continue
                    txt=f.get("content")
                    if f.get("truncated"):
                        txt=requests.get(f["raw_url"],headers=self._hdr(),timeout=20).text
                    val=json.loads(txt) if txt and txt.strip() else DEFAULTS[k]
                    if type(val) is type(DEFAULTS[k]): self.data[k]=val
                self.remote_ok,self.remote_msg=True,"Gist OK"; return
            except Exception as e: self.remote_msg=f"Gist fail: {str(e)[:60]}"
        if os.path.exists(self.local_path):
            try:
                with open(self.local_path,encoding="utf-8") as fh: self.data.update(json.load(fh))
            except Exception as _ex: log.debug('ignored: %s', _ex)
    def save(self,*keys):
        with self.lock: self.dirty.update(keys)
    def flush(self):
        with self.lock:
            keys = list(self.dirty)
            if not keys: return
            if "users" in keys and len(json.dumps(self.data["users"], ensure_ascii=False)) > 900_000:
                cutoff = time.time() - 90*DAY
                vip_ids = set(self.data.get("vip", {}).keys())
                self.data["users"] = {k: v for k, v in self.data["users"].items()
                                      if (v.get("last_seen") or 0) > cutoff or k in vip_ids}
            if "history" in keys:
                self.data["history"] = self.data["history"][-800:]
            snap = {k: json.dumps(self.data[k], ensure_ascii=False) for k in keys}
            if not self.remote_ok:
                try:
                    with open(self.local_path, "w", encoding="utf-8") as fh:
                        json.dump(self.data, fh, ensure_ascii=False)
                except Exception as e:
                    self.remote_msg = f"local save fail: {str(e)[:60]}"
                self.dirty.clear(); return
        try:
            r = requests.patch(f"https://api.github.com/gists/{GIST_ID}",
                               headers=self._hdr(), timeout=25,
                               json={"files":{self.fname[k]:{"content":snap[k]} for k in keys}})
            r.raise_for_status()
            with self.lock: self.dirty.difference_update(keys)
        except Exception as e:
            self.remote_msg = f"flush fail: {str(e)[:60]}"
            # Remote write failed: keep a local snapshot so a restart cannot
            # reload a stale Gist and silently drop everything written since boot.
            try:
                with self.lock:
                    with open(self.local_path, "w", encoding="utf-8") as fh:
                        json.dump(self.data, fh, ensure_ascii=False)
            except Exception as _ex: log.debug('local backup failed: %s', _ex)
    def start_flusher(self,every=20):
        def loop():
            while True:
                time.sleep(every)
                try: self.flush()
                except Exception as _ex: log.debug('ignored: %s', _ex)
        threading.Thread(target=loop,daemon=True).start()
store=Store()

def detect_lang(text):
    if not text: return "ar"
    if re.search(r'[\u0600-\u06FF]',text): return "ar"
    if re.search(r'[a-zA-Z]',text): return "en"
    return "ar"

def get_user_lang(uid):
    with store.lock:
        u=store.data["users"].get(str(uid),{})
        return u.get("lang","en")

def set_user_lang(uid,lang):
    with store.lock:
        if str(uid) in store.data["users"]:
            store.data["users"][str(uid)]["lang"]=lang; store.save("users")

TEXTS = {
    "ar": {
        "analyzing": "⏳ جارٍ تحليل {sym}...",
        "not_found": "❌ لم يتم العثور على العملة: {sym}",
        "no_data": "⚠️ البيانات غير متوفرة حالياً.",
        "error": "⚠️ حدث خطأ أثناء التحليل.",
        "invalid_symbol": "📝 إدخال رمز عملة صحيح.",
        "not_supported": "⛔ هذا الرمز غير مدعوم (أسهم أو غير متاح).",
        "maintenance": "🔧 صيانة.\n📞 {contact}",
        "blocked": "⛔ انتهت التجربة.\n📞 {contact}",
        "warning_trial": "⚠️ تنبيه: تجربتك المجانية تنتهي خلال {left} أيام.\n💎 استعد للاشتراك في VIP للاستمرار دون انقطاع.",
        "wait_3s": "⏳ انتظار 3 ثوان...",
        "vip_only": "🔒 VIP فقط",
        "admin_only": "⛔ للأدمن فقط",
        "welcome": "أهلاً {name}! 👋\n\nمرحباً بك في بوت **Ryma Crypto** للتحليل الفني الذكي.\n\n📌 **طريقة الاستخدام:**\nفقط أرسل اسم أي عملة (مثل BTC أو ETH) وسأقوم بتحليلها فوراً وتزويدك بـ:\n- نقاط الدخول والخروج.\n- 4 أهداف ذكية.\n- وقف الخسارة المناسب.\n- النماذج الفنية.\n\n📊 الأزرار بالأسفل تتيح لك الوصول السريع لحاسبة المخاطر، محفظتك، والشارتات.",
        "risk_btn": "🧮 حاسبة المخاطر",
        "port_btn": "📊 محفظتي",
        "chart_btn": "📈 شارت TradingView",
        "pat_btn": "🕯️ النماذج",
        "news_btn": "📰 الأخبار",
        "refs_btn": "🌐 المنصات",
        "vip_btn": "💎 اشترك VIP",
        "free_btn": "🆓 القناة المجانية",
        "contact_btn": "📞 تواصل معنا",
        "refresh_btn": "🔄 تحديث",
        "close_btn": "❌ إغلاق",
        "calc_prompt": "🧮 **حاسبة إدارة المخاطر ({sym})**\n\nأرسل رأس مالك ونسبة المخاطرة مفصولة بمسافة.\nمثال: `1000 2`",
        "port_prompt": "📊 **إضافة {sym} للمحفظة**\n\nكم المبلغ الذي استثمرته بالدولار؟\nمثال: `100`",
        "risk_res": "🧮 **نتيجة إدارة المخاطر لـ {sym}:**\n\n💰 رأس المال: ${cap}\n🛑 المخاطرة ({risk_pct}%): ${risk_amt:.2f}\n➡️ حجم العقد: {size:.4f}\n💵 قيمة الصفقة: ${value:.2f}\n\n⚙️ **الرافعة المقترحة:** {lev:.1f}x\n<i>(استخدم دائماً العزل Isolated)</i>",
        "risk_err": "⚠️ صيغة خاطئة (مثال: 1000 2)",
        "port_added": "✅ تمت إضافة {sym} إلى محفظتك (${amount}).",
        "port_err": "⚠️ أرسل رقماً صحيحاً (مثال: 100)",
    },
    "en": {
        "analyzing": "⏳ Analyzing {sym}...",
        "not_found": "❌ Coin not found: {sym}",
        "no_data": "⚠️ Data currently unavailable.",
        "error": "⚠️ An error occurred.",
        "invalid_symbol": "📝 Please enter a valid coin symbol.",
        "not_supported": "⛔ This symbol is not supported.",
        "maintenance": "🔧 Maintenance.\n📞 {contact}",
        "blocked": "⛔ Trial expired.\n📞 {contact}",
        "warning_trial": "⚠️ Heads up: your free trial ends in {left} days.\n💎 Get ready to subscribe to VIP to keep access.",
        "wait_3s": "⏳ Please wait 3 seconds...",
        "vip_only": "🔒 VIP only",
        "admin_only": "⛔ Admin only",
        "welcome": "Welcome {name}! 👋\n\nWelcome to **Ryma Crypto Bot** for smart technical analysis.\n\n📌 **How to use:**\nJust send any coin symbol (e.g., BTC or ETH) and I will instantly analyze it for you, providing:\n- Entry and exit points.\n- 4 smart targets.\n- Proper Stop Loss.\n- Chart patterns.\n\n📊 Use the buttons below for quick access to the Risk Calculator, Portfolio, and Charts.",
        "risk_btn": "🧮 Risk Calculator",
        "port_btn": "📊 Portfolio",
        "chart_btn": "📈 TradingView Chart",
        "pat_btn": "🕯️ Patterns",
        "news_btn": "📰 News",
        "refs_btn": "🌐 Exchanges",
        "vip_btn": "💎 Subscribe VIP",
        "free_btn": "🆓 Free Channel",
        "contact_btn": "📞 Contact Us",
        "refresh_btn": "🔄 Refresh",
        "close_btn": "❌ Close",
        "calc_prompt": "🧮 **Risk Calculator ({sym})**\n\nSend your capital and risk % separated by a space.\nExample: `1000 2`",
        "port_prompt": "📊 **Add {sym} to Portfolio**\n\nHow much did you invest in USD?\nExample: `100`",
        "risk_res": "🧮 **Risk Management Result for {sym}:**\n\n💰 Capital: ${cap}\n🛑 Risk ({risk_pct}%): ${risk_amt:.2f}\n➡️ Position Size: {size:.4f}\n💵 Position Value: ${value:.2f}\n\n⚙️ **Suggested Leverage:** {lev:.1f}x\n<i>(Always use Isolated margin)</i>",
        "risk_err": "⚠️ Invalid format (e.g., 1000 2)",
        "port_added": "✅ {sym} added to your portfolio (${amount}).",
        "port_err": "⚠️ Send a valid number (e.g., 100)",
    }
}

def t(key, lang="en", **kw):
    text = TEXTS.get(lang, TEXTS["en"]).get(key, TEXTS["en"].get(key, key))
    try: return text.format(**kw)
    except Exception: return text

def is_maintenance():
    with store.lock: return bool(store.data.get("settings",{}).get("maintenance",False))
def set_maintenance(flag):
    with store.lock:
        store.data.setdefault("settings",{})["maintenance"]=bool(flag); store.save("settings")
    return bool(flag)
def is_multi_exchange():
    with store.lock: return bool(store.data.get("settings",{}).get("multi_exchange",True))
def set_multi_exchange(flag):
    with store.lock:
        store.data.setdefault("settings",{})["multi_exchange"]=bool(flag); store.save("settings")
    return bool(flag)
def touch_user(user,cmd="text"):
    uid=str(user.id)
    with store.lock:
        u=store.data["users"].get(uid) or dict(id=user.id,first_seen=now_s(),requests=0,cmds={},last_cmd=None,points=0)
        if "lang" not in u:
            u["lang"] = "ar" if (user.language_code or "").startswith("ar") else "en"
        last_seen_date=dt.datetime.fromtimestamp(u.get("last_seen",0)).date()
        current_date=dt.datetime.now().date()
        if current_date>last_seen_date: u["points"]=u.get("points",0)+POINTS_DAILY
        u.update(name=getattr(user,"first_name","") or "",username=getattr(user,"username","") or "",last_seen=now_s())
        u["requests"]=u.get("requests",0)+1; u["last_cmd"]=cmd
        u["cmds"]=u.get("cmds") or {}; u["cmds"][cmd]=u["cmds"].get(cmd,0)+1
        store.data["users"][uid]=u; store.save("users")
    return u

def vip_until(uid): return int(store.data["vip"].get(str(uid),{}).get("expires",0))
def is_vip(uid): return vip_until(uid)>now_s()

def user_status(uid,rec):
    if ADMIN_ID and uid==ADMIN_ID: return "admin",0
    if is_vip(uid): return "vip",0
    actual_days=(now_s()-int(rec.get("first_seen",now_s())))//DAY+1
    if actual_days > VIP_FORCE_DAY:
        grace_until = rec.get("grace_until", 0)
        if grace_until == 0:
            with store.lock:
                rec["grace_until"] = now_s() + (3 * DAY)
                store.save("users")
            return "grace", actual_days
        elif now_s() < grace_until:
            return "grace", actual_days
        return "blocked", actual_days
    if actual_days <= TRIAL_DAYS: return "trial", actual_days
    if actual_days <= VIP_FORCE_DAY: return "warning", actual_days
    return "blocked", actual_days

def add_vip(uid,days):
    with store.lock:
        exp=max(now_s(),vip_until(uid))+int(days)*DAY
        store.data["vip"][str(uid)]=dict(expires=exp,added=now_s(),days=int(days)); store.save("vip")
    return exp
def remove_vip(uid):
    with store.lock:
        ok=store.data["vip"].pop(str(uid),None) is not None; store.save("vip")
    return ok
def time_ago(ts):
    if not ts: return "—"
    d=now_s()-int(ts)
    if d<60: return "الآن"
    if d<3600: return f"{d//60} د"
    if d<86400: return f"{d//3600} س"
    if d<604800: return f"{d//86400} يوم"
    return f"{d//604800} أسبوع"

def check_points_reward(uid):
    with store.lock:
        u=store.data["users"].get(str(uid))
        if not u: return (0,None)
        pts=u.get("points",0)
        if pts>=VIP_THRESHOLD:
            u["points"]=pts-VIP_THRESHOLD; store.save("users")
            add_vip(uid,VIP_REWARD_DAYS); return (u["points"],VIP_REWARD_DAYS)
    return (pts,None)

def points_visual(pts,threshold=VIP_THRESHOLD):
    pct=(pts/threshold) if threshold>0 else 0
    if pct>=1.0: bar,status="🟢🟢🟢🟢🟢🟢🟢🟢🟢🟢","🎉 مكتمل!"
    elif pct>=0.9: bar,status="🟢🟢🟢🟢🟢🟢🟢🟢🟢⚪","🔥 قريب جداً"
    elif pct>=0.7: bar,status="🟢🟢🟢🟢🟢🟢🟢⚪⚪⚪","💪 ممتاز"
    elif pct>=0.5: bar,status="🟡🟡🟡🟡🟡⚪⚪⚪⚪⚪","⭐ في منتصف الطريق"
    elif pct>=0.3: bar,status="🟠🟠🟠⚪⚪⚪⚪⚪⚪⚪","🌱 استمر"
    else: bar,status="🔴🔴⚪⚪⚪⚪⚪⚪⚪⚪","🚀 ابدأ الجمع"
    return f"{bar}\n<b>{pts}/{threshold}</b> — {status}"

async def send_points_flash(msg_obj,pts,uid,bot_username=None):
    base="🎯 نقاطك: {c} <b>{p}/{t}</b>"
    try:
        sent=await msg_obj.reply_text(base.format(c="🔴",p=pts,t=VIP_THRESHOLD),
                                       parse_mode=ParseMode.HTML,link_preview_options=NO_PREVIEW)
        for c in ["🟡","🔴"]:
            await asyncio.sleep(0.5)
            try: await sent.edit_text(base.format(c=c,p=pts,t=VIP_THRESHOLD),parse_mode=ParseMode.HTML)
            except Exception: break
        await asyncio.sleep(0.5)
        ref_link=f"https://t.me/{bot_username}?start=ref_{uid}" if bot_username else "—"
        final=(f"🎯 نقاطك: <b>{pts}/{VIP_THRESHOLD}</b>\n{points_visual(pts)}\n\n"
               f"📢 <b>نشر رابط القناة أو البوت = {POINTS_PROMO} نقاط</b>\n"
               f"👥 <b>دعوة مشترك جديد = {POINTS_REFERRAL} نقطة</b>\n\n"
               f"🔗 <b>رابط البوت (إحالتك):</b>\n<code>{ref_link}</code>\n\n"
               f"📢 <b>قناة التوصيات:</b>\n<code>{CHANNEL_LINK}</code>\n\n"
               f"🎁 عند الوصول لـ {VIP_THRESHOLD} = <b>VIP {VIP_REWARD_DAYS} يوم مجاناً</b>")
        try: await sent.edit_text(final,parse_mode=ParseMode.HTML,link_preview_options=NO_PREVIEW)
        except Exception as _ex: log.debug('ignored: %s', _ex)
    except Exception as e: log.warning(f"send_points_flash: {e}")
_BINANCE_OFF_UNTIL=[0.0]
def _binance_skip():
    return time.time()<_BINANCE_OFF_UNTIL[0]
def _binance_trip(code):
    if code in (403,451):
        _BINANCE_OFF_UNTIL[0]=time.time()+1800
        log.warning("Binance geo-blocked (HTTP %s): skipping Binance for 30 min",code)

def binance_futures_klines(sym,tf,bars=500):
    interval=BINANCE_INTERVAL_MAP.get(tf)
    if not interval or _binance_skip(): return None
    try:
        r=requests.get(f"{BINANCE_FAPI_BASE}/fapi/v1/klines",
                       params={"symbol":f"{sym}USDT","interval":interval,"limit":min(bars,1500)},timeout=10)
        _binance_trip(r.status_code)
        if r.status_code==200:
            data=r.json()
            if isinstance(data,list) and data:
                return [[int(k[0]),float(k[1]),float(k[2]),float(k[3]),float(k[4]),float(k[5])] for k in data]
    except Exception as _ex: log.debug('ignored: %s', _ex)
    return None

def binance_futures_ticker(sym):
    try:
        r=requests.get(f"{BINANCE_FAPI_BASE}/fapi/v1/ticker/24hr",params={"symbol":f"{sym}USDT"},timeout=10)
        if r.status_code==200:
            d=r.json()
            return {"last":float(d.get("lastPrice",0)),"percentage":float(d.get("priceChangePercent",0)),
                    "quoteVolume":float(d.get("quoteVolume",0)),"high":float(d.get("highPrice",0)),
                    "low":float(d.get("lowPrice",0))}
    except Exception as _ex: log.debug('ignored: %s', _ex)
    return None

_ALL_FUT_CACHE=[0.0,[]]
def all_futures_ticker_rows():
    """Merged USDT-linear Futures 24h tickers from Binance AND every fallback venue.
    One row per base coin (highest quote volume wins). Binance is blocked from Railway (HTTP 451), so every
    universe, scan, mover, volume and spot list must use this instead of Binance alone. Cached 120s."""
    if time.time()-_ALL_FUT_CACHE[0]<120 and _ALL_FUT_CACHE[1]: return _ALL_FUT_CACHE[1]
    merged={}
    def put(row,src):
        try:
            base=str(row["symbol"]).upper()
            vol=float(row.get("volume") or 0); price=float(row.get("price") or 0)
            if price<=0 or vol<=0 or base in STABLES or base in EXCLUDE_TICKERS: return
            cur=merged.get(base)
            if cur is None or vol>cur["volume"]:
                merged[base]=dict(symbol=base,change=float(row.get("change") or 0),price=price,volume=vol,src=src)
        except Exception: pass
    for x in (binance_futures_all_tickers() or []): put(x,"binance_fut")
    for _label,exchange_id,options in _V10_FUTURE_EXCHANGES:
        try:
            for x in _linear_futures_ticker_rows(exchange_id,options): put(x,exchange_id)
        except Exception as ex: log.debug("all_futures_ticker_rows %s: %s",exchange_id,ex)
    rows=list(merged.values())
    if rows: _ALL_FUT_CACHE[0],_ALL_FUT_CACHE[1]=time.time(),rows
    return rows

def binance_futures_all_tickers():
    if _binance_skip(): return None
    try:
        r=requests.get(f"{BINANCE_FAPI_BASE}/fapi/v1/ticker/24hr",timeout=15)
        _binance_trip(r.status_code)
        if r.status_code!=200: return None
        data=r.json()
        if not isinstance(data,list): return None
        rows=[]
        for t in data:
            try:
                sym_full=t.get("symbol","")
                if not sym_full.endswith("USDT"): continue
                base_sym=sym_full[:-4]
                if base_sym in STABLES or base_sym in EXCLUDE_TICKERS: continue
                if re.search(r"(UP|DOWN|BULL|BEAR|3L|3S|USDC)$",base_sym): continue
                ch=float(t.get("priceChangePercent",0)); price=float(t.get("lastPrice",0))
                qv=float(t.get("quoteVolume",0))
                if price<=0: continue
                rows.append({"symbol":base_sym,"change":ch,"price":price,"volume":qv})
            except Exception: continue
        return rows
    except Exception: return None

def _binance_mirror_request(path,params):
    for base in BINANCE_SPOT_MIRRORS:
        try:
            r=requests.get(f"{base}{path}",params=params,timeout=10)
            if r.status_code==200: return r.json(),base
        except Exception: continue
    return None,None

def binance_mirror_klines(sym,tf,bars=500):
    interval=BINANCE_INTERVAL_MAP.get(tf)
    if not interval: return None
    data,base=_binance_mirror_request("/api/v3/klines",{"symbol":f"{sym}USDT","interval":interval,"limit":min(bars,1000)})
    if not data or not isinstance(data,list): return None
    rows=[]
    for k in data:
        try: rows.append([int(k[0]),float(k[1]),float(k[2]),float(k[3]),float(k[4]),float(k[5])])
        except Exception: continue
    return rows

class PairNotFound(Exception): pass
class NoData(Exception): pass
_exch,_ex_lock,_down={},{},{}
_ex_init=threading.Lock()

_CCXT_ID={"gateio":"gate"}
def _ccxt_cls(name):
    return getattr(ccxt,_CCXT_ID.get(name,name))

def get_ex(name):
    with _ex_init:
        if name not in _exch:
            _exch[name]=_ccxt_cls(name)({"enableRateLimit":True,"timeout":12000})
            _ex_lock[name]=threading.Lock()
    return _exch[name]

# Major, high-liquidity markets receive a 1D/2H/1H context; other markets
# use 2H/1H/15M. Primary signal frame is 2H.
RYMA_MAJOR_SYMBOLS = {"BTC", "ETH", "BNB", "SOL", "XRP", "ADA", "DOGE", "TRX", "LINK", "AVAX", "LTC", "BCH", "DOT", "TON", "SUI"}
def default_tf(sym): return "2h"
def ryma_timeframes(sym):
    return ("2h", "1h", "15m")   # the engine always uses this stack, for every coin

def _rows_to_df(rows,tf,bars):
    cols=["t","open","high","low","close","volume"]
    if not rows: return pd.DataFrame(columns=cols)
    df=pd.DataFrame(rows,columns=cols).dropna()
    df=df.drop_duplicates("t").sort_values("t").reset_index(drop=True)
    df["t"]=df["t"].astype("int64")
    df=df[df["t"]+TF_MS[tf]<=int(time.time()*1000)]
    return df.tail(bars).reset_index(drop=True)

def _fetch_exchange(name,sym,tf,bars):
    ex=get_ex(name); tfms=TF_MS[tf]
    now=int(time.time()*1000); since=now-bars*tfms
    rows,last_ts=[],None
    with _ex_lock[name]:
        for _ in range(80):
            chunk=ex.fetch_ohlcv(f"{sym}/USDT",tf,since=since,limit=1000)
            if not chunk: break
            rows+=chunk
            if last_ts is not None and chunk[-1][0]<=last_ts: break
            last_ts=chunk[-1][0]
            if last_ts+tfms>=now: break
            since=last_ts+tfms
    return rows

_fut_syms={"t":0.0,"s":set()}
def _fut_symbol_known(sym):
    """هل الرمز موجود في عقود Binance Futures؟ (لرسالة 'لم يتم العثور' الصحيحة)"""
    if time.time()-_fut_syms["t"]>3600 or not _fut_syms["s"]:
        try:
            r=requests.get(f"{BINANCE_FAPI_BASE}/fapi/v1/exchangeInfo",timeout=15)
            if r.status_code==200:
                _fut_syms["s"]={x["symbol"] for x in r.json().get("symbols",[])}; _fut_syms["t"]=time.time()
        except Exception as _ex: log.debug('ignored: %s', _ex)
    if not _fut_syms["s"]: return True
    return f"{sym}USDT" in _fut_syms["s"]

_candle_cache={}

def normalize_futures_source(source):
    s=str(source or "binance_fut").lower()
    if s in ("binance_fut","binance_usdm"): return s
    if s=="binance_spot_mirror": return "binance_fut"
    if s.endswith("_spot_ccxt"): return s.split("_",1)[0]+"_linear_swap"
    if s.endswith("_linear_swap"): return s
    return "binance_fut"

def get_candles(sym,tf,bars=450,ttl=CANDLE_TTL,min_bars=MIN_BARS,binance_only=False,preferred_source=None):
    preferred_source=normalize_futures_source(preferred_source) if preferred_source else None
    key=(sym,tf,bars,min_bars,binance_only,preferred_source)
    if len(_candle_cache)>400: _candle_cache.clear()
    hit=_candle_cache.get(key)
    if hit and time.time()-hit[0]<ttl: return hit[1]
    # Binance data is tried first for fresh analyses and for signals originally sourced there.
    if preferred_source is None or preferred_source in ("binance_fut","binance_usdm"):
        try:
            rows=binance_futures_klines(sym,tf,bars)
            if rows and len(rows)>=min_bars:
                df=_rows_to_df(rows,tf,bars)
                if len(df)>=min_bars and df["close"].min()>0 and df["high"].max()>0:
                    df.attrs.update(source="binance_fut",degraded=False,market_type="future")
                    _candle_cache[key]=(time.time(),df); return df
        except Exception as _ex: log.debug('ignored: %s', _ex)
    # For a tracked trade, pin every candle request to the same Futures venue used for its entry.
    if not binance_only:
        try:
            rows, futures_source = v10_futures_history(sym,tf,bars,preferred_source=preferred_source,minimum_override=min_bars)
            if rows and len(rows)>=min_bars:
                df=_rows_to_df(rows,tf,bars)
                if len(df)>=min_bars and df["close"].min()>0 and df["high"].max()>0:
                    df.attrs.update(source=futures_source,degraded=(futures_source not in ("binance_fut","binance_usdm")),
                                    market_type="future")
                    _candle_cache[key]=(time.time(),df); return df
        except Exception as _ex:
            log.debug("live Futures fallback %s %s via %s: %s",sym,tf,preferred_source or "auto",_ex)
    # A pinned Futures source must never fall through to spot or another exchange.
    if preferred_source:
        raise NoData(f"{sym}: pinned Futures source {preferred_source} unavailable for {tf}")
    try:
        rows=binance_mirror_klines(sym,tf,bars)
        if rows and len(rows)>=min_bars:
            df=_rows_to_df(rows,tf,bars)
            if len(df)>=min_bars and df["close"].min()>0 and df["high"].max()>0:
                df.attrs.update(source="binance_spot_mirror",degraded=True,market_type="spot")
                _candle_cache[key]=(time.time(),df); return df
    except Exception as _ex: log.debug('ignored: %s', _ex)
    # Cross-exchange OHLCV fallback is deliberately marked degraded (spot candles may differ from futures).
    if not binance_only:
        for ex_name in ("okx","gateio","kucoin"):
            try:
                rows=_fetch_exchange(ex_name,sym,tf,bars)
                if not rows or len(rows)<min_bars: continue
                df=_rows_to_df(rows,tf,bars)
                if len(df)>=min_bars and df["close"].min()>0 and df["high"].max()>0:
                    df.attrs.update(source=f"{ex_name}_spot_ccxt",degraded=True,market_type="spot")
                    _candle_cache[key]=(time.time(),df); return df
            except Exception as _ex: log.debug("candle fallback %s %s: %s",ex_name,sym,_ex)
    if not _fut_symbol_known(sym): raise PairNotFound(sym)
    raise NoData(sym)

_price_cache={}
def live_price(sym,source="binance_fut"):
    """Return (price, actual Futures venue), failing over from the trade's current venue."""
    source=normalize_futures_source(source)
    if len(_price_cache)>400: _price_cache.clear()
    candidates=[source]
    if source not in ("binance_fut","binance_usdm"): candidates.append("binance_fut")
    candidates += [f"{label}_linear_swap" for label,_,_ in _V10_FUTURE_EXCHANGES if f"{label}_linear_swap" not in candidates]
    for venue_source in candidates:
        cache_key=(sym,venue_source)
        hit=_price_cache.get(cache_key)
        if hit and time.time()-hit[0]<PRICE_TTL: return hit[1],hit[2]
        try:
            if venue_source in ("binance_fut","binance_usdm"):
                t=binance_futures_ticker(sym)
                price=float(t["last"]) if t else 0.0
            else:
                venue=venue_source[:-len("_linear_swap")]
                match=next(((eid,opts) for label,eid,opts in _V10_FUTURE_EXCHANGES if label==venue),None)
                if not match: continue
                exchange_id,options=match
                ex=_v10_get_futures_exchange(exchange_id,options)
                market_symbol=_v10_linear_swap_symbol(ex,sym)
                with _v10_futures_locks[exchange_id]: ticker=ex.fetch_ticker(market_symbol)
                price=float(ticker.get("last") or ticker.get("close") or 0.0)
            if price>0:
                _price_cache[cache_key]=(time.time(),price,venue_source)
                if venue_source != source: log.warning("Futures price failover %s: %s -> %s",sym,source,venue_source)
                return price,venue_source
        except Exception as _ex:
            log.debug("Futures live price %s via %s: %s",sym,venue_source,_ex)
    return None,None

def all_prices(sym):
    def one(name):
        try:
            ex=get_ex(name)
            with _ex_lock[name]: t=ex.fetch_ticker(f"{sym}/USDT")
            p=float(t.get("last") or 0)
            return name,p if p>0 else None
        except Exception: return name,None
    with ThreadPoolExecutor(len(EXCHANGES)) as pool:
        return {n:p for n,p in pool.map(one,EXCHANGES) if p}

def ticker_change(sym):
    price,change_24h=0.0,0.0
    try:
        t=binance_futures_ticker(sym)
        if t and t["last"]>0: price=t["last"]; change_24h=t["percentage"]
    except Exception as _ex: log.debug('ignored: %s', _ex)
    change_7d=0.0
    try:
        df=get_candles(sym,"1d",10,ttl=600,min_bars=8)
        if len(df)>=8 and float(df["close"].iloc[-8])>0:
            change_7d=(float(df["close"].iloc[-1])/float(df["close"].iloc[-8])-1)*100
    except Exception as _ex: log.debug('ignored: %s', _ex)
    return price,change_24h,change_7d

_top_movers_cache=[0,[],[]]
_FUTURES_TICKER_CACHE={}
def _linear_futures_ticker_rows(exchange_id,options):
    """Cached 24h tickers from USDT-settled linear perpetuals only (never spot)."""
    cached=_FUTURES_TICKER_CACHE.get(exchange_id)
    if cached and time.time()-cached[0]<180: return cached[1]
    try:
        ex=_v10_get_futures_exchange(exchange_id,options)
        lock=_v10_futures_locks[exchange_id]
        with lock:
            markets=ex.load_markets()
            tickers=ex.fetch_tickers()
        rows=[]
        for symbol,t in (tickers or {}).items():
            m=markets.get(symbol) or {}
            if not m.get("swap") or not m.get("linear") or str(m.get("quote","")).upper()!="USDT" or str(m.get("settle","")).upper()!="USDT": continue
            if m.get("active") is False: continue
            base=str(m.get("base") or "").upper()
            if not base or base in STABLES or base in EXCLUDE_TICKERS or re.search(r"(UP|DOWN|BULL|BEAR|3L|3S)$",base): continue
            info=t.get("info") or {}
            try:
                price=float(t.get("last") or t.get("close") or info.get("lastPrice") or info.get("last") or 0)
                change=t.get("percentage")
                if change is None:
                    raw=info.get("priceChangePercent") or info.get("changePercentage") or info.get("change24h")
                    change=float(raw) if raw not in (None,"") else None
                if change is None and price>0 and float(t.get("open") or 0)>0:
                    change=(price/float(t["open"])-1.0)*100.0
                change=float(change or 0.0)
                qv=t.get("quoteVolume")
                if qv in (None,""):
                    for key in ("turnover24h","turnoverOf24h","quoteVolume","usdtVolume","quote_volume","volume_24h_quote","volume24hQuote","volValue","volCcy24h"):
                        raw=info.get(key)
                        if raw not in (None,""):
                            qv=float(raw)*(price if key=="volCcy24h" else 1.0)
                            break
                if qv in (None,"") and t.get("baseVolume") not in (None,"") and price>0:
                    qv=float(t.get("baseVolume"))*price
                qv=float(qv or 0.0)
            except Exception:
                continue
            if price>0 and qv>0:
                rows.append(dict(symbol=base,change=change,price=price,volume=qv,src=exchange_id))
        _FUTURES_TICKER_CACHE[exchange_id]=(time.time(),rows)
        return rows
    except Exception as ex:
        log.debug("linear futures tickers %s: %s",exchange_id,ex)
        return cached[1] if cached else []

def _movers_from_ccxt(ex_name,min_change=DAILY_MIN_CHANGE,min_vol=DAILY_MIN_VOLUME):
    """Compatibility wrapper; mover inputs now come from linear Futures swaps, not spot tickers."""
    aliases={"kucoin":"kucoinfutures"}
    exchange_id=aliases.get(ex_name,ex_name)
    try:
        spec=next((x for x in _V10_FUTURE_EXCHANGES if x[1]==exchange_id),None)
        if not spec: return []
        rows=_linear_futures_ticker_rows(spec[1],spec[2])
        return [dict(x) for x in rows if abs(float(x.get("change",0)))>=min_change and float(x.get("volume",0))>=min_vol
                and x["symbol"] not in DAILY_EXCLUDE]
    except Exception: return []

def _movers_from_binance_mirror(min_change=DAILY_MIN_CHANGE,min_vol=DAILY_MIN_VOLUME):
    try:
        rows=all_futures_ticker_rows()
        if not rows: return []
        return [dict(symbol=x["symbol"],change=x["change"],price=x["price"],volume=x["volume"],src="binance_fut")
                for x in rows if abs(x["change"])>=min_change and x["volume"]>=min_vol
                and x["symbol"] not in DAILY_EXCLUDE]
    except Exception: return []

def get_top_movers(force=False):
    if not force and time.time()-_top_movers_cache[0]<180:
        return _top_movers_cache[1],_top_movers_cache[2]
    all_rows=_movers_from_binance_mirror()
    # Fallback linear-Futures venues stay active even when spot multi-exchange tools are disabled.
    for ex_name in ["okx","kucoin","bitget","gateio","mexc","htx"]:
        all_rows+=_movers_from_ccxt(ex_name)
    best_by_sym={}
    for x in all_rows:
        sym=x["symbol"]
        if sym not in best_by_sym: best_by_sym[sym]=x
        else:
            if best_by_sym[sym].get("src","").startswith("binance"): continue
            if x.get("src","").startswith("binance"): best_by_sym[sym]=x
            elif abs(x["change"])>abs(best_by_sym[sym]["change"]): best_by_sym[sym]=x
    rows=list(best_by_sym.values())
    gainers=sorted([x for x in rows if x["change"]>0],key=lambda x:-x["change"])[:DAILY_TOP_N]
    losers=sorted([x for x in rows if x["change"]<0],key=lambda x:x["change"])[:DAILY_TOP_N]
    _top_movers_cache[0]=time.time(); _top_movers_cache[1]=gainers; _top_movers_cache[2]=losers
    return gainers,losers

def _bybit_get(path,params):
    try:
        r=requests.get(f"https://api.bybit.com{path}",params=params,timeout=8)
        if r.status_code==200: return r.json()
    except Exception as _ex: log.debug('ignored: %s', _ex)
    return None

def futures_oi_history(sym,period="4h",limit=20):
    try:
        bp={"15m":"15min","1h":"1h","4h":"4h","1d":"1d"}.get(period,"4h")
        d=_bybit_get("/v5/market/open-interest",{"category":"linear","symbol":f"{sym}USDT","intervalTime":bp,"limit":limit})
        if d and d.get("retCode")==0:
            lst=d.get("result",{}).get("list",[])
            if lst and len(lst)>=3:
                curr=float(lst[0].get("openInterest",0)); old=float(lst[-1].get("openInterest",0))
                if old>0 and curr>0:
                    return dict(current=curr,change_pct=round((curr/old-1)*100,2),src="bybit")
    except Exception as _ex: log.debug('ignored: %s', _ex)
    return None

def futures_funding_rate(sym):
    try:
        d=_bybit_get("/v5/market/tickers",{"category":"linear","symbol":f"{sym}USDT"})
        if d and d.get("retCode")==0:
            lst=d.get("result",{}).get("list",[])
            if lst: return float(lst[0].get("fundingRate",0))*100
    except Exception as _ex: log.debug('ignored: %s', _ex)
    return None

def futures_long_short_ratio(sym,period="4h",limit=10):
    try:
        bp={"15m":"15min","1h":"1h","4h":"4h","1d":"1d"}.get(period,"4h")
        d=_bybit_get("/v5/market/account-ratio",{"category":"linear","symbol":f"{sym}USDT","period":bp,"limit":1})
        if d and d.get("retCode")==0:
            lst=d.get("result",{}).get("list",[])
            if lst:
                buy=float(lst[0].get("buyRatio",0)); sell=float(lst[0].get("sellRatio",0))
                if sell>0: return round(buy/sell,3)
    except Exception as _ex: log.debug('ignored: %s', _ex)
    return None

def futures_taker_flow(sym,limit=500):
    try:
        r=requests.get(f"{BINANCE_FAPI_BASE}/fapi/v1/aggTrades",params={"symbol":f"{sym}USDT","limit":limit},timeout=8)
        if r.status_code!=200: return None
        buy=sell=0.0
        for t in r.json():
            q=float(t.get("q",0))
            if t.get("m"): sell+=q
            else: buy+=q
        total=buy+sell
        if total<=0: return None
        return round(buy/total,3)
    except Exception: return None

def futures_liquidations(sym,limit=100):
    try:
        r=requests.get(f"{BINANCE_FAPI_BASE}/fapi/v1/allForceOrders",params={"symbol":f"{sym}USDT","limit":limit},timeout=8)
        if r.status_code!=200: return None
        longs=shorts=0.0
        for o in r.json():
            notional=float(o.get("price",0))*float(o.get("origQty",0))
            if o.get("side")=="SELL": longs+=notional
            else: shorts+=notional
        return dict(long_liq=longs,short_liq=shorts)
    except Exception: return None

_derivatives_snapshot_cache={}
_derivatives_snapshot_lock=threading.RLock()
def derivatives_snapshot(sym, ttl=90):
    """Fetch OI/funding/ratio/liquidation/taker once per symbol and reuse briefly."""
    now=time.time()
    with _derivatives_snapshot_lock:
        hit=_derivatives_snapshot_cache.get(sym)
        if hit and now-hit[0]<ttl: return dict(hit[1])
    data={"oi":None,"funding":None,"ls_ratio":None,"liquidations":None,"taker":None,"source_status":{}}
    calls={
        "oi":lambda:futures_oi_history(sym,"4h",20),
        "funding":lambda:futures_funding_rate(sym),
        "ls_ratio":lambda:futures_long_short_ratio(sym),
        "liquidations":lambda:futures_liquidations(sym),
        "taker":lambda:futures_taker_flow(sym),
    }
    def run(item):
        key,fn=item
        try: return key,fn(),None
        except Exception as ex: return key,None,f"{type(ex).__name__}: {ex}"
    with ThreadPoolExecutor(max_workers=5) as pool:
        for key,value,error in pool.map(run,calls.items()):
            data[key]=value; data["source_status"][key]="ok" if value is not None else (error or "unavailable")
    with _derivatives_snapshot_lock:
        if len(_derivatives_snapshot_cache)>500: _derivatives_snapshot_cache.clear()
        _derivatives_snapshot_cache[sym]=(now,dict(data))
    return data

# ===================== Adaptive AI / Order Flow context =====================
_ai_context_cache = {}
_ai_context_lock = threading.RLock()
_ai_model_cache = {"path": None, "mtime": None, "model": None, "error": None}
_AI_FEATURES = ["ret_1", "ret_4", "atr_pct", "rv_ratio", "ema_spread", "rsi", "cvd_imbalance", "oi_change_pct", "funding_pct", "book_imbalance"]

def _ai_orderflow_snapshot(sym):
    """Public futures tape + order-book snapshot. No trading endpoints are called."""
    out = {"cvd_base": None, "taker_buy_base": None, "taker_sell_base": None,
           "cvd_imbalance": None, "book_imbalance": None, "source": "binance_usdm"}
    symbol = f"{clean_symbol(sym)}USDT"
    try:
        r = requests.get(f"{BINANCE_FAPI_BASE}/fapi/v1/aggTrades",
                         params={"symbol": symbol, "limit": RYMA_CVD_TRADES}, timeout=8)
        r.raise_for_status()
        trades = r.json()
        buy = sell = 0.0
        for tr in trades:
            q = float(tr.get("q", 0) or 0)
            if tr.get("m"):
                sell += q
            else:
                buy += q
        total = buy + sell
        if total > 0:
            out.update(taker_buy_base=buy, taker_sell_base=sell,
                       cvd_base=buy-sell, cvd_imbalance=(buy-sell)/total)
    except Exception as ex:
        out["tape_error"] = type(ex).__name__
    try:
        r = requests.get(f"{BINANCE_FAPI_BASE}/fapi/v1/depth",
                         params={"symbol": symbol, "limit": 20}, timeout=8)
        r.raise_for_status()
        book = r.json()
        bids = sum(float(x[1]) for x in book.get("bids", [])[:20])
        asks = sum(float(x[1]) for x in book.get("asks", [])[:20])
        if bids + asks > 0:
            out["book_imbalance"] = (bids-asks)/(bids+asks)
    except Exception as ex:
        out["book_error"] = type(ex).__name__
    return out


def _ai_regime_from_df(df, timeframe):
    """Rolling unsupervised KMeans regime; cluster labels mapped by volatility/trend.
    Uses only completed candles supplied by get_candles()."""
    result = {"name": "غير حاسم", "code": "unknown", "timeframe": timeframe,
              "method": "statistical_fallback", "trend_strength": None, "volatility_ratio": None}
    if df is None or len(df) < 80:
        return result
    try:
        x = df.copy().tail(180).reset_index(drop=True)
        close = pd.to_numeric(x["close"], errors="coerce")
        high = pd.to_numeric(x["high"], errors="coerce")
        low = pd.to_numeric(x["low"], errors="coerce")
        ret = close.pct_change()
        atr = (high-low).rolling(14, min_periods=10).mean()/close.replace(0, np.nan)
        ema20 = close.ewm(span=20, adjust=False).mean()
        ema50 = close.ewm(span=50, adjust=False).mean()
        trend = (ema20-ema50)/close.replace(0, np.nan)
        vol = ret.rolling(20, min_periods=10).std()
        feat = pd.DataFrame({"trend":trend, "vol":vol, "atr":atr}).replace([np.inf,-np.inf],np.nan).dropna()
        if len(feat) < 50:
            return result
        cur=feat.iloc[-1]
        vol_base=float(feat["vol"].rolling(80,min_periods=30).median().iloc[-1])
        vr=float(cur["vol"]/vol_base) if vol_base and np.isfinite(vol_base) else 1.0
        tr=float(cur["trend"])
        result.update(trend_strength=round(tr*100,3),volatility_ratio=round(vr,2))
        # KMeans is used when sklearn exists; use the current cluster's centroid
        # plus explicit volatility mapping, not arbitrary numeric cluster IDs.
        if _KMeans is not None and _StandardScaler is not None:
            mat=feat.to_numpy(dtype=float)
            scaler=_StandardScaler()
            z=scaler.fit_transform(mat)
            km=_KMeans(n_clusters=3, random_state=17, n_init=10, max_iter=150)
            labels=km.fit_predict(z)
            label=int(labels[-1]); members=feat.iloc[np.where(labels==label)[0]]
            centroid=members.mean()
            cvol=float(centroid["vol"])
            ctrend=float(centroid["trend"])
            # Identify high-vol cluster by volatility rank; trend/range by centroid slope.
            cluster_vols=[float(feat.iloc[np.where(labels==j)[0]]["vol"].mean()) for j in range(3)]
            if cvol >= sorted(cluster_vols)[-1] * 0.92 and vr >= 1.35:
                code,name="high_vol","تقلبات مرتفعة"
            elif abs(ctrend) >= max(float(feat["trend"].abs().quantile(.65)),0.0015):
                code,name=("trend_up","اتجاه قوي صاعد") if ctrend>0 else ("trend_down","اتجاه قوي هابط")
            else:
                code,name="range","عرضي"
            result["method"]="kmeans_rolling"
        else:
            if vr>=1.8: code,name="high_vol","تقلبات مرتفعة"
            elif abs(tr)>=0.002: code,name=("trend_up","اتجاه قوي صاعد") if tr>0 else ("trend_down","اتجاه قوي هابط")
            else: code,name="range","عرضي"
        result.update(code=code,name=name)
    except Exception as ex:
        result["error"]=type(ex).__name__
    return result


def _ai_load_local_model():
    """Load the versioned local model artifact; artifact contains estimator + feature schema."""
    if not RYMA_ML_ENABLED or _joblib is None or not os.path.isfile(RYMA_ML_MODEL_PATH):
        return None, "model_not_configured"
    try:
        mtime=os.path.getmtime(RYMA_ML_MODEL_PATH)
        if (_ai_model_cache["model"] is None or _ai_model_cache["path"]!=RYMA_ML_MODEL_PATH
                or _ai_model_cache["mtime"]!=mtime):
            artifact=_joblib.load(RYMA_ML_MODEL_PATH)
            if isinstance(artifact,dict) and "model" in artifact:
                model=artifact["model"]
                features=list(artifact.get("features") or getattr(model,"feature_names_in_",_AI_FEATURES))
                metrics=artifact.get("metrics",{})
            else:
                model=artifact
                features=list(getattr(model,"feature_names_in_",_AI_FEATURES))
                metrics={}
            _ai_model_cache.update(path=RYMA_ML_MODEL_PATH,mtime=mtime,model={"estimator":model,"features":features,"metrics":metrics},error=None)
        return _ai_model_cache["model"], "local_model_ready"
    except Exception as ex:
        _ai_model_cache["error"]=f"{type(ex).__name__}: {str(ex)[:120]}"
        return None, "model_error"


def _ai_predict_distribution(features):
    """Return calibrated class probabilities only when a trained local artifact exists."""
    loaded,status=_ai_load_local_model()
    if not loaded: return None,status
    try:
        model=loaded["estimator"]; names=loaded["features"]
        row=pd.DataFrame([[float(features.get(k,0.0) or 0.0) for k in names]],columns=names)
        probs=model.predict_proba(row)[0]
        classes=list(getattr(model,"classes_",[-1,1]))
        return {int(c):float(v) for c,v in zip(classes,probs)},status
    except Exception as ex:
        _ai_model_cache["error"]=f"{type(ex).__name__}: {str(ex)[:120]}"
        return None,"model_error"


def _ai_predict_probability(features):
    """Compatibility field: probability of upward direction from the local classifier."""
    distribution,status=_ai_predict_distribution(features)
    if not distribution: return None,status
    return float(distribution.get(1,0.0)),status


def adaptive_ai_context(sym, df_1h=None, df_15m=None, deriv=None, primary_df=None):
    """Market regime + derivatives/tape features; never fabricates ML confidence."""
    now=time.time(); key=clean_symbol(sym)
    with _ai_context_lock:
        hit=_ai_context_cache.get(key)
        if hit and now-hit[0] < RYMA_AI_CACHE_TTL:
            return dict(hit[1])
    if deriv is None: deriv=derivatives_snapshot(sym)
    oi=deriv.get("oi") if isinstance(deriv,dict) else None
    oi_pct=oi.get("change_pct") if isinstance(oi,dict) else None
    funding=deriv.get("funding") if isinstance(deriv,dict) else None
    flow=_ai_orderflow_snapshot(sym) if RYMA_AI_ENABLED else {}
    r1=_ai_regime_from_df(df_1h,"1h")
    r15=_ai_regime_from_df(df_15m,"15m")
    df=primary_df if primary_df is not None and len(primary_df)>55 else (df_1h if df_1h is not None and len(df_1h)>55 else df_15m)
    feat={k:0.0 for k in _AI_FEATURES}
    try:
        if df is not None and len(df)>=55:
            c=pd.to_numeric(df["close"],errors="coerce")
            h=pd.to_numeric(df["high"],errors="coerce"); l=pd.to_numeric(df["low"],errors="coerce")
            ret1=float(c.pct_change().iloc[-1]*100); ret4=float(c.pct_change(4).iloc[-1]*100)
            atrp=float((h-l).rolling(14).mean().iloc[-1]/c.iloc[-1]*100)
            rv=float(c.pct_change().rolling(20).std().iloc[-1])
            e20=float(c.ewm(span=20,adjust=False).mean().iloc[-1]); e50=float(c.ewm(span=50,adjust=False).mean().iloc[-1])
            rsi=float(add_indicators(df.copy(),50)["rsi"].iloc[-1])
            vol=pd.to_numeric(df["volume"],errors="coerce")
            rv_ratio=float(vol.iloc[-1]/vol.rolling(20,min_periods=10).mean().iloc[-1])
            feat.update(ret_1=ret1,ret_4=ret4,atr_pct=atrp,rv_ratio=rv_ratio,
                        ema_spread=(e20-e50)/c.iloc[-1]*100,rsi=rsi)
    except Exception: pass
    feat.update(cvd_imbalance=float(flow.get("cvd_imbalance") or 0),
                oi_change_pct=float(oi_pct or 0),funding_pct=float(funding or 0),
                book_imbalance=float(flow.get("book_imbalance") or 0))
    prob,model_status=_ai_predict_probability(feat)
    out={"enabled":RYMA_AI_ENABLED,"regime_1h":r1,"regime_15m":r15,
         "flow":flow,"features":feat,"ml_probability":prob,
         "ml_probability_pct":round(prob*100,1) if prob is not None else None,
         "ml_status":model_status,"signal_threshold":RYMA_ML_MIN_PROB,
         "signal_eligible":bool(prob is not None and prob>=RYMA_ML_MIN_PROB),
         "confidence_is_calibrated":False,
         "notes":[]}
    if prob is None: out["notes"].append("لا يوجد نموذج احتمالي معاير منشور؛ لا تُعرض نسبة ثقة AI")
    if flow.get("cvd_imbalance") is None: out["notes"].append("بيانات CVD غير متاحة حالياً")
    if flow.get("book_imbalance") is None: out["notes"].append("بيانات دفتر الأوامر غير متاحة حالياً")
    with _ai_context_lock:
        if len(_ai_context_cache)>500: _ai_context_cache.clear()
        _ai_context_cache[key]=(now,out)
    return out


def market_regime_snapshot():
    """BTC market regime comes from the same AI decision engine as coin signals."""
    try:
        r=get_analysis("BTC",force=True)
        side=int(r.get("side",0)); grade=r.get("grade","C")
        regime=("ميل صاعد وفق AI" if side==1 else "ميل هابط وفق AI")
        if grade=="C": regime+=" · إشارة ضعيفة/متعارضة"
        return dict(regime=regime,bias=side,grade=grade,details=list(r.get("reasons",[]))+list(r.get("warnings",[])),
                    source=r.get("source"),price=r.get("price"))
    except Exception as ex:
        return dict(regime="غير متاح",bias=0,grade="—",details=[f"تعذر تحليل BTC عبر AI: {str(ex)[:120]}"],source=None)

def smart_money_snapshot(sym):
    """AI interpretation of flow context; raw exchange observations remain data only."""
    r=get_analysis(sym,force=True)
    side=int(r.get("side",0)); grade=r.get("grade","C")
    ctx=r.get("ai_context",{}) if isinstance(r,dict) else {}
    flow=ctx.get("flow",{}) if isinstance(ctx,dict) else {}
    notes=list(r.get("reasons",[]))+list(r.get("warnings",[]))
    if flow.get("cvd_imbalance") is not None: notes.append(f"CVD imbalance: {float(flow['cvd_imbalance']):+.3f}")
    if flow.get("book_imbalance") is not None: notes.append(f"Order book imbalance: {float(flow['book_imbalance']):+.3f}")
    rank={"A":2,"B":1,"C":0}.get(grade,0)
    return dict(symbol=sym,bias=("ميل شرائي وفق AI" if side==1 else "ميل بيعي وفق AI"),
      score=side*rank,available=sum(flow.get(k) is not None for k in ("cvd_imbalance","book_imbalance")),
      notes=notes,source_status=r.get("derivatives_status",{}),
      warning="التفسير الاتجاهي من نموذج AI؛ مؤشرات التدفق بيانات مساعدة ولا تثبت هوية المحافظ أو دخول مؤسسات.")

def futures_signal(sym):
    """Futures command consumes the canonical AI signal; no second scoring model."""
    try:
        r=get_analysis(sym,force=True)
        if not r or not r.get("lv"): return None
        return dict(direction="LONG" if r["side"]==1 else "SHORT",
          confidence=r.get("grade","C"),score=int(r.get("score",0)),
          reasons=list(r.get("reasons",[]))+list(r.get("warnings",[])),price=r.get("price"),
          ai_model=RYMA_AI_MODEL)
    except Exception as ex:
        log.warning("AI futures signal failed %s: %s",sym,ex)
        return None

_futures_score_cache={}
def check_liquidity(sym,min_usd=MIN_DAILY_VOLUME_USD):
    try:
        df=get_candles(sym,"1h",24,ttl=600,min_bars=20)
        if df.empty or len(df)<20: return False
        return float((df["volume"]*df["close"]).sum())>=min_usd
    except Exception: return False

def whale_radar(sym):
    try:
        for ex_name in ["binance","okx"]:
            try:
                ex=get_ex(ex_name)
                with _ex_lock[ex_name]: trades=ex.fetch_trades(f"{sym}/USDT",limit=200)
                if not trades: continue
                large,largest,buy_vol,sell_vol=0,0.0,0.0,0.0
                for t in trades:
                    notional=float(t.get("price",0))*float(t.get("amount",0))
                    largest=max(largest,notional)
                    if notional>=5000:
                        large+=1
                        if t.get("side")=="buy": buy_vol+=notional
                        elif t.get("side")=="sell": sell_vol+=notional
                if largest>0: return large,largest,buy_vol,sell_vol
            except Exception: continue
        return None,None,0,0
    except Exception: return None,None,0,0

def liquidity_radar(sym):
    try:
        for ex_name in ["okx","gateio","mexc","kucoin"]:
            try:
                ex=get_ex(ex_name)
                with _ex_lock[ex_name]: ob=ex.fetch_order_book(f"{sym}/USDT",limit=50)
                bids=sum(b[0]*b[1] for b in ob.get("bids",[]))
                asks=sum(a[0]*a[1] for a in ob.get("asks",[]))
                total=bids+asks
                if total>0: return dict(bids=bids,asks=asks,ratio=bids/total,source=ex_name)
            except Exception: continue
        return None
    except Exception: return None

def _ai_radar_result(sym, kind="opportunity"):
    """All directional radar classifications are sourced from the AI decision."""
    try:
        res=get_analysis(sym)
        if not res or res.get("wait") or not res.get("lv"):
            return None
        side=int(res.get("side",0))
        if side not in (-1,1): return None
        return dict(sym=sym, side=side, price=float(res["price"]), grade=res.get("grade","C"),
                    score=float(res.get("score",0) or 0), reasons=list(res.get("reasons") or []),
                    warnings=list(res.get("warnings") or []), ai_kind=kind,
                    entry=float(res["lv"]["entry"]), sl=float(res["lv"]["sl"]), df=res.get("df"), opportunity=bool(res.get("opportunity")),
                    tps=[float(x["px"]) for x in res["lv"].get("tps",[])])
    except Exception as ex:
        log.debug("AI radar failed %s/%s: %s", sym, kind, ex)
        return None


def _sys_near(res,min_met=2):
    """'Almost a signal': 4H systems -> >=2/4 conditions (loosened from 3/4 per owner request: more frequent C-grade/forming posts, always carries the explicit "not confirmed / higher risk" disclaimer); daily trend -> BTC gate open and price within 5% under the 20-day high."""
    f=res.get("factor_scores") or {}
    if f.get("trend"): return bool(f.get("setup_ok"))
    return int(f.get("conds_met",0))>=min(min_met,max(1,int(f.get("conds_total",4))-1))

def _sys_forming(res,min_met=2):
    return (not res.get("opportunity")) and _sys_near(res,min_met)

def _sys_missing(res):
    conds=(res.get("sys_conds") or {}).get(res["side"]) or []
    return [n for n,v in conds if not v]

def explosion_radar(sym):
    """Radar: 4H volume explosion (RVOL>=2) while the SYS conditions of that side are (almost) complete."""
    r=_ai_radar_result(sym,"liquidity_explosion_watch")
    if not r: return None
    try:
        res=get_analysis(sym); f=res.get("factor_scores") or {}
        rv=f.get("rvol_4h") or 0.0
        if rv<2.0 or not _sys_near(res): return None
        d=res["df"]; change=float(d["close"].iloc[-1]/d["close"].iloc[-2]-1)*100
        r.update(vol_ratio=round(float(rv),2),price_change=round(change,2),missing=_sys_missing(res))
        return r
    except Exception: return None

def pump_radar(sym):
    """Radar: LONG system side (L_vol_break) with >=3/4 conditions, RVOL>=1.5 and a rising 4H bar (>=2%)."""
    r=_ai_radar_result(sym,"momentum_opportunity")
    if not r or r["side"]!=1: return None
    try:
        res=get_analysis(sym); f=res.get("factor_scores") or {}
        if not _sys_near(res) or (f.get("rvol_4h") or 0)<1.5: return None
        d=res["df"]; c4=(float(d["close"].iloc[-1])/float(d["close"].iloc[-2])-1)*100
        c24=(float(d["close"].iloc[-1])/float(d["close"].iloc[-7])-1)*100 if len(d)>7 else 0.0
        if c4<2.0: return None
        r.update(change_1h=round(c4,2),change_4h=round(c4,2),change_24h=round(c24,2),vol_ratio=round(float(f.get("rvol_4h")),2),missing=_sys_missing(res))
        return r
    except Exception: return None

def bottom_radar(sym):
    """Radar (watch only): price is 0..8% UNDER EMA200 on 2H and rebounding — the first condition the LONG system needs.
    It is never a trade by itself: L_vol_break only fires after close>EMA200 + Donchian20 breakout + RVOL."""
    try:
        res=get_analysis(sym)
        if not res or not res.get("lv"): return None
        d=sys_add_ind(res["df"]); last=d.iloc[-1]; price=float(res["price"])
        e200=float(last["s_ema200"]); diff=(price/e200-1)*100 if e200>0 else 0.0
        low6=float(d["low"].tail(6).min()); rebound=(price/low6-1)*100 if low6>0 else 0.0
        rv=float(last["s_rvol"]) if np.isfinite(last["s_rvol"]) else 0.0
        if not (-8.0<=diff<=0.0) or rebound<BOTTOM_MIN_REBOUND or rv<BOTTOM_MIN_VOL_RATIO: return None
        lv=sys_levels(price,1,float(last["s_atr"]))
        r=dict(sym=sym,side=1,price=price,grade="C",score=float(res.get("score",0) or 0),reasons=list(res.get("reasons") or []),
               warnings=list(res.get("warnings") or []),ai_kind="potential_reversal",entry=lv["entry"],sl=lv["sl"],df=res.get("df"),
               opportunity=False,tps=[float(x["px"]) for x in lv["tps"]])
        rsi=float(res.get("rsi") or 50.0)
        r.update(diff=round(diff,1),rsi=round(rsi,1),rebound=round(rebound,2),vol_ratio=round(rv,2),
                 severity="مراقبة فقط: بانتظار إغلاق 4H فوق EMA200 + اختراق قمة 20 شمعة بحجم")
        return r
    except Exception: return None

def short_radar(sym):
    """Radar: confirmed SHORT opportunity from the S_keltner system."""
    r=_ai_radar_result(sym,"short_opportunity")
    if not r or r["side"]!=-1 or not r.get("opportunity") or not _grade_ok(r.get("grade","C")) or not _publishable(r): return None
    try:
        d=r["df"]; last=d.iloc[-1]
        r["rsi"]=round(float(last["rsi"]),1) if pd.notna(last["rsi"]) else 50.0
        return r
    except Exception: return None

def alpha_radar(sym):
    """Radar: confirmed LONG (L_vol_break) opportunity on a non-major coin that is also up over 7 days."""
    if sym in ALPHA_MAJORS_EXCLUDE: return None
    r=_ai_radar_result(sym,"alpha_opportunity")
    if not r or r["side"]!=1 or not r.get("opportunity") or not _grade_ok(r.get("grade","C")) or not _publishable(r): return None
    try:
        d=get_candles(sym,"1d",60,ttl=600,min_bars=30)
        if d is None or len(d)<30: return None
        close=d["close"]
        c7=(float(close.iloc[-1])/float(close.iloc[-7])-1)*100
        if c7<=0: return None
        r.update(change_7d=round(c7,2),change_30d=round((float(close.iloc[-1])/float(close.iloc[-30])-1)*100,2),
                 rsi=round(float(add_indicators(d,50)["rsi"].iloc[-1]),1))
        return r
    except Exception: return None

def hype_radar(limit=10):
    try:
        r = requests.get("https://api.coingecko.com/api/v3/search/trending", timeout=10)
        if r.status_code != 200: return []
        coins = r.json().get("coins", [])
        results = []
        for item in coins[:limit]:
            cd = item.get("item", {})
            sym = (cd.get("symbol", "") or "").upper()
            name = cd.get("name", "")
            rank = cd.get("market_cap_rank", "N/A")
            score = cd.get("score", 0)
            if sym in ALPHA_MAJORS_EXCLUDE or sym in STABLES: continue
            pd_ = cd.get("data", {}) or {}
            ch_raw = (pd_.get("price_change_percentage_24h") or {}).get("usd", 0)
            try: change = float(ch_raw or 0)
            except Exception: change = 0.0
            price_raw = (pd_.get("price") or 0)
            try: price = float(price_raw or 0)
            except Exception: price = 0.0
            categories = pd_.get("categories") or []
            is_web3 = any(("web3" in str(c).lower() or "defi" in str(c).lower()) for c in categories)
            results.append(dict(sym=sym, name=name, rank=rank, score=score,
                                change=change, price=price, is_web3=is_web3))
        return results
    except Exception as e:
        log.warning(f"hype_radar: {e}")
        return []

def build_hype_radar_text(results):
    if not results: return "🔥 لا توجد ترندات حالياً"
    lines = ["🔥 <b>رادار الضجة (Hype Radar)</b>","━━━━━━━━━━━━━━━━",""]
    web3_count = 0
    for r in results:
        icon = "🟢" if r["change"] > 2 else ("🔴" if r["change"] < -2 else "🟡")
        w3 = " 🌐 Web3" if r["is_web3"] else ""
        lines.append(f"{icon} <b>#{r['sym']}</b> ({r['name']}){w3}")
        lines.append(f"   📊 ترتيب: #{r['rank']} | زخم: {r['score']} | {r['change']:+.2f}%")
        if r["price"]: lines.append(f"   💵 ${r['price']:,.6f}")
        lines.append("")
        if r["is_web3"]: web3_count += 1
    lines.append(f"📈 إجمالي: {len(results)} | 🌐 Web3: {web3_count}")
    return "\n".join(lines)
_top_cache=[0,[]]
TREND_SKIP={"USDG","USD1","RLUSD","USDS","USDD","FRAX","GUSD","LUSD","SUSD","USDX","EURC","XAUT","PAXG","WBTC","WETH","STETH","WSTETH","WBETH","CBBTC","BTCB","USDT0","USDY","BUIDL","FDUSD","USDE","PYUSD","TUSD","USDC","DAI","BUSD","USDP","USDT","EUR","AEUR"}
_UNIV_CACHE=[0.0,[]]
def trend_universe(n=200):
    """USDT linear-Futures universe ranked by 24h quote volume; Binance first, then Futures fallback venues."""
    if time.time()-_UNIV_CACHE[0]<1800 and len(_UNIV_CACHE[1])>=min(n,30): return _UNIV_CACHE[1][:n]
    vol={}
    def add(base,qv):
        base=str(base).upper()
        if not re.fullmatch(r"[A-Z0-9]{2,12}",base) or base in TREND_SKIP or base in EXCLUDE_TICKERS or base in STABLES or re.search(r"(\d+[LS]|BULL|BEAR)$",base): return
        try:
            qv=float(qv or 0)
            if qv>=MIN_SIGNAL_VOL_USDT: vol[base]=max(vol.get(base,0.0),qv)
        except Exception: pass
    try:
        for x in (all_futures_ticker_rows() or []): add(x["symbol"],x["volume"])
    except Exception as _ex: log.debug("universe Binance Futures: %s",_ex)
    # The ordinary CCXT clients are spot-configured; use the dedicated linear-swap clients here.
    for _label,exchange_id,options in _V10_FUTURE_EXCHANGES:
        try:
            for x in _linear_futures_ticker_rows(exchange_id,options): add(x["symbol"],x["volume"])
        except Exception as _ex: log.debug("universe Futures %s: %s",exchange_id,_ex)
    out=[b for _,b in sorted(((v,b) for b,v in vol.items()),reverse=True)]
    # Known symbols remain scan fallbacks only; the publication gate still enforces live Futures volume >= $50k.
    if len(out)<30: out=list(dict.fromkeys(out+[c for c in COINS if c not in TREND_SKIP]))
    _UNIV_CACHE[0],_UNIV_CACHE[1]=time.time(),out
    log.info("trend_universe: %d coins (Futures volume floor $%.0f)",len(out),MIN_SIGNAL_VOL_USDT)
    return out[:n]

def top_symbols(n=60,binance_only=False):
    if not binance_only and time.time()-_top_cache[0]<1800 and _top_cache[1]: return _top_cache[1][:n]
    rows=[]
    try:
        for x in (all_futures_ticker_rows() or []):
            if float(x.get("volume",0))>=MIN_SIGNAL_VOL_USDT and x["symbol"] not in EXCLUDE_TICKERS and x["symbol"] not in TREND_SKIP and x["symbol"] not in STABLES:
                rows.append((float(x["volume"]),x["symbol"]))
    except Exception as _ex: log.debug("top_symbols Binance Futures: %s",_ex)
    if not rows and not binance_only:
        for _label,exchange_id,options in _V10_FUTURE_EXCHANGES:
            try:
                rows.extend((float(x["volume"]),x["symbol"]) for x in _linear_futures_ticker_rows(exchange_id,options)
                            if float(x.get("volume",0))>=MIN_SIGNAL_VOL_USDT and x["symbol"] not in DAILY_EXCLUDE and x["symbol"] not in TREND_SKIP)
            except Exception: continue
    rows.sort(reverse=True)
    if rows:
        _top_cache[0],_top_cache[1]=time.time(),[b for _,b in rows]
        return _top_cache[1][:n]
    if binance_only: return COINS[:n]
    return trend_universe(n)

_HOT=[0,["BTC","ETH"]]
def hot_coins_for(sym):
    if time.time()-_HOT[0]>3600:
        try:
            rows=all_futures_ticker_rows()
            if rows:
                pop=sorted([r for r in rows if r["symbol"] in ("BTC","ETH","SOL","BNB","XRP","DOGE","ADA")],
                           key=lambda x:-x["volume"])
                _HOT[0]=time.time()
                _HOT[1]=[r["symbol"] for r in pop[:2]] or ["BTC","ETH"]
        except Exception as _ex: log.debug('ignored: %s', _ex)
    others=[c for c in _HOT[1] if c!=sym]
    coins=([sym]+others)[:3]
    while len(coins)<3:
        for c in ("BTC","ETH","SOL"):
            if c not in coins: coins.append(c); break
    return coins

def wilder(s,n): return s.ewm(alpha=1/n,adjust=False,min_periods=n).mean()
def ema(s,n): return s.ewm(span=n,adjust=False,min_periods=n).mean()
def true_range(df):
    pc=df["close"].shift()
    return pd.concat([df["high"]-df["low"],(df["high"]-pc).abs(),(df["low"]-pc).abs()],axis=1).max(axis=1)
def rsi_calc(close,n=14):
    d=close.diff()
    up,dn=wilder(d.clip(lower=0),n),wilder((-d).clip(lower=0),n)
    out=100-100/(1+up/dn.replace(0,np.nan))
    out[(dn==0)&up.notna()]=100.0
    return out
def macd_calc(close,fast=MACD_FAST,slow=MACD_SLOW,sig=MACD_SIGNAL):
    efast=ema(close,fast); eslow=ema(close,slow)
    macd=efast-eslow; signal_line=ema(macd,sig); hist=macd-signal_line
    return macd,signal_line,hist


def adx_calc(df,n=14):
    """Wilder ADX (causal). Computed once per frame so a decision is O(1)."""
    up=df["high"].diff(); down=-df["low"].diff()
    plus=pd.Series(np.where((up>down)&(up>0),up,0.0),index=df.index)
    minus=pd.Series(np.where((down>up)&(down>0),down,0.0),index=df.index)
    atr=wilder(true_range(df),n).replace(0,np.nan)
    pdi=100*wilder(plus,n)/atr; mdi=100*wilder(minus,n)/atr
    dx=100*(pdi-mdi).abs()/(pdi+mdi).replace(0,np.nan)
    return wilder(dx,n)

def add_indicators(df,atrp_win=100):
    df=df.copy(); c=df["close"]
    df["ema20"],df["ema50"],df["ema200"]=ema(c,20),ema(c,50),ema(c,200)
    df["rsi"]=rsi_calc(c); df["atr"]=wilder(true_range(df),14); df["adx"]=adx_calc(df)
    df["rvol"]=df["volume"]/df["volume"].rolling(20).mean().replace(0,np.nan)
    df["macd"],df["macd_sig"],df["macd_hist"]=macd_calc(c)
    mid,sd=c.rolling(20).mean(),c.rolling(20).std()
    df["bb_mid"],df["bb_up"],df["bb_lo"]=mid,mid+2*sd,mid-2*sd
    atrp=df["atr"]/c
    df["atrp"]=atrp.rolling(atrp_win,min_periods=min(atrp_win,30)).apply(lambda x:(x[-1]>=x).mean()*100,raw=True)
    rng=(df["high"]-df["low"]).replace(0,np.nan)
    df["wick_up"]=(df["high"]-df[["close","open"]].max(axis=1))/rng
    df["wick_dn"]=(df[["close","open"]].min(axis=1)-df["low"])/rng
    df["ext_atr"]=(c-df["ema20"])/df["atr"]
    tp=(df["high"]+df["low"]+df["close"])/3
    df["vwap"]=(tp*df["volume"]).rolling(50).sum()/df["volume"].rolling(50).sum().replace(0,np.nan)
    df["highest_10"]=df["high"].rolling(10).max()
    df["lowest_10"]=df["low"].rolling(10).min()
    return df

def detect_trend(df,i):
    if i<50: return "unknown"
    r=df.iloc[i]
    if pd.isna(r["ema20"]) or pd.isna(r["ema50"]) or pd.isna(r["ema200"]): return "unknown"
    if r["ema20"]>r["ema50"]>r["ema200"] and r["close"]>r["ema20"]: return "strong_up"
    if r["ema20"]>r["ema50"] and r["close"]>r["ema200"]: return "up"
    if r["ema20"]<r["ema50"]<r["ema200"] and r["close"]<r["ema20"]: return "strong_down"
    if r["ema20"]<r["ema50"] and r["close"]<r["ema200"]: return "down"
    return "range"

def daily_bias(df_d):
    try:
        if df_d is None or len(df_d)<200: return 0
        last=df_d.iloc[-1]; c=float(last["close"])
        e20=float(last["ema20"]) if not pd.isna(last["ema20"]) else c
        e50=float(last["ema50"]) if not pd.isna(last["ema50"]) else c
        e200=float(last["ema200"]) if not pd.isna(last["ema200"]) else c
        rsi_v=float(last["rsi"]) if not pd.isna(last["rsi"]) else 50
        score=0
        if c<e50: score-=1
        if c<e200: score-=1
        if c>e50: score+=1
        if c>e200: score+=1
        if e20<e50: score-=1
        if e50<e200: score-=1
        if e20>e50: score+=1
        if e50>e200: score+=1
        if rsi_v<45: score-=1
        if rsi_v>55: score+=1
        try:
            change_7d=(c/float(df_d["close"].iloc[-8])-1)*100
            if change_7d<-5: score-=1
            if change_7d>5: score+=1
        except Exception as _ex: log.debug('ignored: %s', _ex)
        if score<=-2: return -1
        if score>=2: return 1
        return 0
    except Exception: return 0

def _find_pattern_pivots(df,left=5,right=5,max_pivots=8):
    highs,lows=[],[]; n=len(df)
    if n<left+right+5: return highs,lows
    for i in range(left,n-right):
        try:
            h=float(df["high"].iloc[i]); l=float(df["low"].iloc[i])
            is_high=all(h>=float(df["high"].iloc[i-j]) for j in range(1,left+1)) and all(h>=float(df["high"].iloc[i+j]) for j in range(1,right+1))
            if is_high: highs.append((i,h))
            is_low=all(l<=float(df["low"].iloc[i-j]) for j in range(1,left+1)) and all(l<=float(df["low"].iloc[i+j]) for j in range(1,right+1))
            if is_low: lows.append((i,l))
        except Exception: continue
    return highs[-max_pivots:],lows[-max_pivots:]

def _approx_equal(a,b,tol_pct=2.0):
    if a==0 or b==0: return False
    return abs(a-b)/max(a,b)*100<=tol_pct

def _pt(df,i,price): return (int(df["t"].iloc[i]),float(price))
def _seg(p1,p2,color="neutral",ext=False):
    return dict(t1=int(p1[0]),p1=float(p1[1]),t2=int(p2[0]),p2=float(p2[1]),ext=ext,color=color)
def _mark(p,label): return dict(t=int(p[0]),p=float(p[1]),label=label)
def _fit_seg(sub,slope,icpt,color):
    last=len(sub)-1
    return _seg((int(sub["t"].iloc[0]),icpt),(int(sub["t"].iloc[-1]),icpt+slope*last),color,True)

def detect_double_top_bottom(df):
    highs,lows=_find_pattern_pivots(df,5,5,8)
    patterns=[]
    last_t=int(df["t"].iloc[-1]); cur=float(df["close"].iloc[-1])
    if len(highs)>=2:
        h1_i,h1_p=highs[-2]; h2_i,h2_p=highs[-1]
        if h2_i-h1_i>=5 and _approx_equal(h1_p,h2_p,1.5):
            neck=float(df["low"].iloc[h1_i:h2_i+1].min())
            if cur<neck:
                p1=_pt(df,h1_i,h1_p); p2=_pt(df,h2_i,h2_p)
                patterns.append(dict(name="Double Top",bias="bearish",confirmed=True,
                    pivot1=h1_p,pivot2=h2_p,neckline=neck,
                    segments=[_seg(p1,p2,"bearish"),_seg((p1[0],neck),(last_t,neck),"neck",True)],
                    marks=[_mark(p1,"T1"),_mark(p2,"T2")]))
    if len(lows)>=2:
        l1_i,l1_p=lows[-2]; l2_i,l2_p=lows[-1]
        if l2_i-l1_i>=5 and _approx_equal(l1_p,l2_p,1.5):
            neck=float(df["high"].iloc[l1_i:l2_i+1].max())
            if cur>neck:
                p1=_pt(df,l1_i,l1_p); p2=_pt(df,l2_i,l2_p)
                patterns.append(dict(name="Double Bottom",bias="bullish",confirmed=True,
                    pivot1=l1_p,pivot2=l2_p,neckline=neck,
                    segments=[_seg(p1,p2,"bullish"),_seg((p1[0],neck),(last_t,neck),"neck",True)],
                    marks=[_mark(p1,"B1"),_mark(p2,"B2")]))
    return patterns

def detect_head_shoulders(df):
    highs,lows=_find_pattern_pivots(df,5,5,10)
    patterns=[]
    last_t=int(df["t"].iloc[-1]); cur=float(df["close"].iloc[-1])
    if len(highs)>=3:
        l_sh,head,r_sh=highs[-3],highs[-2],highs[-1]
        if head[1]>l_sh[1] and head[1]>r_sh[1]:
            if _approx_equal(l_sh[1],r_sh[1],3.0) and (r_sh[0]-l_sh[0])>=15:
                neck=float(df["low"].iloc[l_sh[0]:r_sh[0]+1].min())
                if cur<neck:
                    pl=_pt(df,l_sh[0],l_sh[1]); ph=_pt(df,head[0],head[1]); pr=_pt(df,r_sh[0],r_sh[1])
                    patterns.append(dict(name="Head & Shoulders",bias="bearish",confirmed=True,
                        head=head[1],neckline=neck,
                        segments=[_seg(pl,ph,"bearish"),_seg(ph,pr,"bearish"),_seg((pl[0],neck),(last_t,neck),"neck",True)],
                        marks=[_mark(pl,"LS"),_mark(ph,"H"),_mark(pr,"RS")]))
    if len(lows)>=3:
        l_sh,head,r_sh=lows[-3],lows[-2],lows[-1]
        if head[1]<l_sh[1] and head[1]<r_sh[1]:
            if _approx_equal(l_sh[1],r_sh[1],3.0) and (r_sh[0]-l_sh[0])>=15:
                neck=float(df["high"].iloc[l_sh[0]:r_sh[0]+1].max())
                if cur>neck:
                    pl=_pt(df,l_sh[0],l_sh[1]); ph=_pt(df,head[0],head[1]); pr=_pt(df,r_sh[0],r_sh[1])
                    patterns.append(dict(name="Inverse H&S",bias="bullish",confirmed=True,
                        head=head[1],neckline=neck,
                        segments=[_seg(pl,ph,"bullish"),_seg(ph,pr,"bullish"),_seg((pl[0],neck),(last_t,neck),"neck",True)],
                        marks=[_mark(pl,"LS"),_mark(ph,"H"),_mark(pr,"RS")]))
    return patterns

def detect_triangle(df,lookback=40):
    if len(df)<lookback: return []
    sub=df.tail(lookback).reset_index(drop=True)
    x=np.arange(len(sub))
    try:
        hs,hb=np.polyfit(x,sub["high"].values.astype(float),1)
        ls,lb=np.polyfit(x,sub["low"].values.astype(float),1)
    except Exception: return []
    if abs(hs)<1e-9 or abs(ls)<1e-9: return []
    patterns=[]
    if abs(hs)/max(sub["high"].mean(),1e-9)<0.0005 and ls>0:
        patterns.append(dict(name="Ascending Triangle",bias="bullish",confirmed=True,
            segments=[_fit_seg(sub,hs,hb,"bullish"),_fit_seg(sub,ls,lb,"bullish")],marks=[]))
    elif abs(ls)/max(sub["low"].mean(),1e-9)<0.0005 and hs<0:
        patterns.append(dict(name="Descending Triangle",bias="bearish",confirmed=True,
            segments=[_fit_seg(sub,hs,hb,"bearish"),_fit_seg(sub,ls,lb,"bearish")],marks=[]))
    elif hs<0 and ls>0:
        patterns.append(dict(name="Symmetrical Triangle",bias="neutral",confirmed=False,
            segments=[_fit_seg(sub,hs,hb,"neutral"),_fit_seg(sub,ls,lb,"neutral")],marks=[]))
    return patterns

def detect_flags(df,lookback=30):
    if len(df)<lookback+10: return []
    recent=df.tail(lookback).reset_index(drop=True)
    split=int(lookback*0.3)
    imp=recent.iloc[:split]; consol=recent.iloc[split:]
    if len(imp)<5 or len(consol)<5: return []
    try:
        imp_move=(float(imp["close"].iloc[-1])/float(imp["close"].iloc[0])-1)*100
        consol_move=(float(consol["close"].iloc[-1])/float(consol["close"].iloc[0])-1)*100
        consol_range=(float(consol["high"].max())/float(consol["low"].min())-1)*100
    except Exception: return []
    t_c1=int(consol["t"].iloc[0]); t_c2=int(consol["t"].iloc[-1])
    hi_c=float(consol["high"].max()); lo_c=float(consol["low"].min())
    channel=[_seg((t_c1,hi_c),(t_c2,hi_c),"neutral",True),_seg((t_c1,lo_c),(t_c2,lo_c),"neutral",True)]
    pole_p1=(int(imp["t"].iloc[0]),float(imp["close"].iloc[0]))
    pole_p2=(int(imp["t"].iloc[-1]),float(imp["close"].iloc[-1]))
    patterns=[]
    if imp_move>5 and -5<consol_move<0 and consol_range<imp_move*0.5:
        patterns.append(dict(name="Bull Flag",bias="bullish",confirmed=True,
            segments=[_seg(pole_p1,pole_p2,"bullish")]+channel,marks=[]))
    elif imp_move<-5 and 0<consol_move<5 and consol_range<abs(imp_move)*0.5:
        patterns.append(dict(name="Bear Flag",bias="bearish",confirmed=True,
            segments=[_seg(pole_p1,pole_p2,"bearish")]+channel,marks=[]))
    return patterns

def detect_wedge(df,lookback=40):
    if len(df)<lookback: return []
    sub=df.tail(lookback).reset_index(drop=True)
    x=np.arange(len(sub))
    try:
        hs,hb=np.polyfit(x,sub["high"].values.astype(float),1)
        ls,lb=np.polyfit(x,sub["low"].values.astype(float),1)
    except Exception: return []
    patterns=[]
    if hs>0 and ls>0 and ls>hs*1.5:
        patterns.append(dict(name="Rising Wedge",bias="bearish",confirmed=True,
            segments=[_fit_seg(sub,hs,hb,"bearish"),_fit_seg(sub,ls,lb,"bearish")],marks=[]))
    elif hs<0 and ls<0 and hs<ls*1.5:
        patterns.append(dict(name="Falling Wedge",bias="bullish",confirmed=True,
            segments=[_fit_seg(sub,hs,hb,"bullish"),_fit_seg(sub,ls,lb,"bullish")],marks=[]))
    return patterns

def detect_all_patterns(df,tf=None):
    out=[]
    try: out+=detect_head_shoulders(df)
    except Exception as _ex: log.debug('ignored: %s', _ex)
    try: out+=detect_double_top_bottom(df)
    except Exception as _ex: log.debug('ignored: %s', _ex)
    try: out+=detect_triangle(df)
    except Exception as _ex: log.debug('ignored: %s', _ex)
    try: out+=detect_flags(df)
    except Exception as _ex: log.debug('ignored: %s', _ex)
    try: out+=detect_wedge(df)
    except Exception as _ex: log.debug('ignored: %s', _ex)
    confirmed=[p for p in out if p.get("confirmed")]
    if tf:
        for p in confirmed: p["tf"]=tf
    return confirmed

def find_sr_levels(df,lookback=SR_LOOKBACK):
    try:
        sub=df.tail(lookback).reset_index(drop=True)
        if len(sub)<20: return [],[]
        highs,lows=[],[]
        for i in range(3,len(sub)-3):
            h=float(sub["high"].iloc[i]); l=float(sub["low"].iloc[i])
            if pd.isna(h) or pd.isna(l): continue
            if all(h>=float(sub["high"].iloc[i-j]) for j in range(1,4)) and all(h>=float(sub["high"].iloc[i+j]) for j in range(1,4)): highs.append(h)
            if all(l<=float(sub["low"].iloc[i-j]) for j in range(1,4)) and all(l<=float(sub["low"].iloc[i+j]) for j in range(1,4)): lows.append(l)
        def merge(levels):
            if not levels: return []
            levels=sorted(levels); merged=[levels[0]]
            for lv in levels[1:]:
                if abs(lv-merged[-1])/merged[-1]*100<SR_MERGE_PCT: merged[-1]=(merged[-1]+lv)/2
                else: merged.append(lv)
            return merged
        return merge(highs),merge(lows)
    except Exception: return [],[]

def detect_candle_pattern(df,i):
    if i<5: return None
    r=df.iloc[i]; o,h,l,c=float(r["open"]),float(r["high"]),float(r["low"]),float(r["close"])
    body=abs(c-o); rng=h-l
    if rng==0: return None
    upper=h-max(o,c); lower=min(o,c)-l
    if lower>body*2 and upper<body*0.5 and body>0: return "مطرقة"
    if upper>body*2 and lower<body*0.5 and body>0: return "شهاب"
    if body<rng*0.1: return "دوجي"
    if i>=1:
        prev=df.iloc[i-1]
        if c>o and prev["close"]<prev["open"] and c>float(prev["open"]) and o<float(prev["close"]): return "ابتلاع صاعد"
        if c<o and prev["close"]>prev["open"] and c<float(prev["open"]) and o>float(prev["close"]): return "ابتلاع هابط"
    return None

def fib_levels(df,lookback=SR_LOOKBACK):
    try:
        sub=df.tail(lookback); hi=float(sub["high"].max()); lo=float(sub["low"].min())
        diff=hi-lo
        if diff<=0: return []
        return [round(hi-diff*f,6) for f in FIB_LEVELS]
    except Exception: return []

_analysis_cache={}
_ai_decision_cache={}
_ai_http_session=requests.Session()
_ai_api_lock=threading.Lock()
_ai_last_request_at=0.0


def _ai_usage_read():
    """Small local usage ledger; protects against repeated scans/restarts in one deployment."""
    today=dt.datetime.now(dt.timezone.utc).date().isoformat()
    try:
        with open(RYMA_AI_USAGE_PATH,"r",encoding="utf-8") as f: state=json.load(f)
        if state.get("day")!=today: state={"day":today,"calls":0,"blocked_until":0}
    except Exception:
        state={"day":today,"calls":0,"blocked_until":0}
    return state


def _ai_usage_write(state):
    try:
        tmp=RYMA_AI_USAGE_PATH+".tmp"
        with open(tmp,"w",encoding="utf-8") as f: json.dump(state,f)
        os.replace(tmp,RYMA_AI_USAGE_PATH)
    except Exception as ex:
        log.warning("AI usage ledger could not be saved: %s",type(ex).__name__)




# ===================== Ryma SYS: independent LONG / SHORT systems (4H futures) =====================
# LONG  = L_vol_break : close>EMA200 & close>Donchian20(prev) & RVOL>1.2 & ATR-rank>=0.20
# SHORT = S_keltner   : close<EMA200 & EMA50<EMA200 & close<(SMA20-2*ATR14) & ATR-rank>=0.30
# Signal on a CLOSED 4H bar -> entry next bar. No take-profit: exit = hard stop then ATR trailing stop (+ optional time cap).
# ONE implementation used by: live analysis, radars, tracking, and /bt (sys_replay).
def sys_add_ind(df):
    d=df.copy()
    h=d["high"].astype(float); l=d["low"].astype(float); c=d["close"].astype(float); pc=c.shift(1)
    tr=pd.concat([h-l,(h-pc).abs(),(l-pc).abs()],axis=1).max(axis=1)
    d["s_atr"]=tr.ewm(alpha=1/14,adjust=False).mean()
    d["s_ema50"]=c.ewm(span=50,adjust=False).mean()
    d["s_ema200"]=c.ewm(span=200,adjust=False).mean()
    d["s_dch20"]=h.rolling(20).max().shift(1)
    d["s_kcdn"]=c.rolling(20).mean()-2.0*d["s_atr"]
    d["s_atr_rank"]=(d["s_atr"]/c).rolling(100).rank(pct=True)
    vm=d["volume"].astype(float).rolling(20).mean()
    d["s_rvol"]=d["volume"].astype(float)/vm.replace(0,np.nan)
    # RC8 candidate engines (research): Keltner breakout EMA35/ATR17/x2 ; ADX + DI ; OBV
    d["s_ema35"]=c.ewm(span=35,adjust=False).mean()
    d["s_atr17"]=tr.ewm(alpha=1/17,adjust=False).mean()
    d["s_kcup"]=d["s_ema35"]+2.0*d["s_atr17"]
    up=h.diff(); dn=-l.diff()
    pdm=pd.Series(np.where((up>dn)&(up>0),up,0.0),index=d.index); mdm=pd.Series(np.where((dn>up)&(dn>0),dn,0.0),index=d.index)
    a14=tr.ewm(alpha=1/14,adjust=False).mean().replace(0,np.nan)
    d["s_pdi"]=100*pdm.ewm(alpha=1/14,adjust=False).mean()/a14
    d["s_mdi"]=100*mdm.ewm(alpha=1/14,adjust=False).mean()/a14
    dx=100*(d["s_pdi"]-d["s_mdi"]).abs()/(d["s_pdi"]+d["s_mdi"]).replace(0,np.nan)
    d["s_adx"]=dx.ewm(alpha=1/14,adjust=False).mean()
    d["s_adx_prev"]=d["s_adx"].shift(3)
    obv=(np.sign(c.diff()).fillna(0)*d["volume"].astype(float)).cumsum()
    d["s_obv"]=obv; d["s_obv_ema"]=obv.ewm(span=20,adjust=False).mean()
    up_n=sum((c>c.rolling(n).max().shift(1)).astype(int) for n in DONCH_LENS)
    dn_n=sum((c<c.rolling(n).min().shift(1)).astype(int) for n in DONCH_LENS)
    d["s_dup"]=up_n; d["s_ddn"]=dn_n
    return d

def sys_engine_name(side,prm=None):
    prm=prm or sys_params()
    if int(side)==1: return {"keltner":"L_keltner35","ema_adx":"L_ema_adx","donchian_ens":"L_donchian_ens"}.get(prm.get("long_engine"),SYS_CFG[1]["name"])
    return {"adx_obv":"S_adx35_obv","donchian_ens":"S_donchian_ens"}.get(prm.get("short_engine"),SYS_CFG[-1]["name"])

_BTC_REG={"t":0.0,"years":0.0,"ser":None}
def btc_regime_series(years=1.0):
    """pd.Series(bool) indexed by 4H bar open time: BTC close > EMA200 as-of that CLOSED bar. Cached 10 minutes. Raises when BTC data is missing (callers fail closed)."""
    years=min(max(float(years),0.3),4.0)
    if _BTC_REG["ser"] is not None and time.time()-_BTC_REG["t"]<600 and _BTC_REG["years"]>=years-1e-9: return _BTC_REG["ser"]
    raw,_src,_r1=_sys_frames("BTC",years,need_1h=False)
    c=raw["close"].astype(float); e=c.ewm(span=200,adjust=False).mean()
    ser=pd.Series((c>e).to_numpy(),index=raw["t"].to_numpy("int64"))
    _BTC_REG.update(t=time.time(),years=years,ser=ser); return ser


def sys_atr_1h(d1):
    """ATR(14) Wilder-style on a 1H frame (same smoothing as the 4H s_atr). Returns the whole Series."""
    h=d1["high"].astype(float); l=d1["low"].astype(float); c=d1["close"].astype(float); pc=c.shift(1)
    tr=pd.concat([h-l,(h-pc).abs(),(l-pc).abs()],axis=1).max(axis=1)
    return tr.ewm(alpha=1/14,adjust=False).mean()

def sys_flags(d,prm=None):
    """Vectorised entry flags (+1 long / -1 short / 0) incl. the volatility filter. Identical rule set live and in /bt."""
    prm=prm or sys_params(); cl=d["close"].astype(float)
    eng=prm.get("long_engine","vol_break"); seng=prm.get("short_engine","keltner")
    if eng=="keltner": L=(cl>d["s_kcup"])
    elif eng=="ema_adx": L=(cl>d["s_ema50"])&(d["s_ema50"]>d["s_ema200"])&(d["s_adx"]>25)&(d["s_adx"]>d["s_adx_prev"])
    elif eng=="donchian_ens": L=(d["s_dup"]>=DONCH_MIN)&(d["s_dup"].shift(1)<DONCH_MIN)
    else: L=(cl>d["s_ema200"])&(cl>d["s_dch20"])&(d["s_rvol"]>SYS_RVOL_MIN)&(d["s_atr_rank"]>=SYS_CFG[1]["vol"])
    if seng=="adx_obv": S=(d["s_adx"]>35)&(d["s_mdi"]>d["s_pdi"])&(d["s_obv"]<d["s_obv_ema"])
    elif seng=="donchian_ens": S=(d["s_ddn"]>=DONCH_MIN)&(d["s_ddn"].shift(1)<DONCH_MIN)
    else: S=(cl<d["s_ema200"])&(d["s_ema50"]<d["s_ema200"])&(cl<d["s_kcdn"])&(d["s_atr_rank"]>=SYS_CFG[-1]["vol"])
    L=L.fillna(False)&bool(prm.get("long",True)); S=S.fillna(False)&bool(prm.get("short",True))
    if prm.get("regime","off")=="btc200":
        span=(float(d["t"].iloc[-1])-float(d["t"].iloc[0]))/(365*86400000.0)+0.25
        ser=btc_regime_series(span)                       # raises NoData-like errors upward: no regime data = no signal (fail closed)
        bull=ser.reindex(d["t"].to_numpy("int64"),method="ffill")
        known=bull.notna().to_numpy(); bv=bull.fillna(False).astype(bool).to_numpy()
        L=L&pd.Series(known&bv,index=L.index); S=S&pd.Series(known&~bv,index=S.index)
    both=L&S                                   # dual-engine guard: a bar that satisfies BOTH engines is contradictory -> no signal
    L=L&~both; S=S&~both
    return np.where(L.to_numpy(),1,np.where(S.to_numpy(),-1,0))

def sys_conditions(d,i=-1,prm=None):
    """Per-side checklist on bar i (used for opportunity decision and for radar 'how close are we' readings)."""
    prm=prm or sys_params()
    r=d.iloc[i]; c=float(r["close"])
    f=lambda k: float(r[k]) if np.isfinite(r[k]) else float("nan")
    e200,e50,dch,kcd,rk,rv=f("s_ema200"),f("s_ema50"),f("s_dch20"),f("s_kcdn"),f("s_atr_rank"),f("s_rvol")
    ok=lambda x: bool(x) if np.isfinite(x) else False
    L=[("السعر فوق EMA200",ok(c>e200)),("اختراق قمة 20 شمعة (Donchian)",ok(c>dch)),
       (f"حجم نسبي > {SYS_RVOL_MIN:g}",ok(rv>SYS_RVOL_MIN)),(f"ترتيب التذبذب ≥ {SYS_CFG[1]['vol']:.2f}",ok(rk>=SYS_CFG[1]["vol"]))]
    S=[("السعر تحت EMA200",ok(c<e200)),("EMA50 تحت EMA200",ok(e50<e200)),
       ("إغلاق تحت قناة كلتنر السفلية",ok(c<kcd)),(f"ترتيب التذبذب ≥ {SYS_CFG[-1]['vol']:.2f}",ok(rk>=SYS_CFG[-1]["vol"]))]
    eng=prm.get("long_engine","vol_break"); seng=prm.get("short_engine","keltner")
    if eng=="keltner":
        L=[("إغلاق فوق قناة كلتنر العليا (EMA35 + 2×ATR17)",ok(c>f("s_kcup"))),("السعر فوق EMA35",ok(c>f("s_ema35")))]
    elif eng=="ema_adx":
        L=[("EMA50 فوق EMA200",ok(e50>e200)),("السعر فوق EMA50",ok(c>e50)),("ADX > 25",ok(f("s_adx")>25)),("ADX صاعد",ok(f("s_adx")>f("s_adx_prev")))]
    if eng=="donchian_ens":
        L=[(f"اختراق ≥{DONCH_MIN} من {len(DONCH_LENS)} قنوات Donchian معاً",ok(f("s_dup")>=DONCH_MIN)),("السعر فوق EMA50",ok(c>e50))]
    if seng=="donchian_ens":
        S=[(f"كسر ≥{DONCH_MIN} من {len(DONCH_LENS)} قنوات Donchian معاً",ok(f("s_ddn")>=DONCH_MIN)),("السعر تحت EMA50",ok(c<e50))]
    if seng=="adx_obv":
        S=[("ADX > 35",ok(f("s_adx")>35)),("-DI فوق +DI",ok(f("s_mdi")>f("s_pdi"))),("OBV تحت متوسطه",ok(f("s_obv")<f("s_obv_ema")))]
    return {1:L,-1:S},dict(close=c,ema200=e200,ema50=e50,dch20=dch,kcdn=kcd,atr_rank=rk,rvol=rv,atr=f("s_atr"))

def _sys_clean(p):
    out=dict(SYS_DEFAULTS); out.update(p or {})
    out["lev"]=int(out["lev"]); out["cap_h"]=int(out["cap_h"])
    if not 1<=out["lev"]<=SYS_LEV_MAX: raise ValueError(f"lev must be within 1..{SYS_LEV_MAX}")
    if out["cap_h"] not in (0,2,4,8,12,24,48,72,96,240): raise ValueError("cap_h must be 2,4,8,12,24,48,72 or 96 (0/240 are coerced to 96)")
    if out["mode"] not in ("scalp","swing","trend","ladder","dyn"): raise ValueError("mode must be dyn, swing, scalp, ladder or trend")
    out["regime"]=str(out.get("regime","off")).lower()
    if out["regime"] not in REGIMES: raise ValueError("regime must be off or btc200")
    out["long_engine"]=str(out.get("long_engine","vol_break")).lower(); out["short_engine"]=str(out.get("short_engine","keltner")).lower()
    if out["long_engine"] not in LONG_ENGINES: raise ValueError("long_engine must be one of "+"/".join(LONG_ENGINES))
    if out["short_engine"] not in SHORT_ENGINES: raise ValueError("short_engine must be one of "+"/".join(SHORT_ENGINES))
    # HARD 96h rule: no unlimited / weeks-long holds. Old stored settings (cap_h=0 or mode=trend) are coerced here.
    if out["cap_h"]==0 or out["cap_h"]>HARD_MAX_HOLD_HOURS: out["cap_h"]=HARD_MAX_HOLD_HOURS
    if out["mode"]=="trend" and not ALLOW_TREND_MODE: out["mode"]="dyn"
    out["stop_k"]=float(out["stop_k"]); out["tp_k"]=float(out["tp_k"])
    if not 0.5<=out["stop_k"]<=3.0: raise ValueError("stop_k must be within 0.5..3 (ATR 1H)")
    if not 0.3<=out["tp_k"]<=2.5: raise ValueError("tp_k must be within 0.3..2.5")
    out["long"]=bool(out["long"]); out["short"]=bool(out["short"])
    return out

def sys_params(override=None):
    p=dict(SYS_DEFAULTS)
    try:
        with store.lock: p.update(store.data.get("settings",{}).get("sys_params") or {})
    except Exception: pass
    if override: p.update(override)
    try: return _sys_clean(p)
    except (ValueError,TypeError): return dict(SYS_DEFAULTS)

def sys_cap_hours(prm=None): return (prm or sys_params())["cap_h"]

def sys_leverage(stop_pct,prm=None):
    """Leverage = the user's setting (default 10x, hard max 20x) but never so high that the stop sits beyond
    SYS_LIQ_FRAC of the liquidation distance (1/lev). A wide ATR stop therefore automatically lowers leverage."""
    prm=prm or sys_params()
    cap=int(SYS_LIQ_FRAC/max(float(stop_pct),1e-6))
    return int(max(1,min(int(prm["lev"]),SYS_LEV_MAX,cap)))

def sys_levels(price,side,atr,params=None,atr_1h=None,stop_px=None,nn=None,ctx=None):
    """The ONLY place the stop / targets / leverage are built (decision, tracking, radars and /bt share it).
    scalp (default): stop = stop_k x ATR(1H), 4 real targets = tp_k x (0.6,1.0,1.5,2.0) x ATR(1H), BE after TP1, time cap = cap_h.
    swing: the researched 4H ATR stop with trailing stop and no targets."""
    prm=params or sys_params(); cfg=SYS_CFG[int(side)]
    price=float(price); side=int(side)
    atr=float(atr) if atr is not None and np.isfinite(atr) and float(atr)>0 else price*0.015
    trend=prm.get("mode")=="trend"; ladder=prm.get("mode")=="ladder"
    if ladder:
        side=1; risk=price*LADDER_STOP
        tps=[{"px":price*(1+m),"pct":round(100*m,3),"frac":f,"hit":False,"src":"LADDER"} for m,f in zip(LADDER_TPS,LADDER_FRACS)]
        trail=None; stop_atr=risk/atr; exec_tf="1h"
    elif trend:
        side=1; price=float(price)
        sp=float(stop_px) if stop_px is not None and np.isfinite(stop_px) else price-3.0*atr
        sp=min(sp,price*0.98)                                   # the channel midpoint is always below the breakout close; guard the rare exception
        risk=price-sp
        tps=[{"px":price*(1+m),"pct":round(100*m,3),"frac":0.0,"hit":False,"src":"REF"} for m in TREND_REF_PCT]
        trail=None; stop_atr=risk/atr; exec_tf="1d"
    elif prm.get("mode")=="dyn":
        risk,tps,trail,stop_atr,exec_tf=_dyn_levels(price,side,atr,ctx)
    elif prm.get("mode","scalp")=="scalp":
        a1=float(atr_1h) if atr_1h is not None and np.isfinite(atr_1h) and float(atr_1h)>0 else atr/2.0
        risk=min(max(prm["stop_k"]*a1,price*SCALP_STOP_PCT[0]/100),price*SCALP_STOP_PCT[1]/100)
        tps=[{"px":price+side*m*prm["tp_k"]*a1,"pct":round(100*m*prm["tp_k"]*a1/price,3),"frac":f,"hit":False,"src":"SCALP"}
             for m,f in zip(SCALP_TP_ATR,SCALP_FRACS)]
        trail=None; stop_atr=risk/a1; exec_tf="1h"
    else:
        risk=cfg["stop"]*atr; trail=cfg["trail"]; stop_atr=cfg["stop"]; exec_tf=SYS_TF
        tps=[{"px":price+side*atr*r,"pct":round(100*atr*r/price,3),"frac":0.0,"hit":False,"src":"REF"} for r in SYS_REF_ATR]
    stop_pct=risk/price; lev=sys_leverage(stop_pct,prm)
    return {"entry":price,"sl":price-side*risk,"risk":risk,"atr":atr,"atr_1h":atr_1h,"stop_pct":round(100*stop_pct,3),
            "system":(TREND_NAME if trend else LADDER_NAME if ladder else sys_engine_name(side,prm)),"nn":nn,"mode":("scalp" if ladder else prm.get("mode","scalp")),"exec_tf":exec_tf,"trail_atr":trail,"stop_atr":round(stop_atr,2),
            "lev":lev,"margin_pct":round(100*SYS_MARGIN_PCT,2),"notional_pct":round(100*SYS_MARGIN_PCT*lev,1),
            "cap_risk_pct":round(100*SYS_MARGIN_PCT*lev*stop_pct,2),"tps":tps}

def sys_dyn_context(d,i=-1):
    """Context AS-OF closed bar i, using only information known at that bar: fractal swing highs/lows (a pivot needs DYN_PIV
    bars to its right, so it is only used after it is confirmed), trend strength and volatility rank. Same function live and in /bt."""
    n=len(d); i=n+i if i<0 else int(i)
    H=d["high"].to_numpy(float); L=d["low"].to_numpy(float); p=DYN_PIV
    res=[];sup=[]
    for k in range(max(p,i-DYN_LOOKBACK),i-p+1):
        if H[k]>=H[k-p:k+p+1].max(): res.append(float(H[k]))
        if L[k]<=L[k-p:k+p+1].min(): sup.append(float(L[k]))
    atr=float(d["s_atr"].iloc[i]) if np.isfinite(d["s_atr"].iloc[i]) else 0.0
    e50=float(d["s_ema50"].iloc[i]); e200=float(d["s_ema200"].iloc[i])
    rk=d["s_atr_rank"].iloc[i]
    return {"res":res,"sup":sup,"trend_atr":((e50-e200)/atr if atr>0 else 0.0),"atr_rank":(float(rk) if np.isfinite(rk) else None)}

def _dyn_levels(price,side,atr,ctx=None):
    """Dynamic stop + 4 targets. Stop: nearest confirmed swing beyond the price (+0.25 ATR buffer) when its distance is within
    1.5..2.5 ATR, else 2 ATR; +10% when volatility rank >= 0.8. Targets: 1.0/1.8/2.8/4.0 x stop distance, scaled by trend strength
    (0.84..1.16), snapped just BEFORE a swing level within 0.3R, then forced into the realistic band: TP1 >= 2.5% (and >= 0.8R),
    TP4 <= 12% (and <= 6 ATR), gaps >= 0.8%. Stop: 1.5-2.5 ATR and 2%-6% of price."""
    ctx=ctx or {}; price=float(price); side=int(side); atr=float(atr)
    res=sorted(x for x in ctx.get("res",[]) if x>price); sup=sorted((x for x in ctx.get("sup",[]) if x<price),reverse=True)
    stopref,obst=(sup,res) if side==1 else (res[:],sup)
    if side==-1: stopref=res
    lo=max(DYN_STOP_ATR[0]*atr,DYN_STOP_PCT[0]*price)
    hi=max(lo,min(DYN_STOP_ATR[1]*atr,DYN_STOP_PCT[1]*price))
    dist=None
    for s_ in stopref:
        d_=abs(price-s_)+0.40*atr   # widened buffer beyond the swing level (was 0.25 ATR): backtest showed 38% of trades hit the hard stop outright, much of it likely ordinary wick noise clearing a too-tight buffer rather than a real reversal
        if d_>=lo: dist=d_; break
    if dist is None or dist>hi: dist=min(max(2.0*atr,lo),hi)
    rk=ctx.get("atr_rank")
    if rk is not None and rk>=0.8: dist*=1.1
    risk=min(max(dist,lo),hi)
    aligned=max(-2.0,min(2.0,side*float(ctx.get("trend_atr",0.0) or 0.0)))
    scale=1.0+0.08*aligned
    raw=[]
    for j,m in enumerate(DYN_TP_R):
        d_=risk*m*scale; px=price+side*d_
        for o_ in obst:                       # stop just BEFORE a nearby swing level (price often reverses there)
            if abs(o_-px)<=DYN_SNAP_R*risk and abs(o_-price)>=DYN_TP_MIN_R*risk:
                px=o_-side*0.1*atr; break
        raw.append(abs(px-price)/price)
    # ---- realistic percentage band: TP1 >= 2.5% (and >= 0.8R) ... TP4 <= 12% (and <= 6 ATR), strictly increasing ----
    g=max(DYN_MIN_GAP_PCT,DYN_MIN_GAP_ATR*atr/price)
    lo_p=max(DYN_TP_MIN_PCT,DYN_TP_MIN_R*risk/price)
    hi_p=min(DYN_TP_MAX_PCT,DYN_TP_MAX_ATR_REACH*atr/price)
    hi_p=max(hi_p,DYN_TP_MIN_PCT+3*DYN_MIN_GAP_PCT)       # a band that cannot hold 4 separated targets is widened to the minimum
    lo_p=min(lo_p,hi_p-3*DYN_MIN_GAP_PCT)
    g=min(g,max(DYN_MIN_GAP_PCT*0.5,(hi_p-lo_p)/3))
    p1=max(raw[0],lo_p); p1=min(p1,hi_p-3*g) if hi_p-3*g>=lo_p else lo_p
    span=max(raw[-1]-raw[0],1e-9); top=min(max(raw[-1],p1+3*g),hi_p)
    pc=[p1]+[p1+(top-p1)*max(0.0,(raw[j]-raw[0]))/span for j in range(1,4)]
    for j in range(1,4): pc[j]=max(pc[j],pc[j-1]+g)
    if pc[3]>hi_p:                                         # compress from the top, keep spacing
        pc[3]=hi_p
        for j in (2,1): pc[j]=min(pc[j],pc[j+1]-g)
    tps=[]
    for j,pj in enumerate(pc):
        px=price+side*price*pj
        tps.append({"px":px,"pct":round(100*pj,3),"frac":DYN_FRACS[j],"hit":False,"src":"DYN","r":round(price*pj/risk,2)})
    return risk,tps,DYN_TRAIL_ATR,risk/atr,SYS_TF

def sys_hold_txt(lang="ar"):
    ch=sys_cap_hours()
    return ("no time cap" if lang=="en" else "بلا حد زمني") if ch<=0 else (f"{ch}h" if lang=="en" else f"{ch} ساعة")

def sys_info_lines(lv,lang="ar"):
    out=_sys_info_lines_full(lv,lang)
    return out if SHOW_SIZING else [x for x in out if not x.lstrip().startswith("⚙️")]

def _sys_info_lines_full(lv,lang="ar"):
    """Exit / leverage / capital-risk lines shown on every alert."""
    if not lv or "lev" not in lv: return []
    scalp=lv.get("mode")=="scalp"
    if lv.get("mode")=="dyn":
        ex=(f"🔄 After TP1 the stop moves to entry · after TP2 the rest trails {lv['trail_atr']:g}×ATR · max hold {sys_hold_txt('en')}" if lang=="en" else
            f"🔄 بعد الهدف 1 يُنقل الوقف للدخول · بعد الهدف 2 يتحرك الوقف {lv['trail_atr']:g}×ATR خلف السعر · أقصى مدة {sys_hold_txt()}")
        ln=(f"⚙️ Margin {lv['margin_pct']:g}% · leverage {lv['lev']}x · stop {lv['stop_pct']}% = capital at risk ≈ {lv['cap_risk_pct']}%" if lang=="en" else
            f"⚙️ الهامش {lv['margin_pct']:g}% · الرافعة {lv['lev']}x · الوقف {lv['stop_pct']}% = خسارة رأس المال عند الوقف ≈ {lv['cap_risk_pct']}%")
        return [ex,ln]
    if lv.get("mode")=="trend":
        nn=lv.get("nn") or 20
        ex=(f"🔁 Exit: a DAILY close below the trailing stop (mid-point of the {nn}-day channel, only moves up) — no fixed target; historical median hold ≈ 14 days" if lang=="en" else
            f"🔁 الخروج: إغلاق يومي تحت الوقف المتحرك (منتصف قناة {nn} يوماً — يرتفع ولا ينزل) — بلا هدف ثابت؛ الوسيط التاريخي للصفقة ≈ 14 يوماً")
        ln=(f"⚙️ Margin {lv['margin_pct']:g}% of capital · leverage {lv['lev']}x · initial stop {lv['stop_pct']}% = capital at risk ≈ {lv['cap_risk_pct']}% (the exit is on the daily close, a gap can cost more)" if lang=="en" else
            f"⚙️ الهامش {lv['margin_pct']:g}% من رأس المال · الرافعة {lv['lev']}x · الوقف الأولي {lv['stop_pct']}% = خسارة رأس المال ≈ {lv['cap_risk_pct']}% (الخروج عند الإغلاق اليومي؛ الفجوات قد تزيد الخسارة)")
        return [ex,ln]
    if lang=="en":
        ex=(f"🔄 After TP1 the stop moves to entry · max hold {sys_hold_txt('en')}" if scalp else
            f"🔁 Exit: trailing stop {lv['trail_atr']:g}×ATR after a hard stop {lv['stop_atr']:g}×ATR — no fixed target")
        return [ex,f"⚙️ Margin {lv['margin_pct']:g}% of capital · leverage {lv['lev']}x · stop {lv['stop_pct']}% = capital at risk ≈ {lv['cap_risk_pct']}%"]
    ex=(f"🔄 بعد الهدف 1 يُنقل الوقف للدخول · أقصى مدة {sys_hold_txt()}" if scalp else
        f"🔁 الخروج: وقف متحرك {lv['trail_atr']:g}×ATR بعد وقف أولي {lv['stop_atr']:g}×ATR — بلا هدف ثابت")
    return [ex,f"⚙️ الهامش {lv['margin_pct']:g}% من رأس المال · الرافعة {lv['lev']}x · الوقف {lv['stop_pct']}% = خسارة رأس المال عند الوقف ≈ {lv['cap_risk_pct']}%"]

def sys_ref_lines(lv,n=2,lang="ar"):
    scalp=(lv or {}).get("mode") in ("scalp","dyn")
    lab=("Target" if scalp else "Ref level") if lang=="en" else ("الهدف" if scalp else "مستوى مرجعي")
    ic="🎯" if scalp else "📍"
    return [f"{ic} {lab} {i}: <code>{fmt(tp['px'])}</code> ({tp['pct']}%)" for i,tp in enumerate((lv.get("tps") or [])[:n],1)]

_TREND_GATE_CACHE={}
def trend_atr(d,n=14):
    h=d["high"].astype(float); l=d["low"].astype(float); c=d["close"].astype(float)
    tr=pd.concat([h-l,(h-c.shift(1)).abs(),(l-c.shift(1)).abs()],axis=1).max(axis=1)
    return tr.rolling(n).mean().to_numpy()

def trend_arrays(d):
    """Adaptive Donchian channels on DAILY bars: H[n] = highest high of the previous n days, M[n] = mid-point of the n-day channel."""
    h=d["high"].astype(float); l=d["low"].astype(float)
    H={n:h.rolling(n).max().shift(1).to_numpy() for n in TREND_NS}
    M={n:((h.rolling(n).max()+l.rolling(n).min())/2).to_numpy() for n in TREND_NS}
    return H,M

def trend_setup(gate,brk,dfrac,rv,ema_up):
    """ONE rule for live and /bt. A = confirmed breakout (BTC>SMA200 AND close>20d high). B = early setup: gate open, 0-5% under the
    20d high, daily volume >= 1.5x. C = trend setup: gate open, 0-8% under the 20d high, close above daily EMA50.
    On your 17 coins since 2022 (same trailing-stop exit, after costs): A PF 3.6 | B PF 2.6 (143 trades) | C PF 2.4 (324 trades)."""
    if not gate: return None
    if brk: return "A"
    if dfrac is None: return None
    if 0<dfrac<=0.05 and rv is not None and rv>=1.5: return "B"
    if 0<dfrac<=0.08 and ema_up: return "C"
    return None

def trend_pick(c,H,i):
    br=[n for n in TREND_NS if np.isfinite(H[n][i]) and c>H[n][i]]
    return max(br) if br else TREND_NS[0]

def trend_btc_state():
    """Gate: BTC last CLOSED daily close vs its SMA200 (cached 5 min)."""
    hit=_TREND_GATE_CACHE.get("s")
    if hit and time.time()-hit[0]<300: return hit[1]
    now_ms=int(time.time()*1000)
    raw=get_candles("BTC","1d",320,ttl=300,min_bars=TREND_GATE_N+10)
    raw=raw[raw["t"]+TF_MS["1d"]<=now_ms].reset_index(drop=True)
    if len(raw)<TREND_GATE_N+5: raise NoData("BTC: شموع يومية غير كافية لفلتر SMA200")
    c=raw["close"].astype(float); sma=float(c.rolling(TREND_GATE_N).mean().iloc[-1])
    st=dict(gate=bool(c.iloc[-1]>sma),close=float(c.iloc[-1]),sma=sma)
    _TREND_GATE_CACHE["s"]=(time.time(),st); return st

def trend_decision(sym,d1,price=None,params=None,gate_state=None):
    """DAILY long-only trend decision AS-OF the last closed daily bar: BTC>SMA200 gate AND close > highest high of the last 20 days.
    Stop = ratcheting mid-point of the broadest channel (20/40/80d) the close breaks; exit on a daily close below it."""
    prm=params or sys_params()
    if str(sym).upper() in TREND_SKIP: raise NoData(f"{sym}: stable / wrapped / gold asset — not traded")
    if d1 is None or len(d1)<TREND_MIN_BARS: raise NoData(f"{sym}: شموع يومية غير كافية ({0 if d1 is None else len(d1)}/{TREND_MIN_BARS})")
    d=d1.reset_index(drop=True); H,M=trend_arrays(d); i=len(d)-1
    c=float(d["close"].iloc[-1]); gs=gate_state or trend_btc_state(); gate=bool(gs["gate"])
    h20=float(H[20][i]) if np.isfinite(H[20][i]) else float("nan")
    brk=bool(np.isfinite(h20) and c>h20); sig=gate and brk
    nn=trend_pick(c,H,i) if brk else 20
    price=float(price) if price and np.isfinite(price) and price>0 else c
    a=trend_atr(d); atr=float(a[i]) if np.isfinite(a[i]) and a[i]>0 else price*0.04
    mid=float(M[nn][i]) if np.isfinite(M[nn][i]) else None
    lv=sys_levels(price,1,atr,prm,stop_px=mid,nn=nn)
    conds=[("BTC فوق SMA200 اليومي (فلتر السوق)",gate),("إغلاق يومي فوق أعلى سعر في آخر 20 يوماً (اختراق Donchian)",brk)]
    nmet=sum(1 for _,v in conds if v)
    try:
        vv=d["volume"].astype(float); rv1d=float(vv.iloc[-1]/max(vv.iloc[-21:-1].mean(),1e-12))
    except Exception: rv1d=None
    dist=round(100*(h20/c-1),2) if np.isfinite(h20) and c>0 else None
    reasons=[f"النظام: {LADDER_NAME if prm.get('mode')=='ladder' else TREND_NAME} (LONG اتجاه يومي)"]+[f"{'✅' if v else '❌'} {n}" for n,v in conds]
    if brk: reasons.append(f"قناة الاختراق المعتمدة: {nn} يوماً")
    vol_conf=bool(sig and rv1d is not None and rv1d>2.5)
    if vol_conf: reasons.append(f"🔥 اختراق مؤكَّد بحجم ×{rv1d:.1f} من المتوسط (في أبحاثك: أقوى فئة، لكنها تعتمد على السوق الصاعد وتتركز في عملات قليلة)")
    warnings=[]
    try: ema_up=bool(c>float(d["close"].astype(float).ewm(span=50,adjust=False).mean().iloc[-1]))
    except Exception: ema_up=False
    tier=trend_setup(gate,brk,(h20/c-1) if np.isfinite(h20) and c>0 else None,rv1d,ema_up)
    early=(tier=="B"); setupc=(tier=="C")
    if setupc:
        reasons.append(f"📈 إعداد اتجاه (درجة C): السعر فوق EMA50 اليومي وعلى بعد {dist:.1f}% تحت أعلى 20 يوماً")
        warnings.append("درجة C: إعداد قبل الاختراق وبدون حجم مؤكَّد؛ في أبحاثك على 17 عملة (2022–2026): 324 صفقة، PF 2.4، نسبة ربح 33% فقط (خسائر صغيرة متكررة وأرباح كبيرة قليلة). مخاطرة أعلى — استخدم نصف حجمك المعتاد والتزم بالوقف")
    if early:
        reasons.append(f"⚡ إعداد مبكر: حجم ×{rv1d:.1f} والسعر على بعد {dist:.1f}% تحت أعلى 20 يوماً (لم يُغلق فوقه بعد)")
        warnings.append("إعداد مبكر (درجة B): قبل تأكيد الاختراق؛ في أبحاثك على 17 عملة (2022–2026): 143 صفقة، PF 2.6، نسبة ربح 38%، والأرباح من صفقات كبيرة قليلة — الوقف أقرب من الدرجة A فاحترم الحجم")
    elif not sig and not setupc:
        if not gate: warnings.append("فلتر السوق مغلق: BTC تحت متوسط 200 يوم؛ النظام لا يشتري في هذه الحالة (قراءة مراقبة فقط — درجة C)")
        else: warnings.append("لا اختراق بعد (درجة C): الإغلاق اليومي لم يتجاوز أعلى 20 يوماً"+(f"؛ المسافة {dist:+.2f}%" if dist is not None else ""))
    if sig and abs(price-c)>0.03*c: warnings.append("السعر الحالي ابتعد أكثر من 3% عن إغلاق الإشارة؛ راجع الدخول")
    if len(d)<80: warnings.append(f"🆕 عملة حديثة: {len(d)} يوماً فقط من التاريخ؛ لا يوجد سجل كافٍ ولم تُختبر العملات الجديدة في أبحاثك — مخاطرة أعلى، خفّض الحجم")
    if SHOW_SIZING and sig and lv["lev"]<min(prm["lev"],SYS_LEV_MAX): warnings.append(f"الرافعة خُفّضت إلى {lv['lev']}x لأن الوقف واسع ({lv['stop_pct']}%)")
    if SHOW_SIZING: warnings.append(f"مخاطرة رأس المال عند الوقف ≈ {lv['cap_risk_pct']}% (هامش {lv['margin_pct']:g}% × {lv['lev']}x × وقف {lv['stop_pct']}%)")
    if prm.get("mode")=="ladder": warnings.append("الدخول من إشارة اتجاه يومي؛ التنفيذ بوقف 3% وأهداف 2/4/8/12% (بعد الهدف 1 يُنقل الوقف للدخول). الصفقة التي تنتهي بالوقف بعد تحقق الهدف 1 قد تكون تعادلاً أو ربحاً صغيراً — النتيجة النهائية تُعلن دائماً")
    else: warnings.append("نظام اتجاهي: نسبة الربح التاريخية ≈ 40% فقط، والأرباح تأتي من صفقات كبيرة قليلة؛ الخسائر الصغيرة المتكررة جزء طبيعي منه")
    return {"side":1,"grade":"A" if sig else ("B" if early else "C"),"score":(8 if early else 6 if setupc else int(round(10*nmet/2.0))+(1 if vol_conf else 0)),"opportunity":sig,"reasons":reasons,"warnings":warnings,
            "factors":{"system":TREND_NAME,"conds_met":nmet,"conds_total":2,"trend":True,"gate":gate,"dist_h20":dist,"nn":nn,"rvol_1d":(round(rv1d,2) if rv1d is not None else None),"vol_confirmed":vol_conf,"setup_ok":tier is not None,"tier":tier,
                       "atr_rank":None,"rvol_4h":None,"long_met":nmet,"short_met":0},
            "conds":{1:[(n,bool(v)) for n,v in conds],-1:[]},"atr":atr,"lv":lv,"forced":not sig,"strategy":f"Ryma {TREND_NAME}",
            "bar_t":int(d["t"].iloc[-1]),"signal_close":c,"confidence":None,"confidence_type":"not_calibrated",
            "setup":TREND_NAME,"invalidation":"إغلاق يومي تحت الوقف المتحرك"}

def sys_decision(sym,d4,price=None,params=None,d1h=None):
    """2H decision AS-OF the last closed bar of d4. Returns the same shape the bot's alerts/radars always used."""
    prm=params or sys_params()
    if d4 is None or len(d4)<SYS_MIN_BARS: raise NoData(f"{sym}: 2H context unavailable")
    d=sys_add_ind(d4)
    flags=sys_flags(d,prm); sig=int(flags[-1])
    conds,info=sys_conditions(d,-1,prm)
    nmet={s:sum(1 for _,v in conds[s] if v) for s in (1,-1)}
    nfr={s:nmet[s]/max(1,len(conds[s])) for s in (1,-1)}
    if sig!=0: side=sig; side_lean=False
    elif abs(nfr[1]-nfr[-1])>1e-9: side=1 if nfr[1]>nfr[-1] else -1; side_lean=abs(nfr[1]-nfr[-1])<0.26
    else: side=1 if info["close"]>=info["ema200"] else -1; side_lean=True
    price=float(price) if price and np.isfinite(price) and price>0 else info["close"]
    opp=bool(sig!=0)
    base=sym.split("/")[0].upper()
    weak=base in SYS_CFG[side]["weak"]
    grade=("B" if weak else "A") if opp else "C"
    score=int(round(10*nfr[side]))
    atr=info["atr"] if np.isfinite(info["atr"]) and info["atr"]>0 else price*0.015
    a1=None
    if d1h is not None and len(d1h)>=40:
        try: a1=float(sys_atr_1h(d1h).iloc[-1])
        except Exception: a1=None
    lv=sys_levels(price,side,atr,prm,atr_1h=a1,ctx=(sys_dyn_context(d,-1) if prm.get("mode")=="dyn" else None))
    cfg=dict(SYS_CFG[side]); cfg["name"]=sys_engine_name(side,prm)
    too_wide=bool(opp and lv.get("mode")=="dyn" and lv["stop_pct"]>DYN_MAX_STOP_PCT)
    if too_wide: opp=False; grade="C"        # abstain: volatility too high for a realistic 2.5%-12% target band
    reasons=[f"النظام: {cfg['name']} ({'LONG' if side==1 else 'SHORT'}) على 2H"]+[f"{'✅' if v else '❌'} {n}" for n,v in conds[side]]
    warnings=[]
    if too_wide: warnings.append(f"تقلب مرتفع جداً: الوقف سيكون {lv['stop_pct']}% (> {DYN_MAX_STOP_PCT:g}%) — لا إشارة")
    if not opp:
        warnings.append("ليست فرصة مؤكدة (درجة C): شروط النظام غير مكتملة على آخر شمعة 2H مغلقة — قراءة رادار للمراقبة فقط")
        if side_lean:
            warnings.append("⚠️ حتى اتجاه LONG/SHORT هنا تقديري وغير حاسم (الفرق بين الجهتين بسيط) — لا تُفتح صفقة فعلية بناءً عليه وحده")
        if side==1 and np.isfinite(info["dch20"]) and info["close"]>0:
            warnings.append(f"المسافة إلى اختراق Donchian20: {100*(info['dch20']/info['close']-1):+.2f}%")
        if side==-1 and np.isfinite(info["kcdn"]) and info["close"]>0:
            warnings.append(f"المسافة إلى قناة كلتنر السفلية: {100*(info['kcdn']/info['close']-1):+.2f}%")
    if opp and weak: warnings.append(f"{base} من العملات الضعيفة تاريخياً لنظام {cfg['name']} في أبحاثك؛ الدرجة B")
    drift=(price-info["close"])*side/atr if atr>0 else 0.0           # >0 = price already moved in the signal direction, <0 = against it
    entry_ok=bool(-DRIFT_AGAINST_ATR<=drift<=DRIFT_CHASE_ATR)
    if not entry_ok and opp:
        opp=False; grade="C"
        warnings.append(f"الإشارة ملغاة: السعر الحالي تحرك {abs(drift):.2f}×ATR {'عكس' if drift<0 else 'مع'} اتجاه الإشارة منذ إغلاق شمعة 2H ({'الشرط انكسر' if drift<0 else 'دخول متأخر'})")
    if SHOW_SIZING and opp and lv["lev"]<min(prm["lev"],SYS_LEV_MAX): warnings.append(f"الرافعة خُفّضت إلى {lv['lev']}x لأن الوقف واسع ({lv['stop_pct']}%)")
    if lv.get("mode")=="scalp" and a1 is None: warnings.append("شموع 1H غير متاحة؛ الوقف والأهداف مقدّرة من ATR 2H")
    if SHOW_SIZING: warnings.append(f"مخاطرة رأس المال عند الوقف ≈ {lv['cap_risk_pct']}% (هامش {lv['margin_pct']:g}% × {lv['lev']}x × وقف {lv['stop_pct']}%)")
    return {"side":side,"grade":grade,"score":score,"opportunity":opp,"reasons":reasons,"warnings":warnings,
            "factors":{"system":cfg["name"],"conds_met":nmet[side],"conds_total":len(conds[side]),"atr_rank":round(info["atr_rank"],3) if np.isfinite(info["atr_rank"]) else None,
                       "rvol_4h":round(info["rvol"],2) if np.isfinite(info["rvol"]) else None,
                       "long_met":nmet[1],"short_met":nmet[-1]},
            "conds":{s:[(n,bool(v)) for n,v in conds[s]] for s in (1,-1)},
            "atr":atr,"lv":lv,"forced":not opp,"strategy":f"Ryma {cfg['name']}","entry_ok":entry_ok,"entry_drift_atr":round(float(drift),2),
            "bar_t":int(d4["t"].iloc[-1]),"signal_close":info["close"],
            "confidence":None,"confidence_type":"not_calibrated",
            "setup":cfg["name"],"invalidation":"ضرب وقف الخسارة"}

def _ryma_ai_decision(sym, df, df_1h, df_15m, price, deriv, ai_context):
    """ONE decision engine for everything (live scan, radars, golden, spot): the SYS long/short systems."""
    prm0=sys_params()
    if prm0.get("mode") in ("trend","ladder") and np.isfinite(float(price)) and float(price)>0:
        return trend_decision(sym,(ai_context or {}).get("_df_1d"),float(price),prm0)
    d4=(ai_context or {}).get("_df_2h") or (ai_context or {}).get("_df_4h")
    if d4 is None or not np.isfinite(float(price)) or float(price)<=0: raise NoData(sym)
    return sys_decision(sym,d4,float(price),d1h=(ai_context or {}).get("_df_1h"))

def v10_levels(price,side,atr,atr_1h=None,params=None):
    """Backward-compatible name: now returns the SYS levels."""
    return sys_levels(price,side,atr,None)


def analyze(sym):
    """Live analysis = the SYS system evaluated on the last CLOSED 2H futures candle (exactly what /bt replays)."""
    tf=SYS_TF
    _minb=SYS_MIN_BARS_TREND if sys_params().get("mode") in ("trend","ladder") else SYS_MIN_BARS
    df_raw=get_candles(sym,tf,SYS_FETCH_BARS,ttl=180,min_bars=_minb)
    source=df_raw.attrs.get("source","unknown")
    def _futures_venue(src):
        if src in ("binance_fut","binance_usdm"): return "binance"
        if src.endswith("_linear_swap"): return src.split("_",1)[0]
        return None
    if df_raw.attrs.get("market_type")=="spot" or _futures_venue(source) is None:
        raise NoData(f"{sym}: Futures candles unavailable ({source}); signal withheld")
    degraded=_futures_venue(source)!="binance"
    now_ms=int(time.time()*1000)
    df_raw=df_raw[df_raw["t"]+TF_MS[tf]<=now_ms].reset_index(drop=True)
    if len(df_raw)<_minb: raise NoData(f"{sym}: شموع 2H غير كافية ({len(df_raw)}/{_minb})")
    bar_t=int(df_raw["t"].iloc[-1])
    if now_ms-(bar_t+TF_MS[tf])>2*TF_MS[tf]: raise NoData(f"{sym}: بيانات 2H قديمة (آخر شمعة مغلقة قبل أكثر من 4 ساعات)؛ لا إشارة")
    price=0.0
    try:
        pr,_src=live_price(sym,source)
        if pr and np.isfinite(pr) and pr>0: price=float(pr)
    except Exception as ex: log.debug("live price unavailable %s: %s",sym,ex)
    if price<=0: price=float(df_raw["close"].iloc[-1])
    df=add_indicators(df_raw,100)
    df_d=None
    try:
        daily_frame=get_candles(sym,"1d",260,ttl=300,min_bars=100,preferred_source=source)
        if _futures_venue(daily_frame.attrs.get("source","unknown"))==_futures_venue(source): df_d=daily_frame
    except Exception as ex: log.debug("daily Futures context unavailable %s: %s",sym,ex)
    try: deriv=derivatives_snapshot(sym)
    except Exception as ex:
        log.debug("derivatives unavailable %s: %s",sym,ex); deriv={}
    try: ai_context=adaptive_ai_context(sym,df_raw,df_raw,deriv,primary_df=df)
    except Exception as ex:
        log.warning("context partial for %s: %s",sym,ex); ai_context={"notes":["بيانات مشتقات/تدفق غير مكتملة"]}
    ai_context["_df_2h"]=df_raw
    ai_context["_df_4h"]=df_raw  # alias kept for older callers
    try:
        d1=get_candles(sym,"1h",200,ttl=120,min_bars=60,preferred_source=source)
        ai_context["_df_1h"]=d1[d1["t"]+TF_MS["1h"]<=now_ms].reset_index(drop=True)
    except Exception as ex: log.debug("1H ATR frame unavailable %s: %s",sym,ex)
    if sys_params().get("mode") in ("trend","ladder"):
        try:
            dd=get_candles(sym,"1d",320,ttl=300,min_bars=TREND_MIN_BARS)
            ai_context["_df_1d"]=dd[dd["t"]+TF_MS["1d"]<=now_ms].reset_index(drop=True)
        except Exception as ex: raise NoData(f"{sym}: شموع يومية غير متاحة ({str(ex)[:80]})")
    ai_context["timeframe_stack"]=["2h","1h"]
    ai_context["regime_1d"]=_ai_regime_from_df(df_d,"1d") if df_d is not None and len(df_d)>55 else None
    ai_context["regime_2h"]=_ai_regime_from_df(df_raw,"2h")
    ai_context["regime_4h"]=ai_context["regime_2h"]  # alias
    decision=_ryma_ai_decision(sym,df,df,df,price,deriv,ai_context)
    side=int(decision["side"]); grade=decision["grade"]; lv=decision["lv"]
    trend=detect_trend(df,len(df)-1); bias_d=daily_bias(add_indicators(df_d,100)) if df_d is not None and len(df_d)>100 else 0
    candle=detect_candle_pattern(df,len(df)-1)
    sr_high,sr_low=find_sr_levels(df); fibs=fib_levels(df)
    patterns=[]; seen=set()
    for pat_tf in ("1d","2h"):
        try:
            if pat_tf=="1d":
                if df_d is None: continue
                p_df=add_indicators(df_d,100)
            else: p_df=df
            for pat in detect_all_patterns(p_df,pat_tf):
                if pat.get("name") not in seen: seen.add(pat.get("name")); patterns.append(pat)
        except Exception as ex: log.debug("pattern context %s/%s: %s",sym,pat_tf,ex)
    warnings=list(decision.get("warnings") or [])
    if degraded: warnings.append("مصدر الشموع بديل؛ تحقق من تطابق السعر مع منصة تنفيذك.")
    if decision["factors"].get("trend"):
        try:
            vv=df_raw["volume"].astype(float); decision["factors"]["rvol_4h"]=round(float(vv.iloc[-1]/max(vv.iloc[-21:-1].mean(),1e-12)),2)
        except Exception: pass
    warnings.append("القرار من أنظمة Ryma المستقلة (LONG: L_vol_break / SHORT: S_keltner على 2H) وليس نموذج تعلّم آلي؛ احتمالات ML للمعلومات فقط.")
    opp=bool(decision.get("opportunity"))
    return dict(sym=sym,tf=tf,exec_tf=lv.get("exec_tf",SYS_TF),timeframe_stack=["2h","1h"],df=df,side=side,strategy=decision["strategy"],
      rank={"A":2,"B":1,"C":0}.get(grade,0),grade=grade,setup=decision.get("setup",decision["strategy"]),
      opportunity=opp,ok=int(decision["factors"].get("conds_met",0)),total=int(decision["factors"].get("conds_total",4)),wait=False,forced=not opp,wait_reasons=warnings,
      reasons=decision.get("reasons",[]),warnings=list(dict.fromkeys(warnings)),score=decision.get("score",0),
      confidence=None,confidence_type="not_calibrated",watch=None,trends={"1d":bias_d,"2h":0,"1h":0},
      lv=lv,price=price,degraded=degraded,source=source,entry_ok=bool(decision.get("entry_ok",True)),entry_drift_atr=decision.get("entry_drift_atr"),bar_t=int(decision.get("bar_t") or bar_t),bar_t_1h=bar_t,
      rsi=float(df.iloc[-1]["rsi"]) if pd.notna(df.iloc[-1]["rsi"]) else 50.0,
      macd=float(df.iloc[-1]["macd"]) if pd.notna(df.iloc[-1]["macd"]) else 0.0,
      candle=candle,trend=trend,trend_d=("down" if bias_d==-1 else ("up" if bias_d==1 else "range")),
      sr_high=sr_high[:3],sr_low=sr_low[:3],fibs=fibs,fut_score=0,fut_details=[],patterns=patterns,
      factor_scores=decision.get("factors",{}),sys_conds=decision.get("conds"),derivatives_status=deriv.get("source_status",{}),
      ai_context=ai_context,ai_model=RYMA_AI_MODEL,invalidation=decision.get("invalidation",""))


def get_analysis(sym,force=False):
    if len(_analysis_cache)>300: _analysis_cache.clear()
    hit=_analysis_cache.get(sym)
    if hit and not force and time.time()-hit[0]<45: return hit[1]
    res=analyze(sym); _analysis_cache[sym]=(time.time(),res); return res

def scan_sync(symbols,workers=SCAN_WORKERS):
    def one(s):
        try: return get_analysis(s)
        except Exception: return None
    with ThreadPoolExecutor(workers) as ex:
        return [r for r in ex.map(one,symbols) if r]

def _is_shadow(p): return bool(p.get("shadow")) or p.get("setup")=="RADAR"

def sys_cap_bars(tf=None,prm=None):
    ch=sys_cap_hours(prm)
    return 10**6 if ch<=0 else max(1,int(ch*3600000//TF_MS[SYS_TF]))

MAX_HOLD_BARS_BY_TF = {"15m":384, "30m":192, "1h":96, "2h":48, "4h":24, "1d":4}   # all = 96 hours

def max_hold_bars(tf, requested=None):
    """Holding cap in bars. 2H SYS trades follow the sys_params cap (96h default and hard maximum)."""
    if tf==SYS_TF:
        cap=sys_cap_bars()
    elif tf=="1h":
        ch=sys_cap_hours(); cap=10**6 if ch<=0 else max(1,int(ch))
    else:
        cap=int(MAX_HOLD_BARS_BY_TF.get(tf, 1))
    try: wanted=int(requested) if requested is not None else cap
    except (TypeError, ValueError): wanted=cap
    return max(1, min(cap, wanted))

def new_trade(sym,tf,side,lv,bar_t,grade,setup,size_pct=None,shadow=False,max_hold=None):
    created_ms=int(time.time()*1000)
    hold=max_hold_bars(tf,max_hold)
    ch=sys_cap_hours()
    if ch>0 and lv.get("mode")!="trend": hold=max(1,min(hold,int(ch*3600_000//TF_MS.get(tf,TF_MS["4h"]))))
    expiry_ms=created_ms+(min(hold*TF_MS.get(tf,TF_MS["4h"]),ch*3600_000) if ch>0 else 365*86400_000)
    if lv.get("mode")!="trend": expiry_ms=min(expiry_ms,created_ms+HARD_MAX_HOLD_HOURS*3600_000)
    if lv.get("mode")=="trend": hold=10**6; expiry_ms=created_ms+365*86400_000   # trend: no time cap, exit only by the trailing stop
    if lv.get("mode")=="dyn" and tf==SYS_TF:
        next_t=(created_ms//TF_MS[tf]+1)*TF_MS[tf]       # live: manage from the first bar that starts after the alert (the forming bar predates it)
    elif lv.get("mode")=="scalp" and tf=="1h":
        next_t=(created_ms//3600_000+1)*3600_000        # live: manage from the next 1H bar (the forming bar predates the alert)
    else: next_t=int(bar_t)+TF_MS[tf]
    return dict(id=f"{sym}-{tf}-{bar_t}"+("-S" if shadow else ""),coin=sym,tf=tf,side=side,grade=grade,setup=setup,
                entry=lv["entry"],sl=lv["sl"],original_sl=lv["sl"],risk=lv["risk"],shadow=bool(shadow),
                size_pct=SYS_MARGIN_PCT if size_pct is None else size_pct,tps=[dict(t) for t in lv["tps"]],state="open",
                system=lv.get("system","SYS"),nn=lv.get("nn"),mode=lv.get("mode","swing"),trail_atr=lv.get("trail_atr"),lev=lv.get("lev"),margin_pct=lv.get("margin_pct"),max_bars=hold,
                wait=0,fill=lv["entry"],ext=lv["entry"],last_mark=None,remaining=1.0,realized=0.0,
                bars=0,be=False,trail_on=False,mfe=0.0,mae=0.0,max_hold=hold,
                created=created_ms,opened=created_ms,expires_at=expiry_ms,
                closed=None,next_t=next_t,R=None,result=None)

def _tighten(side,cur,new): return max(cur,new) if side==1 else min(cur,new)

def trade_cost_r(p,funding=True):
    """Round-trip fee+slippage on entry and exit notional (+ optional funding estimate), in R. Live and /bt identical."""
    fill=float(p.get("fill") or p.get("entry") or 0.0); risk=float(p.get("risk") or 0.0)
    if fill<=0 or risk<=0: return 0.0
    exit_px=float(p.get("exit_px") or fill)       # weighted average exit price of the whole position (partial targets included)
    hours=max(0,int(p.get("bars",0)))*TF_MS.get(p.get("tf"),TF_MS["4h"])/3_600_000
    cost=(fill+exit_px)*(REAL_FEE+REAL_SLIP)
    if funding: cost+=FUNDING_8H*hours/8.0*fill
    return cost/risk

def _finish(p,ev,kind):
    if not p.get("exit_px") and p.get("exit_w"): p["exit_px"]=float(p["exit_w"])
    p["remaining"],p["state"],p["result"]=0.0,"closed",kind
    p["closed"]=int(time.time()*1000)
    p["R_nofund"]=round(p["realized"]-trade_cost_r(p,funding=False),4)
    p["R"]=round(p["realized"]-trade_cost_r(p),3); ev.append(dict(kind="DONE")); return ev

def close_at(p,price,kind,ev=None):
    ev=[] if ev is None else ev
    p["exit_px"]=float(p.get("exit_w",0.0))+float(p["remaining"])*float(price)
    p["realized"]+=p["remaining"]*p["side"]*(price-p["fill"])/p["risk"]
    ev.append(dict(kind=kind,px=price)); return _finish(p,ev,kind)

def _scalp_step(p,o,h,l,c,ev):
    """Scalp management: stop first (conservative, gap fills at the open) -> targets in order -> BE after TP1 -> time cap.
    If TP1 moves the stop and that new stop is inside the same candle, assume target first then stop (pessimistic)."""
    s=p["side"]; fill,risk=p["fill"],p["risk"]
    if (s==1 and l<=p["sl"]) or (s==-1 and h>=p["sl"]):
        stop_px=min(o,p["sl"]) if s==1 else max(o,p["sl"])
        return close_at(p,stop_px,"BE" if p["be"] else "SL",ev)
    for j,tp in enumerate(p["tps"]):
        if tp["hit"]: continue
        if not ((s==1 and h>=tp["px"]) or (s==-1 and l<=tp["px"])): break
        tp["hit"]=True
        p["realized"]+=tp["frac"]*s*(tp["px"]-fill)/risk
        p["exit_w"]=float(p.get("exit_w",0.0))+tp["frac"]*tp["px"]
        p["remaining"]-=tp["frac"]
        ev.append(dict(kind="TP",j=j+1,px=tp["px"],pct=tp["pct"]))
    if p["remaining"]<=1e-9: return _finish(p,ev,"TP")
    if p["tps"][0]["hit"] and not p["be"]:
        p["sl"]=_tighten(s,p["sl"],fill+s*SCALP_BE_R*risk); p["be"]=True
        ev.append(dict(kind="BE_MOVED",px=p["sl"]))
        if (s==1 and l<=p["sl"]) or (s==-1 and h>=p["sl"]): return close_at(p,float(p["sl"]),"BE",ev)
    if p["bars"]>=int(p.get("max_bars") or max_hold_bars(p.get("tf"),p.get("max_hold"))): return close_at(p,c,"TIME",ev)
    return ev

def _dyn_step(p,o,h,l,c,atr,ev):
    """RC8 dynamic management (live tracker AND /bt use exactly this).
    1) stop first (a gap through the stop fills at the open; TP and SL inside one candle = stop wins)
    2) targets in order, each closes its share (30/25/25/20%)
    3) after TP1: stop -> entry+0.05R (checked against the same candle, pessimistic)
    4) after TP2: the rest trails the extreme by 2.5 ATR (the stop only ever tightens; it is applied from the NEXT bar)
    5) 96h time cap closes the remainder at the bar close."""
    s=p["side"]; fill,risk=p["fill"],p["risk"]
    if (s==1 and l<=p["sl"]) or (s==-1 and h>=p["sl"]):
        stop_px=min(o,p["sl"]) if s==1 else max(o,p["sl"])
        return close_at(p,stop_px,"TRAIL" if p["trail_on"] else ("BE" if p["be"] else "SL"),ev)
    p["ext"]=max(p["ext"],h) if s==1 else min(p["ext"],l)
    for j,tp in enumerate(p["tps"]):
        if tp["hit"]: continue
        if not ((s==1 and h>=tp["px"]) or (s==-1 and l<=tp["px"])): break
        tp["hit"]=True
        p["realized"]+=tp["frac"]*s*(tp["px"]-fill)/risk
        p["exit_w"]=float(p.get("exit_w",0.0))+tp["frac"]*tp["px"]
        p["remaining"]-=tp["frac"]
        ev.append(dict(kind="TP",j=j+1,px=tp["px"],pct=tp["pct"]))
    if p["remaining"]<=1e-9: return _finish(p,ev,"TP")
    if p["tps"][0]["hit"] and not p["be"]:
        p["sl"]=_tighten(s,p["sl"],fill+s*DYN_BE_R*risk); p["be"]=True
        ev.append(dict(kind="BE_MOVED",px=p["sl"]))
        if (s==1 and l<=p["sl"]) or (s==-1 and h>=p["sl"]): return close_at(p,float(p["sl"]),"BE",ev)
    ta=p.get("trail_atr")
    if len(p["tps"])>1 and p["tps"][1]["hit"] and ta and atr and atr>0:
        new=p["ext"]-s*float(ta)*atr
        if (s==1 and new>p["sl"]) or (s==-1 and new<p["sl"]): p["sl"]=new; p["trail_on"]=True
    if p["bars"]>=int(p.get("max_bars") or max_hold_bars(p.get("tf"),p.get("max_hold"))): return close_at(p,c,"TIME",ev)
    return ev

def _trend_step(p,o,h,l,c,ev,mid):
    """Daily trend management (identical in live tracker and /bt): ratchet the stop to the channel mid-point, then exit at the
    daily CLOSE if it is below the stop. No intrabar stop, no time cap, reference levels are information only."""
    p["ext"]=max(p["ext"],h)
    for j,tp in enumerate(p["tps"]):
        if not tp.get("hit") and h>=tp["px"]:
            tp["hit"]=True; ev.append(dict(kind="TP",j=j+1,px=tp["px"],pct=tp["pct"],info=True))   # level touched (info): the trade stays open
    if mid is not None and np.isfinite(mid) and mid>p["sl"]:
        p["sl"]=float(mid)
        if p["sl"]>p["original_sl"]: p["trail_on"]=True
    if c<p["sl"]: return close_at(p,float(c),"TRAIL" if p["trail_on"] else "SL",ev)
    return ev

def trade_step(p,o,h,l,c,atr,mid=None):
    """One closed bar of SYS trade management (live tracker AND /bt use exactly this).
    Order: stop first (gap -> fills at open) -> trailing update from the bar's extreme using the bar's ATR -> time cap at close.
    Reference levels (REF) are informational only: they never close or change the trade."""
    ev,s=[],p["side"]
    if p["state"] not in ("pending","open"): return ev
    p["bars"]+=1; fill,risk=p["fill"],p["risk"]
    p["last_mark"]=float(c)
    fav,adv=(h,l) if s==1 else (l,h)
    p["mfe"]=max(p["mfe"],s*(fav-fill)/risk); p["mae"]=max(p["mae"],s*(fill-adv)/risk)
    if p.get("mode")=="scalp": return _scalp_step(p,o,h,l,c,ev)
    if p.get("mode")=="dyn": return _dyn_step(p,o,h,l,c,atr,ev)
    if p.get("mode")=="trend": return _trend_step(p,o,h,l,c,ev,mid)
    if (s==1 and l<=p["sl"]) or (s==-1 and h>=p["sl"]):
        kind="TRAIL" if p["trail_on"] else "SL"
        stop_px=min(o,p["sl"]) if s==1 else max(o,p["sl"])      # a gap through the stop fills at the open
        return close_at(p,stop_px,kind,ev)
    p["ext"]=max(p["ext"],h) if s==1 else min(p["ext"],l)
    for j,tp in enumerate(p["tps"],1):
        if not tp.get("hit") and ((s==1 and h>=tp["px"]) or (s==-1 and l<=tp["px"])):
            tp["hit"]=True
            ev.append(dict(kind="TP",j=j,px=tp["px"],pct=tp.get("pct",0),info=True))
    ta=p.get("trail_atr")
    if ta and atr and atr>0:
        new=p["ext"]-s*float(ta)*atr
        if (s==1 and new>p["sl"]) or (s==-1 and new<p["sl"]):
            p["sl"]=new
            if (s==1 and new>p["original_sl"]) or (s==-1 and new<p["original_sl"]): p["trail_on"]=True
    if p["bars"]>=int(p.get("max_bars") or max_hold_bars(p.get("tf"),p.get("max_hold"))): return close_at(p,c,"TIME",ev)
    return ev


def fmt(x):
    x=float(x)
    if x>=1000: return f"{x:,.2f}"
    if x>=1: return f"{x:.4f}".rstrip("0").rstrip(".")
    if x>=0.01: return f"{x:.5f}"
    return f"{x:.8f}"

def smart_cleanup_trades():
    now_ms=int(time.time()*1000); act=active_signals()
    fill_ratio=len(act)/MAX_OPEN if MAX_OPEN>0 else 0
    closed_profit=closed_age=closed_forced=0
    archived=[]
    with store.lock:
        for p in list(store.data["signals"]):
            if p.get("state") not in ("pending","open"): continue
            # Expired trades must be settled by check_signals_sync at a current/last-known mark,
            # not archived here using stale partial realized P/L after a restart.
            if now_ms>=_trade_expiry_ms(p,now_ms):
                continue
            if p.get("mode")=="trend": continue        # trend trades are never closed by age / profit-take; only the trailing stop exits
            age_days=(now_ms-p.get("created",now_ms))/(DAY*1000)
            cur_r=float(p.get("realized",0.0) or 0.0)
            fill=float(p.get("fill") or p.get("entry") or 0.0)
            risk=float(p.get("risk") or 0.0)
            net_r=cur_r-(trade_cost_r(p) if fill>0 and risk>0 else 0.0)
            reason=None
            if age_days>SMART_MAX_AGE_DAYS:
                reason="AGE_CLOSE"; closed_age+=1
            elif age_days>SMART_PROFIT_DAYS and cur_r>2.0:
                reason="PROFIT_TAKE"; closed_profit+=1
            elif fill_ratio>SMART_FILL_TRIGGER and age_days>SMART_FORCE_DAYS and cur_r<0:
                reason="SMART_EXIT"; closed_forced+=1
            if reason:
                p["state"]="closed"; p["result"]=reason
                p["R"]=round(net_r,3); p["closed"]=now_ms
                archived.append(dict(p))
        if archived: store.save("signals")
    # Route every forced close through the same archive path as normal SL/TP exits.
    for p in archived:
        try: _archive(p)
        except Exception as ex: log.warning("cleanup archive failed %s: %s",p.get("id"),ex)
    return len(archived)

def _trade_expiry_ms(p, now_ms=None):
    now_ms=int(now_ms or time.time()*1000)
    tf=p.get("tf",SYS_TF)
    hold=max_hold_bars(tf,p.get("max_hold"))
    created=int(p.get("created") or p.get("opened") or now_ms)
    ch=sys_cap_hours()
    if p.get("system") and p.get("max_bars"):
        mb=int(p["max_bars"]); expiry=created+(365*86400_000 if mb>=10**6 else min(mb*TF_MS.get(tf,TF_MS["4h"]),HARD_MAX_HOLD_HOURS*3600_000))   # old trend plans (no cap) are left alone; everything else <= 96h
        if p.get("expires_at")!=expiry: p["expires_at"]=expiry; store.save("signals")
        return expiry
    if tf==SYS_TF and ch<=0:
        expiry=created+365*86400_000
    else:
        hard=created+(ch if ch>0 else MAX_HOLD_HOURS)*3600_000
        expiry=min(created+hold*TF_MS.get(tf,TF_MS["4h"]),hard)
        if tf==SYS_TF and p.get("expires_at"): expiry=min(expiry,int(p["expires_at"])) if ch>0 else expiry
    if p.get("expires_at")!=expiry or p.get("max_hold")!=hold:
        p["expires_at"]=expiry; p["max_hold"]=hold
        store.save("signals")
    return expiry

def _dyn_live_tick(p, price, atr=None):
    """Live-only SYS dynamic trade tick. One target maximum per poll so crossed targets
    are never emitted together from a single 4H candle. Backtest trade_step is unchanged.
    Price is the latest Futures quote; target time is therefore the first poll that observes it.
    """
    ev=[]
    if p.get("state") not in ("pending", "open") or price is None or float(price) <= 0:
        return ev
    price=float(price); side=int(p["side"]); fill=float(p["fill"]); risk=float(p["risk"])
    if risk <= 0: return ev
    p["last_mark"]=price
    p["mfe"]=max(float(p.get("mfe",0.0)), side*(price-fill)/risk)
    p["mae"]=max(float(p.get("mae",0.0)), side*(fill-price)/risk)
    # Stop has priority over a target when both conditions could have occurred between polls.
    stop_hit=(side==1 and price<=float(p["sl"])) or (side==-1 and price>=float(p["sl"]))
    if stop_hit:
        kind="TRAIL" if p.get("trail_on") else ("BE" if p.get("be") else "SL")
        close_at(p, price, kind, ev)
        return ev

    p["ext"]=max(float(p.get("ext",fill)),price) if side==1 else min(float(p.get("ext",fill)),price)
    tps=p.get("tps") or []
    # Strictly process only the first outstanding target on this polling pass.
    next_tp=next(((j,tp) for j,tp in enumerate(tps,1) if not tp.get("hit")),None)
    if next_tp:
        j,tp=next_tp; target=float(tp["px"])
        reached=(price>=target) if side==1 else (price<=target)
        if reached:
            tp["hit"]=True
            frac=float(tp.get("frac",0.0))
            p["realized"]+=frac*side*(target-fill)/risk
            p["exit_w"]=float(p.get("exit_w",0.0))+frac*target
            p["remaining"]=max(0.0,float(p.get("remaining",1.0))-frac)
            ev.append(dict(kind="TP",j=j,px=target,pct=tp.get("pct",0.0)))
            if p["remaining"]<=1e-9:
                _finish(p,ev,"TP")
                return ev
            if j==1 and not p.get("be"):
                p["sl"]=_tighten(side,float(p["sl"]),fill+side*DYN_BE_R*risk)
                p["be"]=True
                ev.append(dict(kind="BE_MOVED",px=p["sl"]))
                if (side==1 and price<=p["sl"]) or (side==-1 and price>=p["sl"]):
                    close_at(p,price,"BE",ev)
                    return ev

    # After TP2, keep ratcheting the trailing stop using the latest closed 4H ATR.
    if len(tps)>1 and tps[1].get("hit") and p.get("trail_atr") and atr and float(atr)>0:
        new=float(p["ext"])-side*float(p["trail_atr"])*float(atr)
        if (side==1 and new>float(p["sl"])) or (side==-1 and new<float(p["sl"])):
            p["sl"]=new; p["trail_on"]=True
    # Keep elapsed 4H-bar count meaningful while live management is quote-driven.
    tf_ms=TF_MS.get(p.get("tf",SYS_TF),TF_MS[SYS_TF])
    created=int(p.get("created") or p.get("opened") or int(time.time()*1000))
    p["bars"]=max(int(p.get("bars",0)),max(0,int((time.time()*1000-created)//tf_ms)))
    return ev


def check_signals_sync():
    notes=[]; by={}
    for p in active_signals(include_shadow=True):
        source=normalize_futures_source(p.get("source","binance_fut"))
        by.setdefault((p["coin"],p["tf"],source),[]).append(p)
    for (coin,tf,source),plist in by.items():
        remaining=[]
        # Expire by UTC wall clock before attempting candle catch-up or holding a store lock over HTTP.
        for p in list(plist):
            try:
                now_ms=int(time.time()*1000)
                with store.lock:
                    if p.get("state") not in ("pending","open"): continue
                    expiry_ms=_trade_expiry_ms(p,now_ms)
                    if p.get("source")!=source: p["source"]=source; store.save("signals")
                    expired=now_ms>=expiry_ms
                if not expired:
                    remaining.append(p)
                    continue
                mark,mark_source=live_price(coin,source)
                if mark and mark_source and mark_source != source:
                    source=normalize_futures_source(mark_source)
                    with store.lock:
                        if p.get("state") in ("pending","open"):
                            p["source"]=source
                            store.save("signals")
                if not mark:
                    mark=float(p.get("last_mark") or p.get("fill") or p.get("entry") or 0.0)
                    mark_source="last_known_mark" if p.get("last_mark") else "entry_fallback"
                if mark<=0:
                    log.error("Cannot expire %s: no usable mark price",p.get("id"))
                    continue
                with store.lock:
                    if p.get("state") not in ("pending","open"): continue
                    p["bars"]=max(int(p.get("bars",0)),max_hold_bars(tf,p.get("max_hold")))
                    p["expiry_price_source"]=mark_source
                    close_at(p,float(mark),"TIME",[])
                    store.save("signals")
                    notes.append((coin,tf,p["side"],{"kind":"TIME","px":float(mark),"expiry":True},p.get("R"),p["id"]))
                if p.get("state")=="closed": _archive(p)
            except Exception:
                log.exception("signal expiry failed for %s %s",coin,tf)
        if not remaining:
            continue
        try:
            raw=get_candles(coin,tf,450,min_bars=60,preferred_source=source)
            actual_source=normalize_futures_source(raw.attrs.get("source",source))
            d=add_indicators(raw,100)
            if actual_source != source:
                log.warning("Tracked trade Futures failover %s %s: %s -> %s",coin,tf,source,actual_source)
                with store.lock:
                    for p in remaining:
                        if p.get("state") in ("pending","open"): p["source"]=actual_source
                    store.save("signals")
        except Exception:
            log.exception("signal candles unavailable for %s %s",coin,tf)
            continue
        for p in remaining:
            try:
                with store.lock:
                    if p.get("state") not in ("pending","open"): continue
                    # Re-check the deadline after candle retrieval.
                    if int(time.time()*1000)>=_trade_expiry_ms(p):
                        continue
                    # RC8.7 fix: SYS dynamic trades are monitored from live Futures quotes,
                    # not replayed from 4H OHLC candles. A 4H candle can contain TP1..TP4,
                    # but OHLC cannot tell us when each level was touched; replaying it
                    # caused all result messages to be sent in the same tracker minute.
                    if p.get("mode")=="dyn":
                        mark,mark_source=live_price(coin,source)
                        if mark and mark_source:
                            p["source"]=normalize_futures_source(mark_source)
                            atr_now=float(d["atr"].iloc[-1]) if len(d) and pd.notna(d["atr"].iloc[-1]) else None
                            ev=_dyn_live_tick(p,float(mark),atr_now)
                            for event in ev:
                                if event["kind"] in ("TP","SL","BE","TRAIL","TIME"):
                                    notes.append((coin,tf,p["side"],event,p.get("R"),p["id"],copy.deepcopy(p)))
                            if p.get("state")=="closed":
                                _archive(p)
                        store.save("signals")
                        continue
                    rows=d[d["t"]>=p["next_t"]]
                    midmap=None
                    if p.get("mode")=="trend":
                        rows=rows[rows["t"]+TF_MS[tf]<=int(time.time()*1000)]          # closed daily bars only
                        nn_=int(p.get("nn") or 20)
                        midmap=dict(zip(d["t"].tolist(),(((d["high"].rolling(nn_).max()+d["low"].rolling(nn_).min())/2)).tolist()))
                    for row in rows.itertuples():
                        if p.get("state") not in ("pending","open"): break
                        ev=trade_step(p,row.open,row.high,row.low,row.close,row.atr,mid=(midmap.get(row.t) if midmap else None))
                        p["next_t"]=int(row.t)+TF_MS[tf]
                        visible_events=[e for e in ev if e["kind"]!="DONE"]
                        for event_index,event in enumerate(visible_events):
                            event_trade=copy.deepcopy(p)
                            if event.get("kind")=="TP":
                                reached=int(event.get("j") or 0)
                                for tp_index,tp in enumerate(event_trade.get("tps") or [],1):
                                    tp["hit"] = bool(tp_index <= reached)
                                # Intermediate target updates must never look like a completed trade.
                                if event_index < len(visible_events)-1 or p.get("state")!="closed":
                                    event_trade["state"]="open"; event_trade["result"]=None
                            notes.append((coin,tf,p["side"],event,p.get("R"),p["id"],event_trade))
                        if p["state"] in ("closed","expired"): break
                    store.save("signals")
                if p.get("state")=="closed": _archive(p)
            except Exception:
                log.exception("signal tracker failed for %s %s",coin,tf)
    return notes

def _archive(p):
    with store.lock:
        store.data["history"].append(dict(
            coin=p["coin"],tf=p["tf"],side=p["side"],grade=p["grade"],setup=p["setup"],
            source=p.get("source","binance_fut"),R=p["R"],result=p["result"],opened=p["opened"],closed=p["closed"],
            bars=p["bars"],tps=sum(1 for t in p["tps"] if t["hit"]),
            mfe=round(p["mfe"],2),mae=round(p["mae"],2),fill=p.get("fill"),sl=p.get("sl"),
            tps_list=[dict(t) for t in p["tps"]],realized=p.get("realized",0.0),shadow=_is_shadow(p),tier=p.get("tier","both"),trigger=p.get("trigger","Ryma"),
            system=p.get("system"),mode=p.get("mode"),R_nofund=p.get("R_nofund"),risk_pct=round(100*p["risk"]/p["fill"],3) if p.get("fill") else None,
            lev=p.get("lev"),sl0=p.get("original_sl"),exit_px=p.get("exit_px")))
        del store.data["history"][:-1500]
        cutoff=time.time()*1000-3*DAY*1000
        store.data["signals"]=[q for q in store.data["signals"]
                               if q.get("state","open") in ("pending","open") or
                                  (q.get("closed") or q.get("created",0))>cutoff]
        store.save("signals","history")


def grade_history_stats(grade=None, limit=500):
    """نسبة نجاح تاريخية من سجل الصفقات المغلقة (للأدمن/الشفافية)."""
    try:
        with store.lock:
            h = [x for x in (store.data.get("history") or []) if not x.get("shadow") and x.get("setup")!="RADAR"][-limit:]
        if grade:
            h = [x for x in h if x.get("grade") == grade]
        if not h:
            return None
        wins = sum(1 for x in h if float(x.get("R") or 0) > 0)
        n = len(h)
        rate = 100.0 * wins / n if n else 0.0
        return dict(n=n, wins=wins, rate=round(rate, 1), grade=grade)
    except Exception:
        return None


def format_trade_card(p,event_kind=None,event_data=None,tier="vip"):
    side=p.get("side",1); side_lbl="LONG" if side==1 else "SHORT"
    coin=p.get("coin") or p.get("sym") or "?"
    limit=FREE_TP_COUNT if tier=="free" else VIP_TP_COUNT
    tps=(p.get("tps") or [])[:limit]
    lines=[f"{'🟢' if side==1 else '🔴'} <b>{coin}/USDT · {side_lbl}</b>",
           f"➡️ Entry: <code>{fmt(p.get('fill') or p.get('entry') or 0)}</code>"]
    for i,tp in enumerate(tps,1):
        lines.append(f"🎯 Target {i}: <code>{fmt(tp.get('px',0))}</code>{' ✅' if tp.get('hit') else ''}")
    lines.append(f"🛑 Stop Loss: <code>{fmt(p.get('sl',0))}</code>")
    if event_kind=="TP": lines.append(f"📌 تحديث: تحقق الهدف {int((event_data or {}).get('j') or 0)}")
    elif event_kind=="SL": lines.append("📌 تحديث: تم الوصول إلى وقف الخسارة")
    if p.get("state")=="closed":
        labels={"TP":"✅ اكتملت الأهداف","SL":"🛑 تحقق وقف الخسارة","BE":"🔒 إغلاق عند التعادل",
                "TRAIL":"🔁 إغلاق بالوقف المتحرك","TIME":"⏱ انتهاء مدة الصفقة",
                "PROFIT_TAKE":"✅ إغلاق على ربح","SMART_EXIT":"🧹 إغلاق ذكي","AGE_CLOSE":"⏱ انتهاء مدة الصفقة"}
        lines.append(labels.get(p.get("result"),"🏁 انتهت الصفقة"))
    return "\n".join(lines)

def event_text(coin,tf,side,e,R,tier="free",trade=None):
    """Full refreshed trade card after each target/stop event."""
    if trade is None: return None
    return format_trade_card(trade,event_kind=e.get("kind"),event_data=e,tier=tier)

def _build_daily_lists(force_side=None):
    """يبني دائماً حتى 2 LONG و 2 SHORT قدر الإمكان (A+/A/B أولاً ثم C كاحتياطي)."""
    gainers, losers = get_top_movers(force=True)
    all_movers = gainers + losers
    top_syms = [x["symbol"] for x in all_movers[:40]]
    if len(top_syms) < 20:
        top_syms.extend(top_symbols(30))
    # أضف أقوى الرابحين/الخاسرين صراحةً لضمان توازن الاتجاه
    top_syms = list(dict.fromkeys(
        [x["symbol"] for x in gainers[:15]] +
        [x["symbol"] for x in losers[:15]] +
        top_syms + top_symbols(40)
    ))
    results = scan_sync(top_syms[:50])
    longs, shorts = [], []

    def _add(pool, r, mv):
        if any(x["res"]["sym"] == r["sym"] for x in pool):
            return
        pool.append(dict(res=r, change=mv.get("change", 0), volume=mv.get("volume", 0)))

    # مرور 1: درجات جيدة
    for r in sorted(results, key=lambda x: -{"A+":3,"A":2,"B":1,"C":0}.get(x.get("grade"), -1)):
        if r.get("grade") not in ("A+", "A", "B"):
            continue
        if r["sym"] in EXCLUDE_TICKERS:
            continue
        mv = next((x for x in all_movers if x["symbol"] == r["sym"]), {"change": 0, "volume": 0})
        if r["side"] == 1 and len(longs) < 2:
            _add(longs, r, mv)
        elif r["side"] == -1 and len(shorts) < 2:
            _add(shorts, r, mv)

    # مرور 2: أي درجة (بما فيها C) لملء الناقص
    if len(longs) < 2 or len(shorts) < 2:
        for r in results:
            if r["sym"] in EXCLUDE_TICKERS:
                continue
            mv = next((x for x in all_movers if x["symbol"] == r["sym"]), {"change": 0, "volume": 0})
            if r["side"] == 1 and len(longs) < 2:
                _add(longs, r, mv)
            elif r["side"] == -1 and len(shorts) < 2:
                _add(shorts, r, mv)

    # مرور 3: من أقوى الرابحين/الخاسرين مع قبول أي اتجاه محلل
    if len(longs) < 2:
        for g in gainers:
            if len(longs) >= 2: break
            if g["symbol"] in EXCLUDE_TICKERS: continue
            if any(x["res"]["sym"] == g["symbol"] for x in longs + shorts): continue
            try:
                r = get_analysis(g["symbol"], force=True)
                if not r or not r.get("lv"): continue
                if r.get("wait") or r.get("side") != 1: continue
                _add(longs, r, g)
            except Exception:
                continue
    if len(shorts) < 2:
        for g in losers:
            if len(shorts) >= 2: break
            if g["symbol"] in EXCLUDE_TICKERS: continue
            if any(x["res"]["sym"] == g["symbol"] for x in longs + shorts): continue
            try:
                r = get_analysis(g["symbol"], force=True)
                if not r or not r.get("lv"): continue
                if r.get("wait") or r.get("side") != -1: continue
                _add(shorts, r, g)
            except Exception:
                continue
    return longs[:2], shorts[:2]

def _format_daily_card(res,side_label,change,volume):
    lv=res["lv"]; decision="🟢 شراء" if res["side"]==1 else "🔴 بيع"
    cl=coin_link(res['sym'],res.get("source","binance_fut"))
    lines=[side_label,"",
           f"📌 <a href='{cl}'>#{res['sym']}/USDT</a> 👆 اضغط هنا",
           f"📡 {display_source(res.get('source','binance_fut'))}",
           f"➡️ Entry: {fmt(lv['entry'])}"]
    for i,tp in enumerate(lv["tps"][:DAILY_TP_COUNT],1): lines.append(f"🎯 Target {i}: {fmt(tp['px'])}")
    lines+=[f"🛑 Stop loss: {fmt(lv['sl'])}"]+[x.replace("<code>","").replace("</code>","") for x in sys_info_lines(lv)]+[""]
    pats=res.get("patterns",[])
    if pats:
        pat_names=" | ".join(
            f"{p['name']}{'[' + p.get('tf','').upper() + ']' if p.get('tf') else ''} {'🟢' if p['bias']=='bullish' else ('🔴' if p['bias']=='bearish' else '⚪')}"
            for p in pats[:2])
        lines.append(f"🕯 النموذج: {pat_names}"); lines.append("")
    lines+=[f"🎯 <b>القرار المتوقع: {decision}</b>",
            f"📊 {'🔺' if change >= 0 else '🔻'} {change:+.1f}% | 💰 ${volume/1_000_000:.1f}M"]
    return "\n".join(lines)


def golden_score(sym,debug=False,relaxed=False):
    """Golden = a CONFIRMED SYS opportunity. Strict: grade A. Relaxed: grade B. Unconfirmed (C) is never golden."""
    try:
        res=get_analysis(sym)
        if not res or not res.get("lv") or not res.get("opportunity") or not _publishable(res): return None
        grade=res.get("grade","C")
        if grade not in ("A+","A") and not (relaxed and grade=="B"): return None
        if int(res.get("side",1))<0:
            rv=float(((res.get("factor_scores") or {}).get("rvol_4h")) or 0.0)
            if rv<SYS_RVOL_MIN: return None   # SHORT needs volume confirmation, same standard as LONG
        rank={"A+":4,"A":3,"B":2,"C":1}.get(grade,0)
        return dict(sym=sym,side=res["side"],score=rank*100+float(res.get("score",0)),
          reasons=list(res.get("reasons",[]))+list(res.get("warnings",[])),price=res["price"],
          atr=res["lv"].get("atr"),sl=res["lv"]["sl"],tps=[x["px"] for x in res["lv"]["tps"]],
          risk=res["lv"]["risk"],sys_lines=sys_info_lines(res["lv"]),trend_1d=res.get("trend_d"),trend_4h=res.get("trend"),
          change_7d=0,rsi=res.get("rsi"),rvol=None,source=res.get("source"),patterns=res.get("patterns",[]),grade=grade)
    except Exception as ex:
        if debug: return dict(sym=sym,score=0,reasons=[str(ex)[:160]])
        return None

def _run_golden_scan(syms,max_results,progress_cb,relaxed=False):
    results=[]; total=len(syms)
    def scan_one(sym):
        try:
            time.sleep(0.05)
            return golden_score(sym,debug=False,relaxed=relaxed)
        except Exception: return None
    processed=0
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as executor:
        futures={executor.submit(scan_one,s):s for s in syms}
        for future in concurrent.futures.as_completed(futures):
            processed+=1
            res=future.result()
            if res: results.append(res)
            if progress_cb and processed%50==0:
                try: progress_cb(processed,total,len(results))
                except Exception as _ex: log.debug('ignored: %s', _ex)
    results.sort(key=lambda x:-x["score"])
    return results[:max_results]

def golden_scan(max_results=2,progress_cb=None):
    try:
        rows=all_futures_ticker_rows()
        if rows:
            rows_sorted=sorted(rows,key=lambda x:-x["volume"])
            syms=[x["symbol"] for x in rows_sorted if x["volume"]>=MIN_SIGNAL_VOL_USDT and x["symbol"] not in EXCLUDE_TICKERS][:150]
        else: syms=top_symbols(600,binance_only=True)
    except Exception: syms=top_symbols(600,binance_only=True)
    if not syms: return []
    results=_run_golden_scan(syms,max_results,progress_cb,relaxed=False)
    if not results:
        log.info("golden_scan: no strict results, trying relaxed mode on top 200")
        results=_run_golden_scan(syms[:150],max_results,progress_cb,relaxed=True)
    return results

def format_golden_post(g,tier="vip"):
    side_word="🟢 شراء (LONG)" if g["side"]==1 else "🔴 بيع (SHORT)"
    decision="🟢 شراء" if g["side"]==1 else "🔴 بيع"
    cl=coin_link(g['sym'],g.get("source","binance_fut"))
    lines=["🏆✨ <b>الفرصة الذهبية</b> ✨🏆","━━━━━━━━━━━━━━━━━━━━━",
        f"📌 <a href='{cl}'>#{g['sym']}/USDT</a> 👆 اضغط هنا",
        f"📡 المصدر: <b>{display_source(g.get('source','binance_fut'))}</b>",
        f"🏆 التقييم: <b>{g['score']} نقطة</b>","━━━━━━━━━━━━━━━━━━━━━","",
        f"🎯 الاتجاه: <b>{side_word}</b>",
        f"💵 الدخول: <code>{fmt(g['price'])}</code>",
        f"🛑 وقف الخسارة: <code>{fmt(g['sl'])}</code>","",
        "🎯 <b>الأهداف:</b>"]
    for i,tp in enumerate(g["tps"][:4],1):
        lines.append(f"🎯 هدف {i}: <code>{fmt(tp)}</code>")
    lines+=g.get("sys_lines") or []
    lines+=["","━━━━━━━━━━━━━━━━━━━━━",f"🎯 <b>القرار المتوقع: {decision}</b>",
            "","🔍 <b>لماذا الفرصة الذهبية؟</b>"]
    for r in g["reasons"][:8]: lines.append(f"  • {r}")
    if g.get("patterns"):
        lines.append(""); lines.append("🕯 <b>النماذج الفنية:</b>")
        for p in g["patterns"][:3]:
            emoji="🟢" if p["bias"]=="bullish" else ("🔴" if p["bias"]=="bearish" else "⚪")
            tf_lbl=f" [{p.get('tf','').upper()}]" if p.get('tf') else ""
            lines.append(f"  {emoji} {p['name']}{tf_lbl}")
    lines+=["","━━━━━━━━━━━━━━━━━━━━━",RISK_WARNING_AR,f"👤 {BRAND}"]
    return "\n".join(lines)

def build_whale_tweet(sym,side,notional,price):
    side_emoji="🟢 شراء" if side=="buy" else "🔴 بيع"
    name,ref=referral_for("binance_fut")
    text=(f"📢 صفقة كبيرة مرصودة على Binance\n\n"
          f"💰 صفقة {side_emoji} ضخمة على #{sym}/USDT\n"
          f"💵 بقيمة: ${notional:,.0f}\n📊 السعر: {fmt(price)}\n\n"
          f"⚡️ الصفقات الكبيرة قد تؤثر على السعر\n"
          f"🔗 للتداول على المنصة:\n{ref}\n\n👤 Ryma Crypto")
    share_url=f"https://twitter.com/intent/tweet?text={urllib.parse.quote(text)}"
    return text,share_url

def build_social_text(res,platform="binance"):
    side=res["side"]; lv=res["lv"]; sym=res["sym"]
    side_word="LONG 🟢" if side==1 else "SHORT 🔴"
    meta=PLATFORM_META.get(platform,PLATFORM_META["binance"])
    emoji=meta["emoji"]; trade_link=coin_link(sym,"binance_fut")
    tag=meta.get("tags","#Binance")
    hashtags=f"#{sym}USDT {tag} #CryptoTrading"
    return (f"{emoji} {sym}/USDT — {side_word}\n\n"
            f"💵 Entry: {fmt(lv['entry'])}\n"
            + "".join(f"🎯 TP{i}: {fmt(tp['px'])}\n" for i,tp in enumerate(lv["tps"][:4],1)) +
            f"🛑 SL: {fmt(lv['sl'])}\n"
            f"⚙️ {lv['lev']}x · margin {lv['margin_pct']:g}%\n\n"
            f"👉 {trade_link}\n\n"
            f"{hashtags}")

def build_copy_post(res):
    side,lv,sym=res["side"],res["lv"],res["sym"]
    side_word="LONG" if side==1 else "SHORT"
    dot="🔵" if side==1 else "🔴"
    lines=[f"{dot} {sym}/USDT {side_word}","",f"{dot} Entry: {fmt(lv['entry'])}"]
    for i,tp in enumerate(lv["tps"][:4],1): lines.append(f"🎯 TP{i}: {fmt(tp['px'])}")
    lines.append(f"🛑 SL: {fmt(lv['sl'])}")
    lines.append(f"⚙️ {lv['lev']}x · margin {lv['margin_pct']:g}%")
    grade=res.get("grade","?")
    lines+=["",f"🏆 الدرجة: {grade}"]
    st=grade_history_stats(grade)
    if st and st["n"]>=5:
        lines.append(f"📊 درجة {grade}: نجاح تاريخي {st['rate']}% من {st['n']} صفقة")
    return chr(10).join(lines)


async def send_admin_copy(msg_obj,res):
    try:
        await msg_obj.reply_text(build_copy_post(res)+"\n\n"+admin_stats_line(res),
                                  parse_mode=None,link_preview_options=NO_PREVIEW)
    except Exception as e: log.warning(f"send_admin_copy: {e}")

def keyboard_share_post(res):
    trade_meta=[("binance","🟡","Binance Square"),("bybit","🔵","Bybit"),("okx","⚫","OKX"),
                ("bitget","🟢","Bitget"),("kucoin","🟢","KuCoin"),("gateio","⚪","Gate"),
                ("twitter","🐦","Twitter (X)"),("telegram","📱","Telegram"),("facebook","📘","Facebook"),
                ("whatsapp","💬","WhatsApp"),("reddit","🔴","Reddit"),("discord","🎮","Discord")]
    trade_rows=[]; general_text=build_copy_post(res)
    trade_rows.append([_btn("📋 نسخ الصفقة",copy_text=CopyTextButton(text=general_text[:250]))])
    for key,emoji,name in trade_meta:
        short_text=build_social_text(res,key)
        trade_rows.append([_btn(f"📋 نسخ لـ {emoji} {name}",copy_text=CopyTextButton(text=short_text[:250]))])
    return InlineKeyboardMarkup(trade_rows+[[_btn("❌ إغلاق",callback_data="close_menu")]])

async def notify_both(bot,text,protect=True):
    for chat in (VIP_CHANNEL_ID,ADMIN_ID or None):
        if not chat: continue
        try:
            await bot.send_message(chat,text,parse_mode=ParseMode.HTML,
                                   protect_content=PROTECT if chat!=ADMIN_ID else False,
                                   link_preview_options=NO_PREVIEW)
        except Exception as e: log.warning(f"notify_both {chat}: {str(e)[:80]}")

async def notify_free(bot,text):
    if CHANNEL_ID:
        try:
            await bot.send_message(CHANNEL_ID,text,parse_mode=ParseMode.HTML,
                                   protect_content=PROTECT,link_preview_options=NO_PREVIEW)
        except Exception as e: log.warning(f"notify_free: {str(e)[:80]}")
def _new_fig(w=12,h=8,bg="#ffffff"):
    fig=Figure(figsize=(w,h),facecolor=bg,dpi=200)
    FigureCanvasAgg(fig); return fig
def _to_png(fig):
    buf=io.BytesIO(); fig.savefig(buf,format="png",dpi=200,facecolor=fig.get_facecolor())
    buf.seek(0); return buf
def _draw_candles(ax,df,up,down,width=0.62):
    x=np.arange(len(df))
    o=df["open"].values.astype(float); h=df["high"].values.astype(float)
    l=df["low"].values.astype(float); c=df["close"].values.astype(float)
    colors=np.where(c>=o,up,down)
    ax.vlines(x,l,h,colors=colors,linewidth=1.1,zorder=2)
    body=np.maximum(np.abs(c-o),(h.max()-l.min())*0.0008)
    ax.bar(x,body,bottom=np.minimum(o,c),color=colors,width=width,linewidth=0,zorder=3)
    return x
def _style_axes(axes,bg,fg,grid):
    for a in axes:
        a.set_facecolor(bg); a.tick_params(colors=fg,labelsize=9)
        a.grid(color=grid,lw=0.6,alpha=0.8)
        for sp in a.spines.values(): sp.set_color(grid)
        a.yaxis.tick_right()
def _time_ticks(ax,df,n_ticks=7):
    ts=pd.to_datetime(df["t"],unit="ms")
    step=max(len(df)//n_ticks,1); idx=list(range(0,len(df),step))
    daily=ts.diff().dropna().median()>=pd.Timedelta(hours=24)
    fmt_="%Y-%m-%d" if daily else "%m-%d %H:%M"
    ax.set_xticks(idx)
    ax.set_xticklabels([ts.iloc[i].strftime(fmt_) for i in idx],fontsize=9)
def _right_labels(ax,levels,n,ylo,yhi,fs=9):
    """Price tags placed to the RIGHT of the axes so they never sit on the tick labels."""
    gap=(yhi-ylo)*0.042
    items=sorted([dict(y=px,text=f"{name}  {fmt(px)}",col=col) for name,px,col,_ls in levels],key=lambda z:z["y"])
    for i in range(1,len(items)):
        if items[i]["y"]-items[i-1]["y"]<gap: items[i]["y"]=items[i-1]["y"]+gap
    for it in items:
        # axes-fraction x so the tag sits OUTSIDE the plot, right of the tick labels
        ax.text(1.10,it["y"]," "+it["text"]+" ",transform=ax.get_yaxis_transform(),
                color="white",fontsize=fs,fontweight="bold",va="center",ha="left",
                clip_on=False,zorder=9,
                bbox=dict(boxstyle="round,pad=0.3",fc=it["col"],ec="none"))
def _x_index(t_arr,t_ms):
    """Map a timestamp to a chart x-position, clamped to the visible window."""
    return float(np.clip(np.searchsorted(t_arr,t_ms),0,len(t_arr)-1))

# ======================= شارت TradingView الاحترافي (نماذج + خطوط مرسومة) =======================
TV_BARS=120
TV_BG="#131722"; TV_GRID="#1c2230"; TV_TXT="#b2b5be"; TV_UP="#26a69a"; TV_DN="#ef5350"
TV_COL={"bullish":"#2ebd85","bearish":"#f6465d","neutral":"#f0b90b"}
TV_IV={"15m":"15","1h":"60","4h":"240","1d":"D"}

def _tv_pivots(df,w=4):
    H=df["high"].to_numpy(float); L=df["low"].to_numpy(float); n=len(df); hs=[]; ls=[]
    for k in range(w,n-w):
        if H[k]>=H[k-w:k+w+1].max(): hs.append((k,float(H[k])))
        if L[k]<=L[k-w:k+w+1].min(): ls.append((k,float(L[k])))
    def dedupe(p,keep_max):
        out=[]
        for k,v in p:
            if out and k-out[-1][0]<w:
                if (v>out[-1][1])==keep_max: out[-1]=(k,v)
            else: out.append((k,v))
        return out
    return dedupe(hs,True),dedupe(ls,False)

def _tv_classify(mh,ml,conv,L,pole,prior):
    """mh/ml: ميل الخطين بوحدات ATR على كامل النافذة. conv: عرض النهاية/عرض البداية."""
    flat,_ = 1.2,0
    h_flat=abs(mh)<flat; l_flat=abs(ml)<flat
    h_up=mh>=flat; h_dn=mh<=-flat; l_up=ml>=flat; l_dn=ml<=-flat
    pb="bullish" if prior>0 else ("bearish" if prior<0 else "neutral")
    if conv<0.78:
        if L<=35 and conv<0.65 and abs(pole)>=5: return "Pennant","bullish" if pole>0 else "bearish"
        if h_flat and l_up: return "Ascending Triangle","bullish"
        if l_flat and h_dn: return "Descending Triangle","bearish"
        if h_dn and l_up: return "Symmetrical Triangle",pb
        if h_up and l_up: return "Rising Wedge","bearish"
        if h_dn and l_dn: return "Falling Wedge","bullish"
        return None
    if conv<=1.35:
        if abs(pole)>=5 and L<=45:
            if pole>0 and mh<=0.5 and ml<=0.5: return "Bull Flag","bullish"
            if pole<0 and mh>=-0.5 and ml>=-0.5: return "Bear Flag","bearish"
        if h_flat and l_flat: return "Rectangle",pb
        if h_up and l_up: return "Ascending Channel","bullish"
        if h_dn and l_dn: return "Descending Channel","bearish"
    return None

def _tv_channel_patterns(df,hs,ls):
    """مثلثات/أوتاد/أعلام/قنوات/مستطيل: خطوط مرسومة على القمم والقيعان الفعلية."""
    H=df["high"].to_numpy(float); L=df["low"].to_numpy(float); C=df["close"].to_numpy(float)
    n=len(df); atr=float(df["atr"].iloc[-1]) if "atr" in df and not pd.isna(df["atr"].iloc[-1]) else float(np.mean(H-L))
    if atr<=0: return []
    e=n-1; best=None
    for Lw in (25,35,50,70,95):
        s=max(0,e-Lw)
        if e-s<20: continue
        ph=[(k,v) for k,v in hs if s<=k<=e]; pl=[(k,v) for k,v in ls if s<=k<=e]
        if len(ph)<2 or len(pl)<2: continue
        xh=np.array([k for k,_ in ph],float); yh=np.array([v for _,v in ph])
        xl=np.array([k for k,_ in pl],float); yl=np.array([v for _,v in pl])
        mh=float(np.polyfit(xh,yh,1)[0]); ml=float(np.polyfit(xl,yl,1)[0])
        bh=float(np.max(yh-mh*xh)); bl=float(np.min(yl-ml*xl))
        up=lambda x:mh*x+bh; lo=lambda x:ml*x+bl
        span=e-s; w0=up(s)-lo(s); w1=up(e)-lo(e)
        if w0<=0.5*atr or w1<=0.3*atr: continue
        th=sum(1 for k,v in ph if abs(v-up(k))<=0.45*atr); tl=sum(1 for k,v in pl if abs(v-lo(k))<=0.45*atr)
        if th<2 or tl<2: continue
        xs=np.arange(s,e+1)
        out_frac=float(np.mean((C[s:e+1]>up(xs)+0.5*atr)|(C[s:e+1]<lo(xs)-0.5*atr)))
        if out_frac>0.10: continue
        pole=(C[s]-C[max(0,s-12)])/atr; prior=C[s]-C[max(0,s-30)]
        prior=1 if prior>2*atr else (-1 if prior<-2*atr else 0)
        cl=_tv_classify(mh*span/atr,ml*span/atr,w1/w0,span,pole,prior)
        if not cl: continue
        name,bias=cl; score=th+tl+min(span,60)/30
        if best is None or score>best["score"]:
            best=dict(score=score,s=s,e=e,up=up,lo=lo,name=name,bias=bias,w0=w0,pole=abs(pole)*atr,th=ph,tl=pl)
    if best is None:
        return []
    s,e,up,lo,name,bias=best["s"],best["e"],best["up"],best["lo"],best["name"],best["bias"]
    ext=10 if "Channel" not in name and name!="Rectangle" else 8
    c_last=C[-1]
    status="forming"; target=None
    if c_last>up(e)+0.1*atr: status="breakout ↑"
    elif c_last<lo(e)-0.1*atr: status="breakout ↓"
    if name not in ("Ascending Channel","Descending Channel","Rectangle"):
        h=best["pole"] if name in ("Bull Flag","Bear Flag","Pennant") and best["pole"]>0 else best["w0"]
        if bias=="bullish" or status=="breakout ↑": target=up(e)+h
        elif bias=="bearish" or status=="breakout ↓": target=lo(e)-h
        else: target=None
    lines=[dict(i1=s,p1=up(s),i2=e+ext,p2=up(e+ext),role="upper"),
           dict(i1=s,p1=lo(s),i2=e+ext,p2=lo(e+ext),role="lower")]
    poly=[(s,up(s)),(e,up(e)),(e,lo(e)),(s,lo(s))]
    marks=[(k,v,"") for k,v in best["th"]+best["tl"]]
    return [dict(name=name,bias=bias,status=status,lines=lines,poly=poly,marks=marks,
                 target=target,anchor=(s,up(s)),tf_span=e-s,kind="channel",e=e)]

def _tv_pivot_patterns(df,hs,ls):
    """قمة/قاع مزدوج وثلاثي + رأس وكتفين (ومقلوب) مع خط العنق."""
    H=df["high"].to_numpy(float); L=df["low"].to_numpy(float); C=df["close"].to_numpy(float); n=len(df)
    out=[]; last=C[-1]
    def near(a,b,tol): return abs(a-b)/max(a,b)*100<=tol
    def add(name,bias,conf,lines,marks,target,anchor,e):
        out.append(dict(name=name,bias=bias,status="confirmed" if conf else "forming",lines=lines,poly=None,
                        marks=marks,target=target,anchor=anchor,kind="pivot",e=e))
    # H&S
    if len(hs)>=3 and n-hs[-1][0]<=45 and len(ls)>=2:
        a,b,c=hs[-3],hs[-2],hs[-1]
        if b[1]>a[1] and b[1]>c[1] and near(a[1],c[1],4.0) and c[0]-a[0]>=14:
            t1=[x for x in ls if a[0]<x[0]<b[0]]; t2=[x for x in ls if b[0]<x[0]<c[0]]
            if t1 and t2:
                n1=min(t1,key=lambda x:x[1]); n2=min(t2,key=lambda x:x[1])
                m=(n2[1]-n1[1])/(n2[0]-n1[0]); neck=lambda x:n1[1]+m*(x-n1[0])
                conf=last<neck(n-1)
                add("Head & Shoulders","bearish",conf,
                    [dict(i1=a[0],p1=a[1],i2=b[0],p2=b[1],role="pattern"),dict(i1=b[0],p1=b[1],i2=c[0],p2=c[1],role="pattern"),
                     dict(i1=n1[0],p1=n1[1],i2=n-1+8,p2=neck(n-1+8),role="neck")],
                    [(a[0],a[1],"LS"),(b[0],b[1],"H"),(c[0],c[1],"RS"),(n1[0],n1[1],""),(n2[0],n2[1],"")],
                    neck(c[0])-(b[1]-neck(b[0])),(a[0],a[1]),n-1)
    if len(ls)>=3 and n-ls[-1][0]<=45 and len(hs)>=2:
        a,b,c=ls[-3],ls[-2],ls[-1]
        if b[1]<a[1] and b[1]<c[1] and near(a[1],c[1],4.0) and c[0]-a[0]>=14:
            t1=[x for x in hs if a[0]<x[0]<b[0]]; t2=[x for x in hs if b[0]<x[0]<c[0]]
            if t1 and t2:
                n1=max(t1,key=lambda x:x[1]); n2=max(t2,key=lambda x:x[1])
                m=(n2[1]-n1[1])/(n2[0]-n1[0]); neck=lambda x:n1[1]+m*(x-n1[0])
                conf=last>neck(n-1)
                add("Inverse Head & Shoulders","bullish",conf,
                    [dict(i1=a[0],p1=a[1],i2=b[0],p2=b[1],role="pattern"),dict(i1=b[0],p1=b[1],i2=c[0],p2=c[1],role="pattern"),
                     dict(i1=n1[0],p1=n1[1],i2=n-1+8,p2=neck(n-1+8),role="neck")],
                    [(a[0],a[1],"LS"),(b[0],b[1],"H"),(c[0],c[1],"RS"),(n1[0],n1[1],""),(n2[0],n2[1],"")],
                    neck(c[0])+(neck(b[0])-b[1]),(a[0],a[1]),n-1)
    # Triple / Double top
    if len(hs)>=3 and n-hs[-1][0]<=40 and near(hs[-1][1],hs[-2][1],1.6) and near(hs[-2][1],hs[-3][1],1.6) \
       and hs[-1][0]-hs[-3][0]>=12:
        a,b,c=hs[-3],hs[-2],hs[-1]; neck=float(L[a[0]:c[0]+1].min()); conf=last<neck
        top=(a[1]+b[1]+c[1])/3
        add("Triple Top","bearish",conf,
            [dict(i1=a[0],p1=top,i2=n-1+8,p2=top,role="pattern"),dict(i1=a[0],p1=neck,i2=n-1+8,p2=neck,role="neck")],
            [(a[0],a[1],"1"),(b[0],b[1],"2"),(c[0],c[1],"3")],neck-(top-neck),(a[0],top),n-1)
    elif len(hs)>=2 and n-hs[-1][0]<=40 and near(hs[-1][1],hs[-2][1],1.5) and hs[-1][0]-hs[-2][0]>=6:
        a,b=hs[-2],hs[-1]; neck=float(L[a[0]:b[0]+1].min()); conf=last<neck; top=(a[1]+b[1])/2
        add("Double Top","bearish",conf,
            [dict(i1=a[0],p1=top,i2=b[0]+6,p2=top,role="pattern"),dict(i1=a[0],p1=neck,i2=n-1+8,p2=neck,role="neck")],
            [(a[0],a[1],"1"),(b[0],b[1],"2")],neck-(top-neck),(a[0],top),n-1)
    if len(ls)>=3 and n-ls[-1][0]<=40 and near(ls[-1][1],ls[-2][1],1.6) and near(ls[-2][1],ls[-3][1],1.6) \
       and ls[-1][0]-ls[-3][0]>=12:
        a,b,c=ls[-3],ls[-2],ls[-1]; neck=float(H[a[0]:c[0]+1].max()); conf=last>neck
        bot=(a[1]+b[1]+c[1])/3
        add("Triple Bottom","bullish",conf,
            [dict(i1=a[0],p1=bot,i2=n-1+8,p2=bot,role="pattern"),dict(i1=a[0],p1=neck,i2=n-1+8,p2=neck,role="neck")],
            [(a[0],a[1],"1"),(b[0],b[1],"2"),(c[0],c[1],"3")],neck+(neck-bot),(a[0],bot),n-1)
    elif len(ls)>=2 and n-ls[-1][0]<=40 and near(ls[-1][1],ls[-2][1],1.5) and ls[-1][0]-ls[-2][0]>=6:
        a,b=ls[-2],ls[-1]; neck=float(H[a[0]:b[0]+1].max()); conf=last>neck; bot=(a[1]+b[1])/2
        add("Double Bottom","bullish",conf,
            [dict(i1=a[0],p1=bot,i2=b[0]+6,p2=bot,role="pattern"),dict(i1=a[0],p1=neck,i2=n-1+8,p2=neck,role="neck")],
            [(a[0],a[1],"1"),(b[0],b[1],"2")],neck+(neck-bot),(a[0],bot),n-1)
    return out

def tv_detect(df):
    """يرجع قائمة نماذج جاهزة للرسم (بإحداثيات رقم الشمعة داخل df). لا يرجع قائمة فارغة أبداً:
    إذا لم يوجد نموذج يرسم قناة الاتجاه (Trend Channel) كي يكون هناك دائماً خطوط واضحة."""
    df=df.reset_index(drop=True)
    hs,ls=_tv_pivots(df,4)
    pats=_tv_channel_patterns(df,hs,ls)+_tv_pivot_patterns(df,hs,ls)
    if not pats:
        n=len(df); k=min(60,n); x=np.arange(n-k,n,dtype=float); C=df["close"].to_numpy(float)[n-k:]
        m,b=np.polyfit(x,C,1); res_=C-(m*x+b); sd=float(res_.std()) or 1e-9
        top=float(np.max(df["high"].to_numpy(float)[n-k:]-(m*x+b))); bot=float(np.min(df["low"].to_numpy(float)[n-k:]-(m*x+b)))
        atr=float(df["atr"].iloc[-1]) if "atr" in df and not pd.isna(df["atr"].iloc[-1]) else sd
        slope=m*k/atr
        name="Ascending Channel" if slope>1.5 else ("Descending Channel" if slope<-1.5 else "Range / Sideways")
        bias="bullish" if slope>1.5 else ("bearish" if slope<-1.5 else "neutral")
        s,e=n-k,n-1; up=lambda i:m*i+b+top; lo=lambda i:m*i+b+bot
        pats=[dict(name="Trend "+name if "Channel" in name else name,bias=bias,status="forming",
                   lines=[dict(i1=s,p1=up(s),i2=e+8,p2=up(e+8),role="upper"),dict(i1=s,p1=lo(s),i2=e+8,p2=lo(e+8),role="lower")],
                   poly=[(s,up(s)),(e,up(e)),(e,lo(e)),(s,lo(s))],marks=[],target=None,anchor=(s,up(s)),kind="channel",e=e)]
    return pats[:3]

def render_tv_chart(df,sym,tf,lv=None,side=0,sr_high=(),sr_low=(),src="Binance Futures"):
    """شارت بنمط TradingView الداكن: شموع + خطوط النماذج مرسومة كأنها يدوية + أداة الصفقة (Long/Short position)."""
    d=df.tail(TV_BARS).reset_index(drop=True).copy()
    c_=d["close"]; d["ema20"]=c_.ewm(span=20,adjust=False).mean(); d["ema50"]=c_.ewm(span=50,adjust=False).mean()
    if "atr" not in d or d["atr"].isna().all():
        pc=c_.shift(); tr=pd.concat([d["high"]-d["low"],(d["high"]-pc).abs(),(d["low"]-pc).abs()],axis=1).max(axis=1)
        d["atr"]=tr.ewm(alpha=1/14,adjust=False).mean()
    n=len(d); pats=tv_detect(d)
    fig=_new_fig(14,9,TV_BG)
    ax=fig.add_axes([0.035,0.24,0.875,0.66]); axv=fig.add_axes([0.035,0.075,0.875,0.15],sharex=ax)
    _draw_candles(ax,d,TV_UP,TV_DN,0.7)
    o=d["open"].to_numpy(float); cl=d["close"].to_numpy(float); v=d["volume"].to_numpy(float)
    axv.bar(np.arange(n),v,color=np.where(cl>=o,TV_UP,TV_DN),alpha=0.55,width=0.7,linewidth=0)
    ax.plot(np.arange(n),d["ema20"],color="#f7a600",lw=1.8,alpha=0.9,zorder=4)
    ax.plot(np.arange(n),d["ema50"],color="#2962ff",lw=1.8,alpha=0.9,zorder=4)
    if "vwap" in d:
        ax.plot(np.arange(n),d["vwap"],color="#ff6d00",lw=1.5,ls="--",alpha=0.9,zorder=4)
    ys=[float(d["low"].min()),float(d["high"].max())]
    for lvl in list(sr_high)[:2]:
        ax.axhline(lvl,color="#787b86",lw=1.0,ls=(0,(6,4)),alpha=0.8,zorder=2)
    for lvl in list(sr_low)[:2]:
        ax.axhline(lvl,color="#787b86",lw=1.0,ls=(0,(6,4)),alpha=0.8,zorder=2)
    shadow=[pe.withStroke(linewidth=6,foreground="black",alpha=0.25),pe.Normal()]
    for pi,p in enumerate(pats):
        col=TV_COL.get(p["bias"],"#f0b90b")
        if p.get("poly"):
            ax.add_patch(Polygon(p["poly"],closed=True,facecolor=col,alpha=0.12,edgecolor="none",zorder=3))
        for ln in p["lines"]:
            ls_="-" if ln["role"] in ("upper","lower","pattern") else (0,(8,4))
            lw=3.0 if ln["role"]!="neck" else 2.0
            ax.plot([ln["i1"],ln["i2"]],[ln["p1"],ln["p2"]],color=col if ln["role"]!="neck" else "#f0b90b",
                    lw=lw,ls=ls_,solid_capstyle="round",zorder=6,path_effects=shadow)
            ys+= [ln["p1"],ln["p2"]]
        for (i,pv,lab) in p["marks"]:
            ax.scatter([i],[pv],s=46,color=TV_BG,edgecolor=col,linewidth=2.0,zorder=8)
            if lab and pi==0:
                ax.annotate(lab,(i,pv),xytext=(0,12 if p["bias"]!="bullish" else -16),textcoords="offset points",
                            ha="center",fontsize=10,fontweight="bold",color="white",zorder=9,
                            bbox=dict(boxstyle="round,pad=0.25",fc=col,ec="none"))
        if p.get("target") and pi==0:
            tgt=float(p["target"]); e=p["e"]; ys.append(tgt)
            ax.annotate("",xy=(e+11,tgt),xytext=(e,cl[-1]),zorder=7,
                        arrowprops=dict(arrowstyle="-|>",color=col,lw=2.0,ls=(0,(5,3)),shrinkA=0,shrinkB=0))
            ax.text(e+11.4,tgt,f" TARGET {fmt(tgt)} ",color="white",fontsize=9,fontweight="bold",va="center",ha="left",
                    zorder=9,bbox=dict(boxstyle="round,pad=0.3",fc=col,ec="none"),clip_on=False)
        ax_,ay_=p["anchor"]
        arrow="▲" if p["bias"]=="bullish" else ("▼" if p["bias"]=="bearish" else "◆")
        ax.text(ax_+0.5,ay_,f" {p['name']}  {arrow} {p['bias'].capitalize()}  ·  {p['status']} ",color="white",
                fontsize=11 if pi==0 else 9.5,fontweight="bold",va="bottom" if pi==0 else "top",ha="left",zorder=10,
                bbox=dict(boxstyle="round,pad=0.35",fc=col,ec="none",alpha=0.95))
    levels=[]
    if lv:
        e0,sl=lv["entry"],lv["sl"]; tps=[t["px"] for t in lv["tps"]]
        gcol,rcol=TV_UP,TV_DN
        zx=n-1
        ax.add_patch(Rectangle((zx,min(e0,tps[0])),12,abs(tps[0]-e0),facecolor=gcol,alpha=0.16,edgecolor="none",zorder=2))
        ax.add_patch(Rectangle((zx,min(e0,sl)),12,abs(sl-e0),facecolor=rcol,alpha=0.16,edgecolor="none",zorder=2))
        levels=[("ENTRY",e0,"#2962ff","-."),("STOP",sl,rcol,"--")]+[(f"TP{j}",px,gcol,"--") for j,px in enumerate(tps[:4],1)]
        for name,px,col,ls_ in levels:
            ax.plot([zx-6,zx+12],[px,px],color=col,lw=1.4,ls=ls_,zorder=5); ys.append(px)
    lo_,hi_=min(ys),max(ys)
    base_lo,base_hi=float(d["low"].min()),float(d["high"].max()); rng=base_hi-base_lo
    lo_=max(lo_,base_lo-0.9*rng); hi_=min(hi_,base_hi+0.9*rng)
    pad=(hi_-lo_)*0.05; ylo,yhi=lo_-pad,hi_+pad
    ax.set_ylim(ylo,yhi); ax.set_xlim(-1,n+16)
    if levels: _right_labels(ax,levels,n+12,ylo,yhi,fs=8.5)
    last=float(cl[-1]); up=cl[-1]>=o[-1]
    ax.text(n+0.3,last,f" {fmt(last)} ",color="white",fontsize=9.5,fontweight="bold",va="center",ha="left",clip_on=False,zorder=11,
            bbox=dict(boxstyle="square,pad=0.25",fc=TV_UP if up else TV_DN,ec="none"))
    ax.axhline(last,color=TV_UP if up else TV_DN,lw=0.8,ls=(0,(2,3)),alpha=0.8,zorder=1)
    _style_axes([ax,axv],TV_BG,TV_TXT,TV_GRID)
    for a in (ax,axv):
        for sp in a.spines.values(): sp.set_visible(False)
        a.grid(color=TV_GRID,lw=0.7,alpha=1)
    ax.tick_params(labelbottom=False); axv.set_ylim(0,float(v.max())*1.15 if v.max()>0 else 1)
    axv.tick_params(labelleft=False,labelright=False); _time_ticks(axv,d)
    chg=(cl[-1]/o[0]-1)*100
    fig.text(0.04,0.955,f"{sym}/USDT · {tf.upper()} · {src}",fontsize=16,fontweight="bold",color="white",ha="left")
    fig.text(0.04,0.925,f"O {fmt(o[-1])}   H {fmt(d['high'].iloc[-1])}   L {fmt(d['low'].iloc[-1])}   C {fmt(cl[-1])}   {chg:+.2f}%",
             fontsize=10.5,color=TV_UP if chg>=0 else TV_DN,ha="left")
    fig.text(0.62,0.925,"━ EMA20",fontsize=10,color="#f7a600",ha="left"); fig.text(0.70,0.925,"━ EMA50",fontsize=10,color="#2962ff",ha="left"); fig.text(0.78,0.925,"╌ VWAP",fontsize=10,color="#ff6d00",ha="left")
    fig.text(0.5,0.5,"Ryma Crypto",fontsize=70,color="white",alpha=0.03,ha="center",va="center",rotation=18,fontweight="bold")
    fig.text(0.04,0.012,"Auto-drawn patterns · Not financial advice",fontsize=9,color="#787b86",ha="left")
    fig.text(0.965,0.012,"Ryma Crypto",fontsize=11,color="#c9a227",ha="right",fontweight="bold")
    return _to_png(fig),pats

def tv_caption(sym,tf,pats,lang="ar"):
    ico={"bullish":"🟢","bearish":"🔴","neutral":"🟡"}
    if lang=="en":
        lines=[f"📈 <b>#{sym}/USDT · {tf.upper()} — TradingView style</b>",""]
        lines+=[f"{ico.get(p['bias'],'⚪')} <b>{p['name']}</b> — {p['bias']} ({p['status']})"
                +(f" | 🎯 {fmt(p['target'])}" if p.get('target') else "") for p in pats]
        lines+=["","ℹ️ Lines are auto-drawn on real swing highs/lows. Wait for a candle close beyond the line before entering.",RISK_WARNING_EN]
    else:
        lines=[f"📈 <b>#{sym}/USDT · {tf.upper()} — شارت بنمط TradingView</b>",""]
        lines+=[f"{ico.get(p['bias'],'⚪')} <b>{p['name']}</b> — {p['bias']} ({p['status']})"
                +(f" | 🎯 {fmt(p['target'])}" if p.get('target') else "") for p in pats]
        lines+=["","ℹ️ الخطوط مرسومة تلقائياً على القمم والقيعان الحقيقية. لا تدخل قبل إغلاق شمعة خارج الخط (اختراق مؤكد).",RISK_WARNING_AR]
    return "\n".join(lines)

def tv_keyboard(sym,tf,lang="ar"):
    ar=(lang=="ar"); iv=TV_IV.get(tf,"240")
    url=f"https://www.tradingview.com/chart/?symbol=BINANCE%3A{sym}USDT.P&interval={iv}"
    tfs=[("15m","15m"),("1h","1H"),("4h","4H"),("1d","1D")]
    row=[_btn(("✅ " if k==tf else "")+lab,callback_data=f"tv:{sym}:{k}",style="primary" if k==tf else None) for k,lab in tfs]
    return InlineKeyboardMarkup([row,
        [_btn("🔗 افتح في TradingView" if ar else "🔗 Open in TradingView",url=url)],
        [_btn("🔄 تحديث" if ar else "🔄 Refresh",callback_data=f"tv:{sym}:{tf}"),
         _btn("❌ إغلاق" if ar else "❌ Close",callback_data="close_menu")]])

def build_tv_for(sym,tf,res):
    if res and tf==res.get("tf"):
        return render_tv_chart(res["df"],sym,tf,lv=res.get("lv"),side=res.get("side",0),
                               sr_high=res.get("sr_high",[]),sr_low=res.get("sr_low",[]),
                               src=display_source(res.get("source","binance_fut")).title())
    df=get_candles(sym,tf,300,ttl=120,min_bars=100); df=add_indicators(df,100)
    sh,sl=find_sr_levels(df)
    return render_tv_chart(df,sym,tf,lv=None,sr_high=sh[:2],sr_low=sl[:2],
                           src=display_source(df.attrs.get("source","binance_fut")).title())


def render_chart(res,tier="free",published=False):
    df=res["df"].tail(CHART_BARS).reset_index(drop=True)
    lv,side,sym,tf=res["lv"],res["side"],res["sym"],res["tf"]
    n=len(df); x=np.arange(n)
    bg,fg,grid="#ffffff","#0f172a","#e2e8f0"
    fig=_new_fig(12,8.2,bg)
    ax=fig.add_axes([0.065,0.36,0.72,0.54])
    axr=fig.add_axes([0.065,0.10,0.72,0.17],sharex=ax)
    close=df["close"].values.astype(float)
    ax.fill_between(x,df["bb_lo"].values,df["bb_up"].values,color="#1e88e5",alpha=0.07,lw=0,zorder=1)
    ax.plot(x,df["bb_up"],color="#1e88e5",lw=1.0,ls="--",alpha=0.6,zorder=2)
    ax.plot(x,df["bb_lo"],color="#1e88e5",lw=1.0,ls="--",alpha=0.6,zorder=2)
    ax.plot(x,df["ema20"],color="#f59e0b",lw=2.0,label="EMA 20",zorder=3)
    ax.plot(x,df["ema50"],color="#7c3aed",lw=2.0,label="EMA 50",zorder=3)
    ax.plot(x,close,color="#1565c0",lw=2.6,label="Price",zorder=4,solid_capstyle="round")
    ax.scatter([n-1],[close[-1]],s=60,color="#1565c0",edgecolor="white",linewidth=1.2,zorder=5)
    n_tps=4
    levels=[("ENTRY",lv["entry"],"#1d4ed8","-."),("STOP",lv["sl"],"#dc2626","--")]
    for j,tp in enumerate(lv["tps"][:n_tps],1):
        levels.append((f"TP{j}",tp["px"],"#15803d","--"))
    if res.get("wait"): levels=[]
    for name,px,col,ls in levels: ax.axhline(px,color=col,lw=1.7,ls=ls,zorder=3)
    lo=min([float(df["low"].min())]+[v[1] for v in levels])
    hi=max([float(df["high"].max())]+[v[1] for v in levels])
    if hi<=lo: hi=lo+1e-6
    pad=(hi-lo)*0.06
    ylo,yhi=lo-pad,hi+pad
    ax.set_ylim(ylo,yhi); ax.set_xlim(-1,n+12)
    _right_labels(ax,levels,n,ylo,yhi)
    ax.legend(loc="upper left",fontsize=9,frameon=True,facecolor="white",edgecolor=grid)
    ax.tick_params(labelbottom=False)
    axr.plot(x,df["rsi"],color="#7c3aed",lw=1.8,zorder=3)
    axr.axhline(70,color="#dc2626",lw=0.9,ls=":")
    axr.axhline(30,color="#15803d",lw=0.9,ls=":")
    axr.fill_between(x,30,70,color="#7c3aed",alpha=0.05,lw=0)
    axr.set_ylim(10,90); axr.set_xlim(-1,n+12)
    last_rsi=float(df["rsi"].iloc[-1])
    axr.text(n+0.8,last_rsi,f" RSI {last_rsi:.1f} ",color="white",fontsize=9,fontweight="bold",
             va="center",ha="left",clip_on=False,bbox=dict(boxstyle="round,pad=0.3",fc="#7c3aed",ec="none"))
    _style_axes([ax,axr],bg,fg,grid); _time_ticks(axr,df)
    fig.text(0.065,0.945,f"{sym}/USDT  ·  {display_source(res.get('source', 'binance_fut'))}  ·  {tf.upper()}",fontsize=17,fontweight="bold",color=fg,ha="left")
    fig.text(0.065,0.915,f"Direction: {'WAIT' if res.get('wait') else ('LONG' if side == 1 else 'SHORT')}   |   EMA 20 / EMA 50   |   Bollinger (20, 2)   |   RSI (14)",fontsize=10,color="#475569",ha="left")
    fig.text(0.065,0.012,f"Source: {display_source(res.get('source', 'binance_fut'))}",fontsize=9,color="#2563eb",ha="left")
    fig.text(0.985,0.012,"Ryma Crypto",fontsize=11,color="#b8860b",ha="right",fontweight="bold")
    return _to_png(fig)

def render_pattern_chart(res, tier="free"):
    df=res["df"].tail(CHART_BARS).reset_index(drop=True)
    lv,side,sym,tf=res["lv"],res["side"],res["sym"],res["tf"]
    n=len(df); t_arr=df["t"].values.astype("int64")
    bg,fg,grid="#131722","#d1d4dc","#1e222d"
    fig=_new_fig(12,8,bg)
    ax=fig.add_axes([0.065,0.10,0.72,0.80])
    _draw_candles(ax,df,"#26a69a","#ef5350")
    
    sr_high = res.get("sr_high", [])
    sr_low = res.get("sr_low", [])
    for lvl in sr_high:
        ax.axhline(lvl, color="#ef5350", lw=1.5, ls="--", alpha=0.7, zorder=4)
        ax.text(0.006, lvl, f" RES {fmt(lvl)} ", transform=ax.get_yaxis_transform(), color="#ef5350", va="bottom", ha="left", fontsize=9, fontweight="bold", zorder=6)
    for lvl in sr_low:
        ax.axhline(lvl, color="#2962ff", lw=1.5, ls="--", alpha=0.7, zorder=4)
        ax.text(0.006, lvl, f" SUP {fmt(lvl)} ", transform=ax.get_yaxis_transform(), color="#2962ff", va="top", ha="left", fontsize=9, fontweight="bold", zorder=6)

    col_map={"bullish":"#22c55e","bearish":"#facc15","neck":"#facc15","neutral":"#facc15"}
    ys=[float(df["low"].min()),float(df["high"].max())]
    pats=res.get("patterns",[])
    # Patterns come from 1D/4H/1H. Their pivots can sit far outside this chart's
    # window (e.g. a 1D neckline 25% above price) which used to stretch the y-axis
    # and squash the candles into a thin band. Keep only geometry that is visible here.
    _band_lo=float(df["low"].min()); _band_hi=float(df["high"].max())
    _pad=(_band_hi-_band_lo)*0.6 or _band_hi*0.02
    _vis_lo,_vis_hi=_band_lo-_pad,_band_hi+_pad
    def _in_band(v):
        try: return _vis_lo<=float(v)<=_vis_hi
        except Exception: return False
    _keep=[]
    for _p in pats:
        _vals=[]
        for _s in (_p.get("segments") or []):
            _vals += [_s.get("p1"),_s.get("p2")]
        for _m in (_p.get("marks") or []):
            _vals.append(_m.get("p"))
        if _vals and all(_in_band(v) for v in _vals if v is not None): _keep.append(_p)
    pats=_keep
    
    for p in pats:
        pname = p.get('name', '')
        pseg = p.get("segments", [])
        
        if pname in ["Ascending Triangle", "Descending Triangle", "Symmetrical Triangle",
                     "Rising Wedge", "Falling Wedge"] and len(pseg) >= 2:
            top = pseg[0]; bot = pseg[1]
            x1_top = _x_index(t_arr, top["t1"]); x2_top = _x_index(t_arr, top["t2"])
            x1_bot = _x_index(t_arr, bot["t1"]); x2_bot = _x_index(t_arr, bot["t2"])
            poly_x = [x1_top, x2_top, x2_bot, x1_bot]
            poly_y = [top["p1"], top["p2"], bot["p2"], bot["p1"]]
            fill_col = col_map.get(p["bias"], "#facc15")
            ax.add_patch(Polygon(list(zip(poly_x, poly_y)), closed=True,
                                 facecolor=fill_col, alpha=0.18, edgecolor=fill_col,
                                 linewidth=2.2, zorder=5))
            ax.plot([x1_top, x2_top], [top["p1"], top["p2"]], color=fill_col,
                    lw=2.5, zorder=6, solid_capstyle="round")
            ax.plot([x1_bot, x2_bot], [bot["p1"], bot["p2"]], color=fill_col,
                    lw=2.5, zorder=6, solid_capstyle="round")
            ys += [top["p1"], top["p2"], bot["p1"], bot["p2"]]
        else:
            for s in pseg:
                x1 = _x_index(t_arr, s["t1"])
                x2 = (n+5) if s["ext"] else _x_index(t_arr, s["t2"])
                seg_col = col_map.get(s["color"], "#facc15")
                ax.plot([x1,x2],[s["p1"],s["p2"]], color=seg_col, lw=2.5,
                        solid_capstyle="round", zorder=6,
                        path_effects=[pe.withStroke(linewidth=6, foreground=seg_col, alpha=0.2), pe.Normal()])
                ys += [s["p1"], s["p2"]]
        
        for m in p.get("marks", []):
            xm = _x_index(t_arr, m["t"]); c = col_map.get(p["bias"], "#facc15")
            ax.scatter([xm], [m["p"]], s=70, color=c, edgecolor="white", linewidth=1.5, zorder=7)
            ax.annotate(m["label"], (xm, m["p"]), xytext=(0, 12 if p["bias"]=="bearish" else -15),
                        textcoords="offset points", ha="center", fontsize=10, color="white",
                        fontweight="bold",
                        bbox=dict(boxstyle="round,pad=0.3", fc="#1c2230", ec=c, lw=1.2), zorder=8)
                        
    n_tps=4
    levels=[("ENTRY",lv["entry"],"#5c9dff","-."),("STOP",lv["sl"],"#ff5252","--")]
    for j,tp in enumerate(lv["tps"][:n_tps],1):
        levels.append((f"TP{j}",tp["px"],"#26a69a","--"))
    for name,px,col,ls in levels:
        ax.axhline(px,color=col,lw=1.8,ls=ls,zorder=5); ys.append(px)
    lo,hi=min(ys),max(ys)
    if hi<=lo: hi=lo+1e-6
    pad=(hi-lo)*0.07
    ylo,yhi=lo-pad,hi+pad
    ax.set_ylim(ylo,yhi); ax.set_xlim(-1,n+12)
    _right_labels(ax,levels,n,ylo,yhi)
    _style_axes([ax],bg,fg,grid); _time_ticks(ax,df)
    if pats:
        legend_lines=[f"● {p['name']}  [{p.get('tf','').upper()}]  {p['bias'].capitalize()}" for p in pats[:4]]
        ax.text(0.01,0.90,"\n".join(legend_lines),transform=ax.transAxes,va="top",ha="left",
                fontsize=10,color=fg,bbox=dict(boxstyle="round,pad=0.4",fc="#1c2230",ec=grid))
    fig.text(0.065,0.945,f"{sym}/USDT  ·  {tf.upper()}  ·  {'LONG' if side == 1 else 'SHORT'}",
             fontsize=18,fontweight="bold",color="#26a69a" if side==1 else "#ff5252",ha="left")
    fig.text(0.5,0.5,"Ryma Crypto",fontsize=64,color="#ffffff",alpha=0.035,ha="center",va="center",rotation=20,fontweight="bold")
    fig.text(0.065,0.012,f"Automated analysis  ·  Source: {display_source(res.get('source', 'binance_fut'))}",fontsize=9,color="#94a3b8",ha="left")
    fig.text(0.985,0.012,"Ryma Crypto",fontsize=11,color="#c9a227",ha="right",fontweight="bold")
    return _to_png(fig)

def render_trade_card(res,tier="free"):
    """Minimal white-on-dark signal card; monochrome marks avoid emoji font substitution in PNG."""
    lv,side,sym=res["lv"],res["side"],res["sym"]
    tps=list(lv.get("tps") or [])[:4]
    fig=_new_fig(12,7.0,"#111820")
    ax=fig.add_axes([0,0,1,1]); ax.set_xlim(0,1); ax.set_ylim(0,1); ax.axis("off")
    ax.add_patch(FancyBboxPatch((0.018,0.025),0.964,0.95,boxstyle="round,pad=0,rounding_size=0.025",
                                fc="#111820",ec="#273444",lw=1.2,zorder=1))
    ax.text(0.5,0.91,"RYMA CRYPTO",ha="center",va="center",color="#ffffff",fontsize=25,fontweight="bold",zorder=3)
    ax.text(0.5,0.80,f"{sym}/USDT",ha="center",va="center",color="#ffffff",fontsize=39,fontweight="bold",zorder=3)
    ax.text(0.5,0.715,"LONG" if side==1 else "SHORT",ha="center",va="center",color="#ffffff",fontsize=22,fontweight="bold",zorder=3)
    rows=[("ENTRY",fmt(lv.get("entry",0)),"entry")]
    rows += [(f"TARGET {i}" + ("  ✓" if tp.get("hit") else ""),fmt(tp.get("px",0)),"target") for i,tp in enumerate(tps,1)]
    rows += [("STOP LOSS",fmt(lv.get("sl",0)),"stop")]
    y=0.60; step=0.085 if len(rows)>=6 else 0.10
    for label,value,kind in rows:
        if kind=="target":
            ax.add_patch(Circle((0.205,y),0.014,fill=False,edgecolor="#ffffff",linewidth=1.5,zorder=3))
            ax.add_patch(Circle((0.205,y),0.006,fill=False,edgecolor="#ffffff",linewidth=1.2,zorder=3))
        elif kind=="stop":
            ax.add_patch(RegularPolygon((0.205,y),numVertices=8,radius=0.018,orientation=0,
                                        facecolor="none",edgecolor="#ffffff",linewidth=1.4,zorder=3))
            ax.text(0.205,y,"!",ha="center",va="center",color="#ffffff",fontsize=12,fontweight="bold",zorder=4)
        else:
            ax.annotate("",xy=(0.222,y),xytext=(0.185,y),arrowprops=dict(arrowstyle="->",color="#ffffff",lw=1.5),zorder=3)
        ax.text(0.27,y,label,ha="left",va="center",color="#ffffff",fontsize=17,fontweight="medium",zorder=3)
        ax.text(0.76,y,value,ha="right",va="center",color="#ffffff",fontsize=19,fontweight="bold",zorder=3)
        y-=step
    ax.text(0.5,0.055,"RYMA CRYPTO",ha="center",va="center",color="#ffffff",alpha=0.28,fontsize=11,zorder=3)
    return _to_png(fig)

def caption_wait(res,lang="ar"):
    sym=res["sym"]; tr=res.get("trends") or {}
    nm={2:"صاعد قوي",1:"صاعد",0:"عرضي",-1:"هابط",-2:"هابط قوي"}
    nm_en={2:"Strong up",1:"Up",0:"Range",-1:"Down",-2:"Strong down"}
    N=nm if lang=="ar" else nm_en
    lines=[]
    if lang=="ar":
        lines+=[f"⏳ <b>#{sym}/USDT — لا توجد صفقة مناسبة الآن</b>","",
                f"💵 السعر: <code>{fmt(res['price'])}</code>",
                f"🧭 يومي: {N.get(tr.get('d1',0))} | 4س: {N.get(tr.get('h4',0))} | 1س: {N.get(tr.get('h1',0))}","",
                "📌 <b>لماذا الانتظار؟</b>"]
        lines+=[f"  • {r}" for r in res.get("wait_reasons",[])[:3]] or ["  • الشروط غير مكتملة"]
        if res.get("watch"): lines+=["",f"👀 منطقة المراقبة للدخول: <code>{fmt(res['watch'])}</code>"]
        lines+=["","💡 الدقة أهم من عدد الصفقات: البوت لا يعطيك صفقة إلا إذا توافقت الشروط (اتجاه يومي + 4س، ستوب هيكلي، مساحة للأهداف).",
                "",RISK_WARNING_AR,f"👤 {BRAND}"]
    else:
        lines+=[f"⏳ <b>#{sym}/USDT — No quality setup right now</b>","",
                f"💵 Price: <code>{fmt(res['price'])}</code>",
                f"🧭 1D: {N.get(tr.get('d1',0))} | 4H: {N.get(tr.get('h4',0))} | 1H: {N.get(tr.get('h1',0))}","",
                "📌 <b>Why wait?</b>"]
        lines+=[f"  • {r}" for r in res.get("wait_reasons",[])[:3]] or ["  • Conditions incomplete"]
        if res.get("watch"): lines+=["",f"👀 Watch entry zone: <code>{fmt(res['watch'])}</code>"]
        lines+=["","💡 Accuracy over quantity: a trade is issued only when trend (1D+4H), structural stop and room-to-target all agree.",
                "",RISK_WARNING_EN,f"👤 {BRAND}"]
    return "\n".join(lines)

def caption_core(res,tier="free",lang="ar"):
    if res.get("wait"): return caption_wait(res,lang)
    if lang!="en": return caption_vip_ar(res) if tier=="vip" else caption_free_ar(res)
    side,lv,sym=res["side"],res["lv"],res["sym"]
    if lang=="en":
        side_word="🟢 LONG" if side==1 else "🔴 SHORT"
        decision="🟢 Buy" if side==1 else "🔴 Sell"
        now_ts=dt.datetime.now().strftime("%Y-%m-%d %H:%M")
        source=display_source(res.get("source","binance_fut"))
        cl=coin_link(sym,res.get("source","binance_fut"))
        grade=res.get("grade","?")
        lines=["╭━━━ 💎 RYMA CRYPTO 💎 ━━━╮",f"┃ 🎯 Signal: {side_word}",
            f"┃ 📌 <a href='{cl}'>#{sym}/USDT</a> 👆 Click here",
            f"┃ 📡 Source: {source}",f"┃ 🏆 Grade: {grade}",
            "╰━━━━━━━━━━━━━━━━━━━━━━━╯","",f"💵 Entry: {fmt(lv['entry'])}",
            f"🛑 Stop Loss: {fmt(lv['sl'])}",
            f"⏱ Frame: 4H · System: {lv.get('system','SYS')} | Max hold: {sys_hold_txt('en')}",
            "📊 Confidence: not calibrated (rule-based grade only)",""]
        lines+=sys_info_lines(lv,"en")+sys_ref_lines(lv,4,"en")

        if res.get("trendspider_alert"):
            lines.append("🔔 Trigger: TrendSpider · levels validated/calculated by Ryma")
        pats=res.get("patterns",[])
        if pats:
            lines.append("")
            pat_names=" | ".join(f"{p['name']}{'[' + p.get('tf','').upper() + ']' if p.get('tf') else ''}" for p in pats[:2])
            lines.append(f"🕯 Pattern: {pat_names}")
        if grade=="C": lines+=["","👁 <b>Watch setup:</b> enter only after breakout/breakdown is confirmed"]
        if res.get("forced") or grade == "C":
            lines += ["",
                      "⚠️ <b>Grade C warning — low quality setup:</b>",
                      "• Several confirmation conditions are missing",
                      "• Published as a high-risk C setup; confirmation is weak",
                      "• Use half normal risk size or less",
                      "• Invalidate immediately if stop is broken"]
            for r in res.get("wait_reasons", [])[:3]:
                lines.append(f"  • {r}")
            for w in res.get("warnings", [])[:2]:
                lines.append(f"  ⚡ {w}")
        lines+=["","━━━━━━━━━━━━━━━━",f"🎯 <b>Expected Decision: {decision}</b>"]
        ai=res.get("ai_context") or {}
        if ai:
            rg=ai.get("regime_1h",{}); prob=ai.get("ml_probability_pct")
            lines += ["",f"🧠 <b>AI Market Regime (1H):</b> {rg.get('name','unknown')}"]
            lines.append(f"📊 <b>ML model score:</b> {prob:.1f}%" if prob is not None else "🧪 <b>ML probability:</b> unavailable — calibrated model not configured")
            flow=ai.get("flow",{}); cvd=flow.get("cvd_imbalance"); book=flow.get("book_imbalance")
            if cvd is not None: lines.append(f"🌊 CVD imbalance: {cvd*100:+.1f}%")
            if book is not None: lines.append(f"📚 Order book imbalance: {book*100:+.1f}%")
        lines+=["",RISK_WARNING_EN,f"👤 {BRAND}"]
        return "\n".join(lines)
        
    side_word="🟢 شراء (LONG)" if side==1 else "🔴 بيع (SHORT)"
    decision="🟢 شراء" if side==1 else "🔴 بيع"
    now_ts=dt.datetime.now().strftime("%Y-%m-%d %H:%M")
    source=display_source(res.get("source","binance_fut"))
    cl=coin_link(sym,res.get("source","binance_fut"))
    grade=res.get("grade","?")
    lines=["╭━━━ 💎 RYMA CRYPTO 💎 ━━━╮",f"┃ 🎯 التوصية: {side_word}",
        f"┃ 📌 <a href='{cl}'>#{sym}/USDT</a> 👆 اضغط هنا",
        f"┃ 📡 المصدر: {source}",f"┃ 🏆 الدرجة: {grade}",
        "╰━━━━━━━━━━━━━━━━━━━━━━━╯","",f"💵 الدخول: {fmt(lv['entry'])}",
        f"🛑 وقف الخسارة: {fmt(lv['sl'])}",
        f"⏱ الإطار: 4س · النظام: {lv.get('system','SYS')} | أقصى مدة: {sys_hold_txt()}",
        "📊 الثقة الرقمية غير معايرة؛ الدرجة تقييم قواعدي فقط",""]
    lines+=sys_info_lines(lv)+sys_ref_lines(lv,4)
    if res.get("trendspider_alert"):
        lines.append("🔔 المحفّز: TrendSpider · المستويات يتحقق منها/يحسبها Ryma")
    
    pats=res.get("patterns",[])
    if pats:
        lines.append("")
        pat_names=" | ".join(f"{p['name']}{'[' + p.get('tf','').upper() + ']' if p.get('tf') else ''}" for p in pats[:2])
        lines.append(f"🕯 النموذج: {pat_names}")
    if grade=="C": lines+=["","👁 <b>صفقة مراقبة:</b> ادخل فقط بعد تأكيد الاختراق أو الكسر"]
    if res.get("forced") or grade == "C":
        lines += ["",
                  "⚠️ <b>تحذير درجة C — صفقة منخفضة الجودة:</b>",
                  "• بعض شروط التأكيد غير متحققة",
                  "• تُنشر كإشارة C عالية المخاطر مع ضعف التأكيد",
                  "• استخدم نصف حجم المخاطرة المعتاد أو أقل",
                  "• راقب الإبطال فوراً إذا كسر الوقف"]
        for r in res.get("wait_reasons", [])[:3]:
            lines.append(f"  • {r}")
        for w in res.get("warnings", [])[:2]:
            lines.append(f"  ⚡ {w}")
    lines+=["","━━━━━━━━━━━━━━━━",f"🎯 <b>القرار المتوقع: {decision}</b>"]
    ai=res.get("ai_context") or {}
    if ai:
        rg=ai.get("regime_1h",{}); prob=ai.get("ml_probability_pct")
        lines += ["",f"🧠 <b>نظام السوق AI (1H):</b> {rg.get('name','غير حاسم')}"]
        lines.append(f"📊 <b>احتمال النموذج المعاير:</b> {prob:.1f}%" if prob is not None else "🧪 <b>احتمال AI:</b> غير متاح — لم يتم إعداد نموذج معاير")
        flow=ai.get("flow",{}); cvd=flow.get("cvd_imbalance"); book=flow.get("book_imbalance")
        if cvd is not None: lines.append(f"🌊 اختلال CVD: {cvd*100:+.1f}%")
        if book is not None: lines.append(f"📚 اختلال دفتر الأوامر: {book*100:+.1f}%")
    lines+=["",RISK_WARNING_AR,f"👤 {BRAND}"]
    return "\n".join(lines)

def keyboard_free(sym,tf,source="binance_fut",lang="en"):
    # FREE channel signals stay clean; VIP invitation lives in one pinned channel post.
    return None

def keyboard_vip(sym,tf,source="binance_fut",lang="en"):
    # Navigation is provided by the single pinned VIP channel post.
    return None

def keyboard_admin(sym,tf,source="binance_fut",lang="en"):
    ar = (lang == "ar")
    return InlineKeyboardMarkup([
        [_btn("🧮 حاسبة المخاطر" if ar else "🧮 Risk Calc",callback_data=f"calc_risk:{sym}"),
         _btn("📊 محفظتي" if ar else "📊 Portfolio",callback_data="my_portfolio")],
        [_btn("📈 شارت TradingView" if ar else "📈 TradingView Chart",callback_data=f"tv:{sym}:{tf}")],
        [_btn("🌐 جميع المنصات" if ar else "🌐 All Platforms",callback_data=f"refs:{source}")],
        [_btn("📊 المؤشرات" if ar else "📊 Indicators",callback_data=f"ind:{sym}:{tf}"),
         _btn("💧 السيولة" if ar else "💧 Liquidity",callback_data=f"liq:{sym}")],
        [_btn("🐋 الحيتان" if ar else "🐋 Whales",callback_data=f"whale:{sym}"),
         _btn("🕯️ النماذج" if ar else "🕯️ Patterns",callback_data=f"pat:{sym}")],
        [_btn("🖼️ شارت النماذج (أدمن)" if ar else "🖼️ Patterns Chart (Admin)",callback_data=f"pchart:{sym}:{tf}")],
        [_btn("💳 بطاقة النيون" if ar else "💳 Neon Card",callback_data=f"neon:{sym}")],
        [_btn("🔥 رادار الضجة" if ar else "🔥 Hype Radar",callback_data="hype_radar")],
        [_btn("🧪 Backtest",callback_data=f"btcb:{sym}")],
        [_btn("📋 قائمة الأوامر الكاملة" if ar else "📋 Full Admin Menu",callback_data="admin_menu")],
        [_btn("🎯 صفقة اليوم" if ar else "🎯 Daily Trade",callback_data="adm:/daily")],
        [_btn("🔄 تحديث" if ar else "🔄 Refresh",callback_data=f"tf:{sym}:{tf}")]])

def keyboard(sym,tf,tier,source="binance_fut",lang="en"):
    if tier=="admin": return keyboard_admin(sym,tf,source,lang)
    if tier=="vip": return keyboard_vip(sym,tf,source,lang)
    return keyboard_free(sym,tf,source,lang)

def keyboard_refs(current="binance_fut"):
    cur=(current or "binance").lower()
    if cur.startswith("binance"): cur="binance"
    rows=[]
    name,url=REFERRAL_LINKS["binance"]
    rows.append([_btn(f"🚀 {name} Futures (رسوم أقل)",url=url)])
    for key,(name,url) in REFERRAL_LINKS.items():
        if key=="binance": continue
        label=f"✅ {name}" if key==cur else f"🔗 {name}"
        rows.append([_btn(label,url=url)])
    rows.append([_btn("❌ إغلاق",callback_data="close_menu")])
    return InlineKeyboardMarkup(rows)

def keyboard_vip_menu():
    return InlineKeyboardMarkup([
        [_btn("💎✨ الفرصة الذهبية",callback_data="vip_cmd:/golden")],
        [_btn("🎯 صفقة اليوم",callback_data="vip_cmd:/daily")],
        [_btn("⚡ رادار الفرص المبكرة",callback_data="vip_cmd:/radar")],
        [_btn("🚀 رادار النخبة (Alpha/Web3)",callback_data="vip_cmd:/alpha_v2")],
        [_btn("🔮 التنبؤ بالانفجارات",callback_data="vip_cmd:/predict")],
        [_btn("🐋 رادار الصفقات الكبيرة",callback_data="vip_cmd:/whales")],
        [_btn("💥 رادار الانفجارات",callback_data="vip_cmd:/explosions")],
        [_btn("🚀 عملات صاعدة",callback_data="vip_cmd:/pump")],
        [_btn("📉 رادار القيعان الذكي",callback_data="vip_cmd:/bottom")],
        [_btn("🌱 فرص السبوت (1–2 شهر)",callback_data="vip_cmd:/spot")],
        [_btn("🔻 رادار فرص الشورت",callback_data="vip_cmd:/shortsradar")],
        [_btn("⭐ رادار Alpha الأسبوعي",callback_data="vip_cmd:/alpha")],
        [_btn("💧 رادار السيولة",callback_data="vip_cmd_args:liquidity")],
        [_btn("📊 بيانات الفيوتشر",callback_data="vip_cmd_args:futures")],
        [_btn("📈 الصفقات النشطة",callback_data="vip_cmd:/active")],
        [_btn("🔗 رابط الإحالة",callback_data="my_ref"),_btn("🎯 نقاطي",callback_data="my_points")],
        [_btn("🌐 منصات التداول",callback_data="refs:binance_fut")],
        [_btn("🆓 قناة التوصيات المجانية",url=CHANNEL_LINK)],
        [_btn("❌ إغلاق القائمة",callback_data="close_menu")]])

def build_vip_menu_text():
    return ("╭━━━ 💎 قائمة VIP الكاملة 💎 ━━━╮\n┃ 🔥 كل الخدمات متاحة 🔥\n╰━━━━━━━━━━━━━━━━━━━━━━━━━━╯\n\n"
        "🎯 الأزرار متاحة للوصول للخدمة مباشرة\n\n📌 ملاحظات:\n"
        "• 💧 السيولة و 📊 الفيوتشر يتطلبان كتابة الرمز\n"
        "• 📈 الصفقات النشطة تعرض الصفقات الحالية\n"
        "• 🔗 رابط الإحالة = +20 نقطة لكل مشترك\n"
        "• 📢 القناة المجانية للتنبيهات العامة\n\n"
        "╰━━━━━━━━━━━━━━━━━━━━━━━━━━╯")

def build_vip_page():
    return ("╭━━━ 💎 RYMA CRYPTO VIP 💎 ━━━╮\n┃ 🔥 حصري · جودة · أرباح 🔥\n╰━━━━━━━━━━━━━━━━━━━━━━━━━━╯\n\n"
        "✨ لماذا VIP؟\n\n🔥 💎✨ الفرصة الذهبية\n🔥 🎯 صفقة اليوم\n🔥 🎯 4 أهداف كاملة في جميع الإشارات (مجاني وVIP)\n"
        "🔥 📡 تتبع لحظي لـ TP + SL\n🔥 ⚡ تنبيهات فورية\n🔥 🚀 رادار النخبة (Alpha/Web3/DEX)\n"
        "🔥 🔮 رادار تنبؤي للانفجارات\n🔥 🐋 رادار الحيتان\n🔥 💧 رادار السيولة\n"
        "🔥 💥 رادار الانفجارات\n🔥 📉 رادار القيعان\n🔥 🔻 رادار الفرص الشورت\n"
        "🔥 ⭐ رادار عملات Alpha\n🔥 🕯️ كشف النماذج الفنية\n🔥 🤖 محرك Ryma متعدد الأطر + ML مساعد عند توفر نموذج مدرّب\n\n"
        "💎 3 باقات VIP متاحة\n💰 الأسعار عند الطلب\n\n"
        f"📞 للاستفسار والاشتراك: {CONTACT_LINK or CHANNEL_LINK}\n\n👇 للانضمام")

def build_admin_menu_text():
    return "👑 <b>قائمة أوامر الأدمن الكاملة</b>\n\nالأزرار متاحة للتنفيذ المباشر.\n"

def keyboard_admin_menu():
    multi_icon="✅" if is_multi_exchange() else "❌"
    return InlineKeyboardMarkup([
        [_btn("⚡ تشغيل النشر",callback_data="adm:/forcepost"),_btn("🧹 تفريغ الصفقات",callback_data="adm:/clearsignals")],
        [_btn("🛠 وضع الصيانة",callback_data="toggle_maintenance"),_btn(f"🌐 تعدد المنصات: {multi_icon}",callback_data="toggle_multi_exchange")],
        [_btn("💳 بطاقة النيون (يدوي)",callback_data="neon_card_manual")],
        [_btn("🔥 رادار الضجة",callback_data="hype_radar")],
        [_btn("🖼️ شارت النماذج (يدوي)",callback_data="patterns_chart_manual")],
        [_btn("📤 مشاركة صفقة اجتماعياً",callback_data="adm_args:share")],
        [_btn("💎✨ الفرصة الذهبية",callback_data="adm:/golden"),_btn("🎯 صفقة اليوم",callback_data="adm:/daily")],
        [_btn("⚡ رادار الفرص المبكرة",callback_data="adm:/radar")],
        [_btn("🤖 مسح AI للسوق",callback_data="adm:/cross"),_btn("🔍 تشخيص",callback_data="adm:/debug")],
        [_btn("📊 فحص السوق",callback_data="adm:/scan"),_btn("🔻 فرص شورت",callback_data="adm:/short")],
        [_btn("🔮 التنبؤ",callback_data="adm:/predict"),_btn("🐋 الحيتان",callback_data="adm:/whales")],
        [_btn("💥 الانفجارات",callback_data="adm:/explosions"),_btn("🚀 الصعود",callback_data="adm:/pump")],
        [_btn("📉 القيعان",callback_data="adm:/bottom"),_btn("🌱 فرص السبوت",callback_data="adm:/spot")],
        [_btn("🔻 شورت رادار",callback_data="adm:/shortsradar"),_btn("📋 خطة DCA/Grid",callback_data="adm:/plan")],
        [_btn("⭐ Alpha",callback_data="adm:/alpha"),_btn("🚀 رادار النخبة (Alpha Pro)",callback_data="adm:/alpha_v2")],
        [_btn("🕯️ فحص النماذج (تلقائي)",callback_data="adm:/patterns"),_btn("🧪 Backtest",callback_data="adm:/bt")],
        [_btn("🧪 Backtest TOP50",callback_data="adm:/bt50"),_btn("👥 المستخدمون",callback_data="adm:/users")],
        [_btn("💎 قائمة VIP",callback_data="adm:/viplist"),_btn("📈 إحصائيات",callback_data="adm:/stats")],
        [_btn("🗂 السجل",callback_data="adm:/history"),_btn("🎛 لوحة التحكم",callback_data="adm:/dashboard")],
        [_btn("📢 اختبار القنوات",callback_data="adm:/testchannels"),_btn("🗑 قائمة الحذف",callback_data="adm:/delist")],
        [_btn("🎁 إضافة نقاط",callback_data="adm_args:addpoints")],
        [_btn("💧 السيولة",callback_data="adm_args:liquidity"),_btn("📊 فيوتشر",callback_data="adm_args:futures")],
        [_btn("💲 أسعار",callback_data="adm_args:price"),_btn("🔎 لماذا",callback_data="adm_args:why")],
        [_btn("📝 نشر توصية",callback_data="adm_args:post"),_btn("➕ إضافة VIP",callback_data="adm_args:addvip")],
        [_btn("➖ إزالة VIP",callback_data="adm_args:removevip"),_btn("❌ إغلاق القائمة",callback_data="close_menu")]])

def build_admin_extras(res):
    trend_ar={"strong_up":"صاعد قوي","up":"صاعد","strong_down":"هابط قوي","down":"هابط","range":"عرضي","unknown":"—"}.get(res.get("trend",""),"—")
    lines=[f"📊 المؤشرات - {res['sym']}/{res['tf']}","",
        f"📈 RSI: {res['rsi']:.1f}",f"📊 ATR: {res['lv']['atr']:.4f}",
        f"📉 MACD: {res['macd']:.4f}",f"🎯 الاستراتيجية: {res['strategy']}",
        f"🏆 الدرجة: {res['grade']}",f"📊 اتجاه: {trend_ar}"]
    if res.get("candle"): lines.append(f"🕯 الشمعة: {res['candle']}")
    pats=res.get("patterns",[])
    if pats:
        lines.append(""); lines.append("🕯️ <b>النماذج الفنية:</b>")
        for p in pats[:4]:
            emoji="🟢" if p["bias"]=="bullish" else ("🔴" if p["bias"]=="bearish" else "⚪")
            tf_lbl=f" [{p.get('tf','').upper()}]" if p.get('tf') else ""
            lines.append(f"  {emoji} {p['name']}{tf_lbl}")
    lines.append("")
    for i,tp in enumerate(res['lv']['tps'],1): lines.append(f"🎯 هدف {i}: {tp['pct']}%")
    liq=futures_liquidations(res['sym'])
    if liq: lines.append(f"💥 تصفيات: شراء ${liq['long_liq']:,.0f} | بيع ${liq['short_liq']:,.0f}")
    return "\n".join(lines)


def active_signals(include_shadow=False):
    with store.lock:
        return [p for p in store.data["signals"] if p.get("state","open") in ("pending","open")
                and (include_shadow or not _is_shadow(p))]

def can_track(res):
    if res["sym"] in WEAK_COINS or in_cooldown(res["sym"]): return False
    act=active_signals()
    if len(act)>=MAX_OPEN: return False
    return not any(p["coin"]==res["sym"] for p in act)

def track_signal(res,shadow=False):
    sz=RISK_SIZE.get(res["grade"],0.02)
    tf=res.get("exec_tf") or res["tf"]          # SYS trades are managed on their own bars (4H, or 1D for the trend plan)
    if (res.get("factor_scores") or {}).get("trend") and not (res.get("factor_scores") or {}).get("setup_ok"): shadow=True    # grade-C watch reads are tracked as shadow only
    p=new_trade(res["sym"],tf,res["side"],res["lv"],res["bar_t"],res["grade"],"RADAR" if shadow else res["setup"],
                size_pct=sz,shadow=shadow)
    p["source"]=normalize_futures_source(res.get("source","binance_fut"))
    p["tier"]=res.get("tier","both"); p["trigger"]="TrendSpider" if res.get("trendspider_alert") else "Ryma"
    with store.lock: store.data["signals"].append(p); store.save("signals")
    return p

def _remember_free_post(message):
    if not message: return
    try:
        rec={"message_id":int(message.message_id),"created_at":now_s()}
        with store.lock:
            rows=store.data.setdefault("settings",{}).setdefault("free_channel_posts",[])
            rows.append(rec); store.data["settings"]["free_channel_posts"]=rows[-500:]
            store.save("settings")
    except Exception as ex: log.debug("remember free post: %s",ex)

async def publish(bot,res,vip=True,free=False,admin_copy=False,ids=None):
    """VIP keeps its chart card; FREE receives a clean text-only signal.
    ids (optional dict) receives the message_id of each posted card so the tracker can EDIT it in place."""
    if res.get("wait"): return []
    sent=[]
    if vip and VIP_CHANNEL_ID:
        try:
            vmsg=await bot.send_message(VIP_CHANNEL_ID,caption_vip_ar(res)[:4000],
                parse_mode=ParseMode.HTML,protect_content=PROTECT,link_preview_options=NO_PREVIEW)
            if ids is not None: ids["vip_msg_id"]=int(vmsg.message_id)
            sent.append("VIP_SIGNAL")
        except Exception as e: log.warning("vip signal: %s",e)
    if free and CHANNEL_ID:
        try:
            # Channel publications always show all four targets; the 2-target FREE limit is analysis-only.
            msg=await bot.send_message(CHANNEL_ID,caption_vip_ar(res)[:4000],
                parse_mode=ParseMode.HTML,protect_content=PROTECT,link_preview_options=NO_PREVIEW)
            _remember_free_post(msg)
            if ids is not None: ids["free_msg_id"]=int(msg.message_id)
            sent.append("FREE_SIGNAL")
        except Exception as e: log.warning("free signal: %s",e)
    if admin_copy and ADMIN_ID:
        try: await bot.send_message(ADMIN_ID,build_copy_post(res)[:4000],parse_mode=ParseMode.HTML,link_preview_options=NO_PREVIEW)
        except Exception as ex: log.debug("admin copy: %s",ex)
    return sent


# ======================= RC7: two-tier channel model (FREE = B/C · VIP = A + selected B) =======================
_vip_b_day={"d":"","n":0}   # legacy in-memory name (unused since RC8: counters persist in store.settings.day_counters)
def _utc_day(): return dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d")
def day_counter(name):
    """Daily counter persisted in the store (Gist/local file), so a Railway restart cannot zero it."""
    with store.lock:
        c=(store.data.get("settings",{}) or {}).get("day_counters") or {}
        return int(c.get(name,0)) if c.get("day")==_utc_day() else 0
def day_counter_inc(name,n=1):
    with store.lock:
        st=store.data.setdefault("settings",{}); c=st.get("day_counters") or {}
        if c.get("day")!=_utc_day(): c={"day":_utc_day()}
        c[name]=int(c.get(name,0))+int(n); st["day_counters"]=c; store.save("settings")
        return c[name]
def _daily_has_room(tier):
    if tier in ("vip","both") and day_counter("vip")>=VIP_MAX_PER_DAY and tier=="vip": return False
    if tier in ("free","both") and day_counter("free")>=FREE_MAX_PER_DAY and tier=="free": return False
    return True
TIER_LABEL={"A+":"⭐ صفقة قوية A+","A":"⭐ صفقة قوية A","B":"🔹 فرصة B","C":"👁 صفقة مراقبة C"}

def _lv_with_n_tps(lv,n):
    """Copy of the levels with the first n targets only; fractions re-normalised so they still sum to 1."""
    tps=[dict(t) for t in lv["tps"][:n]]
    tot=sum(float(t.get("frac",0)) for t in tps) or 1.0
    for t in tps: t["frac"]=round(float(t.get("frac",0))/tot,4)
    out=dict(lv); out["tps"]=tps; return out

def route_tier(res):
    """A/A+ -> VIP only · B -> FREE (and VIP too for the best few per day) · C -> FREE only."""
    g=res.get("grade","C")
    if g in ("A+","A"): return "vip"
    if g=="B":
        if VIP_CHANNEL_ID and day_counter("vip_b")<VIP_B_PER_DAY and float(res.get("score",0))>=VIP_B_MIN_SCORE: return "both"
    return "free"

def _ts_lines(res):
    ta=res.get("trendspider_alert")
    if not ta: return []
    nm=str(ta.get("strategy") or "").strip()
    out=["🔔 المحفّز: TrendSpider"+(f" · {nm}" if nm else "")]
    conf={"full":"✅ تأكيد Ryma: نظام SYS على 2H يؤكد الإشارة",
          "partial":"🟡 تأكيد Ryma: جزئي — الاتجاه متوافق والمحفّز من TrendSpider",
          "none":"⚪ تأكيد Ryma: بدون — إشارة TrendSpider منفردة، خفّض الحجم"}.get(res.get("ts_confirm"))
    if conf: out.append(conf)
    return out

def _signal_caption(res, tier="vip"):
    lv=res["lv"]; sym=res["sym"]; side=res["side"]
    word="LONG" if side==1 else "SHORT"
    lines=[f"{'🟢' if side==1 else '🔴'} <b>{word}</b> · <b>#{sym}/USDT</b>", "",
           f"➡️ Entry: <code>{fmt(lv['entry'])}</code>"]
    limit=FREE_TP_COUNT if tier=="free" else VIP_TP_COUNT
    for i,tp in enumerate((lv.get("tps") or [])[:limit],1):
        mark=" ✅" if tp.get("hit") else ""
        lines.append(f"🎯 Target {i}: <code>{fmt(tp['px'])}</code>{mark}")
    lines.append(f"🛑 Stop Loss: <code>{fmt(lv['sl'])}</code>")
    if tier=="free" and res.get("free_mirror"):
        lines += ["", "🔁 نسخة مجانية من إشارة VIP"]
    lines += ["", RISK_WARNING_AR]
    return "\n".join(lines)

def caption_free_ar(res):
    return _signal_caption(res,"free")

def caption_vip_ar(res):
    return _signal_caption(res,"vip")

def vip_result_teaser(coin,side,e,trade):
    """FREE-channel post about a VIP trade: coin, direction and outcome only (never entry/levels). Losses are always included."""
    k=e["kind"]; n=len(trade.get("tps") or []); hits=sum(1 for t in (trade.get("tps") or []) if t.get("hit"))
    d="🟢 LONG" if side==1 else "🔴 SHORT"
    if k=="TP": head=f"✅ تحقق الهدف {e.get('j')} من {n}"
    elif k=="SL": head="🛑 ضربت وقف الخسارة"
    elif k=="BE": head="🔒 أُغلقت عند التعادل"+(" بعد تحقق هدف" if hits else "")
    elif k=="TRAIL": head="🔁 أُغلقت بالوقف المتحرك"
    else: head="⏱ أُغلقت بانتهاء المدة"
    lines=["💎 <b>نتيجة صفقة VIP</b>","",f"#{coin}/USDT · {d}",head]
    if trade.get("state")=="closed" and trade.get("R") is not None:
        lines.append(f"📊 النتيجة النهائية: <b>{float(trade['R']):+.2f}R</b> · الأهداف المحققة {hits}/{n}")
    lines+=["","👀 الدخول والمستويات قبل تحققها تُنشر في VIP فقط — للاشتراك تواصل معنا.",RISK_WARNING_AR]
    return "\n".join(lines)

async def _send_photo_safe(bot,chat,data):
    try: await bot.send_photo(chat,io.BytesIO(data),protect_content=PROTECT)
    except Exception as ex: log.warning("result photo %s: %s",chat,str(ex)[:80])

def live_card_view(trade):
    """Rebuild the card from the stored trade so hit targets carry ✅ and a closed trade shows its outcome."""
    lv={"entry":trade.get("fill") or trade.get("entry"),"sl":trade.get("sl"),
        "tps":[dict(t) for t in (trade.get("tps") or [])]}
    return {"sym":trade.get("coin","?"),"side":int(trade.get("side",1)),"lv":lv,"free_mirror":False}

def live_card_caption(trade,tier="vip"):
    view=live_card_view(trade)
    text=_signal_caption(view,tier)
    res=str(trade.get("result") or "") if trade.get("state") not in ("open","pending") else ""
    if res:
        outcome={"SL":"🛑 أُغلقت عند وقف الخسارة","BE":"🔒 أُغلقت عند التعادل","TRAIL":"🔁 أُغلقت بالوقف المتحرك","TIME":"⏱ أُغلقت بانتهاء المدة"}.get(res,"✅ أُغلقت")
        if res=="TP": outcome="✅ اكتملت الأهداف"
        text=text.replace(RISK_WARNING_AR,f"<b>{outcome}</b>\n\n"+RISK_WARNING_AR)
    return text

async def _edit_signal_card(bot,chat_id,msg_id,text):
    try:
        await bot.edit_message_text(text,chat_id=chat_id,message_id=int(msg_id),parse_mode=ParseMode.HTML,
            protect_content=PROTECT,link_preview_options=NO_PREVIEW)
        return True
    except Exception as ex:
        if "not modified" not in str(ex).lower(): log.warning("card edit %s: %s",msg_id,str(ex)[:100])
        return False

async def _announce_event(bot,coin,tf,side,e,R,trade):
    """Target/stop updates EDIT the existing card in place (no repeated messages).
    Trades without stored message ids (older trades) fall back to the previous text update."""
    tier=trade.get("tier","both"); k=e["kind"]; j=int(e.get("j") or 0)
    if k=="TP":
        hits=[i for i,tp in enumerate(trade.get("tps") or [],1) if tp.get("hit")]
        if not hits or j not in hits: return
    if k not in ("TP","SL"): return
    to_vip=tier in ("vip","both")
    to_free=(tier=="free") or bool(trade.get("free_mirror_published"))
    if to_vip and VIP_CHANNEL_ID:
        if trade.get("vip_msg_id"):
            await _edit_signal_card(bot,VIP_CHANNEL_ID,trade["vip_msg_id"],live_card_caption(trade,"vip"))
        else:
            msg=event_text(coin,tf,side,e,R,"vip",trade=trade)
            if msg:
                try: await bot.send_message(VIP_CHANNEL_ID,msg,parse_mode=ParseMode.HTML,protect_content=PROTECT,link_preview_options=NO_PREVIEW)
                except Exception as ex: log.warning("VIP trade update: %s",str(ex)[:100])
    if to_free and CHANNEL_ID:
        if trade.get("free_msg_id"):
            await _edit_signal_card(bot,CHANNEL_ID,trade["free_msg_id"],live_card_caption(trade,"free"))
        else:
            msg=free_event_text(coin,tf,side,e,R,trade)
            if msg:
                try: await bot.send_message(CHANNEL_ID,msg,parse_mode=ParseMode.HTML,protect_content=PROTECT,link_preview_options=NO_PREVIEW)
                except Exception as ex: log.warning("FREE trade update: %s",str(ex)[:100])

# One process-wide, symbol-level publication reservation. Prevents LONG/SHORT races
# when the autoposter, TrendSpider worker, or an admin command try to publish together.
_PUBLISH_RESERVATION_LOCK = threading.RLock()
_PUBLISHING_SYMBOLS = set()

def _reserve_symbol_publication(res):
    sym=str(res.get("sym","")).upper()
    if not sym: return False, "رمز العملة غير صالح"
    with _PUBLISH_RESERVATION_LOCK:
        if sym in _PUBLISHING_SYMBOLS:
            return False, "توجد محاولة نشر جارية لنفس العملة"
        # Re-check all durable gates while holding the reservation lock.
        why=_post_block_reason(res)
        if why: return False, why
        _PUBLISHING_SYMBOLS.add(sym)
        return True, None

def _release_symbol_publication(res):
    sym=str(res.get("sym","")).upper()
    with _PUBLISH_RESERVATION_LOCK:
        _PUBLISHING_SYMBOLS.discard(sym)

def _queue_free_mirror(res,trade):
    """Persist a 15-minute FREE copy so Railway restarts do not lose scheduled posts."""
    if not CHANNEL_ID or not trade: return
    payload={k:res.get(k) for k in ("sym","side","tf","source","grade","score","setup","bar_t","lv")}
    item={"trade_id":trade.get("id"),"due_at":now_s()+FREE_MIRROR_DELAY_SECONDS,
          "payload":payload,"state":"pending","attempts":0}
    with store.lock:
        q=store.data.setdefault("settings",{}).setdefault("free_mirror_queue",[])
        if not any(x.get("trade_id")==item["trade_id"] for x in q): q.append(item)
        trade["free_mirror_published"]=False
        store.save("settings","signals")

async def free_mirror_loop(app):
    """Send due FREE mirrors once; skip stale closed trades and recover pending items after restart."""
    await asyncio.sleep(8)
    while True:
        try:
            with store.lock:
                q=store.data.setdefault("settings",{}).setdefault("free_mirror_queue",[])
                due=[dict(x) for x in q if x.get("state")=="pending" and int(x.get("due_at",0))<=now_s()]
            for item in due:
                trade_id=item.get("trade_id")
                with store.lock:
                    trade=next((p for p in store.data["signals"] if p.get("id")==trade_id),None)
                    trade_copy=dict(trade) if trade else None
                if not trade_copy:
                    state="skipped"
                elif trade_copy.get("state") not in ("open","pending"):
                    try:
                        result_kind={"SL":"SL","TP":"TP","BE":"BE","TRAIL":"TRAIL","TIME":"TIME"}.get(trade_copy.get("result"),"TIME")
                        hit_count=sum(1 for tp in (trade_copy.get("tps") or []) if tp.get("hit"))
                        await notify_free(app.bot,vip_result_teaser(trade_copy.get("coin","?"),trade_copy.get("side",1),{"kind":result_kind,"j":max(1,hit_count)},trade_copy))
                    except Exception: pass
                    state="skipped"
                else:
                    payload=dict(item.get("payload") or {})
                    lv=dict(payload.get("lv") or {})
                    lv["entry"]=trade_copy.get("fill") or trade_copy.get("entry") or lv.get("entry")
                    lv["sl"]=trade_copy.get("sl",lv.get("sl"))
                    lv["tps"]=[dict(x) for x in (trade_copy.get("tps") or lv.get("tps") or [])[:VIP_TP_COUNT]]
                    payload["lv"]=lv; payload["free_mirror"]=True
                    payload["tier"]="free"
                    mirror_ids={}
                    sent=await publish(app.bot,payload,vip=False,free=True,admin_copy=False,ids=mirror_ids)
                    if _sent_ok(sent,"FREE_"):
                        with store.lock:
                            for p0 in store.data["signals"]:
                                if p0.get("id")==trade_id:
                                    p0["free_mirror_published"]=True
                                    if mirror_ids.get("free_msg_id"): p0["free_msg_id"]=mirror_ids["free_msg_id"]
                            store.save("signals")
                        day_counter_inc("free")
                        state="sent"
                    else:
                        state="retry"
                with store.lock:
                    q2=store.data.setdefault("settings",{}).setdefault("free_mirror_queue",[])
                    for x in q2:
                        if x.get("trade_id")==trade_id and x.get("state")=="pending":
                            if state=="retry":
                                x["attempts"]=int(x.get("attempts",0))+1
                                if x["attempts"]>=12: x["state"]="failed"
                                else: x["due_at"]=now_s()+300
                            else: x["state"]=state
                    store.save("settings")
                try: await asyncio.to_thread(store.flush)
                except Exception: pass
        except asyncio.CancelledError: raise
        except Exception: log.exception("free mirror queue")
        await asyncio.sleep(10)

def _refresh_entry_for_publish(res):
    """Refresh the actual Futures quote immediately before posting; rebuild entry/SL/TP from that quote.
    Reject stale signals and entries that have already chased too far from the closed signal candle."""
    if res.get("trendspider_alert"):
        return True, None
    try:
        lv=dict(res.get("lv") or {})
        sym=str(res.get("sym") or "").upper()
        side=int(res.get("side") or 0)
        tf=str(res.get("tf") or SYS_TF)
        if not sym or side not in (-1,1) or not lv:
            return False, "بيانات الدخول غير مكتملة"
        bar_end=int(res.get("bar_t") or 0)+TF_MS.get(tf,TF_MS["4h"])
        age_min=(time.time()*1000-bar_end)/60000.0
        if age_min<0 or age_min>SIGNAL_MAX_AGE_MIN:
            return False, f"الإشارة قديمة ({age_min:.1f} دقيقة بعد إغلاق الشمعة)"
        source=normalize_futures_source(res.get("source","binance_fut"))
        price,actual_source=live_price(sym,source)
        if not price or not np.isfinite(price) or price<=0:
            return False, "تعذر جلب سعر Futures حي قبل النشر"
        # Never build an entry from a quote on an unrelated market type/venue.
        if not actual_source or not str(actual_source).endswith(("_fut","_usdm","_linear_swap")):
            return False, "مصدر السعر الحي غير صالح لعقود Futures"
        frame=res.get("df")
        signal_close=float(res.get("signal_close") or (frame["close"].iloc[-1] if frame is not None and len(frame) else 0))
        atr=float(lv.get("atr") or 0)
        if signal_close<=0 or atr<=0:
            return False, "بيانات شمعة الإشارة أو ATR غير متاحة"
        drift=(float(price)-signal_close)*side/atr
        if not (-DRIFT_AGAINST_ATR<=drift<=DRIFT_CHASE_ATR):
            return False, f"إلغاء الدخول: السعر تحرك {abs(drift):.2f}×ATR {'عكس' if drift<0 else 'مع'} اتجاه الصفقة؛ الدخول لم يعد مناسباً"
        prm=sys_params()
        atr1=lv.get("atr_1h")
        ctx=None
        if prm.get("mode")=="dyn":
            raw=(res.get("ai_context") or {}).get("_df_4h")
            if raw is not None and len(raw):
                try: ctx=sys_dyn_context(sys_add_ind(raw),-1)
                except Exception as ex: log.debug("entry refresh context %s: %s",sym,ex)
        new_lv=sys_levels(float(price),side,atr,prm,atr_1h=atr1,ctx=ctx)
        if new_lv.get("mode")=="dyn" and float(new_lv.get("stop_pct",0))>DYN_MAX_STOP_PCT:
            return False, "إلغاء الدخول: الوقف المطلوب أصبح واسعاً بعد تحديث السعر"
        res["lv"]=new_lv
        res["price"]=float(price)
        res["source"]=actual_source
        res["entry_ok"]=True
        res["entry_drift_atr"]=round(float(drift),2)
        res["entry_refreshed_at"]=int(time.time()*1000)
        return True, None
    except Exception as ex:
        log.exception("entry refresh failed %s",res.get("sym"))
        return False, f"تعذر تحديث الدخول قبل النشر: {str(ex)[:100]}"

async def dispatch_signal(bot,res,admin_copy=True):
    """VIP publishes first; matching FREE copy is durably queued for 15 minutes later."""
    res=dict(res)
    tier=route_tier(res)
    fresh,refresh_reason=_refresh_entry_for_publish(res)
    if not fresh:
        log.info("signal withheld before publish %s: %s",res.get("sym"),refresh_reason)
        return tier,[],False,res
    reserved,reason=_reserve_symbol_publication(res)
    if not reserved:
        log.warning("signal publish blocked %s %s: %s",res.get("sym"),"LONG" if int(res.get("side",1))>0 else "SHORT",reason)
        return tier,[],False,res
    try:
        if tier in ("vip","both"):
            # Track the trade as VIP; FREE receives its own delayed mirror, not an immediate duplicate.
            res["tier"]="vip"
            ids={}
            sent=await publish(bot,res,vip=True,free=False,admin_copy=admin_copy,ids=ids)
            vip_ok=_sent_ok(sent,"VIP_")
            if not vip_ok: return tier,sent,False,res
            if tier in ("vip","both"): day_counter_inc("vip")
            if tier=="both": day_counter_inc("vip_b")
            tracked=_mark_posted(res)
            if ids.get("vip_msg_id"):
                with store.lock:
                    for p0 in store.data["signals"]:
                        if p0.get("id")==tracked.get("id"): p0["vip_msg_id"]=ids["vip_msg_id"]
                    store.save("signals")
            _queue_free_mirror(res,tracked)
            try: await asyncio.to_thread(store.flush)
            except Exception as _ex: log.debug("counter flush: %s",_ex)
            return tier,sent,True,res
        # C/ordinary FREE-only signals are published immediately, without a VIP mirror.
        res["tier"]="free"
        res["lv"]=_lv_with_n_tps(res["lv"],VIP_TP_COUNT)
        sent=await publish(bot,res,vip=False,free=True,admin_copy=admin_copy)
        free_ok=_sent_ok(sent,"FREE_")
        if free_ok:
            day_counter_inc("free")
            _mark_posted(res)
            try: await asyncio.to_thread(store.flush)
            except Exception as _ex: log.debug("counter flush: %s",_ex)
        return tier,sent,free_ok,res
    finally:
        _release_symbol_publication(res)

def _trendspider_signal(alert):
    """TrendSpider decides direction and timing. Ryma contributes the price, ATR-based levels and a confluence grade:
    A/B = the SYS system for that side confirms on 4H (full) · B/C = direction agrees but SYS conditions incomplete (partial) · C = SYS neutral/against (none).
    A confirmed Ryma opportunity in the OPPOSITE direction vetoes the alert."""
    sym=alert["symbol"]; side=int(alert["side"])
    if sym in WEAK_COINS or sym in EXCLUDE_TICKERS: return None
    base=get_analysis(sym,True)
    if not base or not base.get("lv") or base.get("wait"):
        log.info("TrendSpider alert skipped: no usable Ryma analysis for %s",sym); return None
    agree=int(base.get("side",0))==side
    if not agree and base.get("opportunity"):
        log.info("TrendSpider alert vetoed: Ryma has a confirmed opposite opportunity on %s",sym); return None
    price=float(base["price"]); atr=float(base["lv"].get("atr") or 0.0)
    if price<=0: return None
    lv=base["lv"] if agree else sys_levels(price,side,atr if atr>0 else None)
    if agree and base.get("opportunity"):
        grade=base.get("grade","B"); grade=grade if grade in ("A+","A","B") else "B"; confirm="full"
    elif agree:
        grade="B" if float(base.get("score",0))>=7 else "C"; confirm="partial"
    else:
        grade="C"; confirm="none"
    res=dict(base)
    res.update(side=side,lv=lv,grade=grade,rank={"A+":2,"A":2,"B":1,"C":0}[grade],opportunity=True,forced=False,
               setup="TS",strategy="TrendSpider",ts_confirm=confirm,
               trendspider_alert={"id":alert["id"],"timestamp":alert["timestamp"],"strategy":alert.get("strategy","")})
    return res

def build_market_summary(symbols):
    now_ts=dt.datetime.now().strftime("%Y-%m-%d %H:%M")
    lines=["📊 تنبيهات السوق",f"🕐 {now_ts}","━━━━━━━━━━━━━━━━",""]
    ok_count=0
    for s in symbols:
        try:
            price,ch24,ch7=ticker_change(s)
            if price<=0: continue
            lines.append(f"💠 {s} — {fmt(price)}")
            lines.append(f"{'🔺' if ch24 >= 0 else '🔻'} 24h: {ch24:+.2f}%")
            lines.append(f"{'🔺' if ch7 >= 0 else '🔻'} 7d: {ch7:+.2f}%")
            lines.append(""); ok_count+=1
        except Exception: continue
    if ok_count==0: return None
    lines.append(f"📣 {CHANNEL_LINK}")
    return "\n".join(lines)


def pick_short_opportunities(n=5):
    syms=top_symbols(50); rows=[]
    for s in syms[:40]:
        r=short_radar(s)
        if r: rows.append((s,r))
    rows.sort(key=lambda x:-x[1].get("score",0))
    return rows[:n]

_free_day={"d":"","n":0}
_vip_day={"d":"","n":0}


def _signal_fresh(r):
    """4H signals are published only shortly after their bar closed, so the live entry is close to the backtest entry (next bar open)."""
    lv=r.get("lv") or {}
    if r.get("trendspider_alert") or lv.get("mode") not in ("dyn","swing"): return True
    try: bar_end=int(r["bar_t"])+TF_MS.get(r.get("tf",SYS_TF),TF_MS["4h"])
    except Exception: return True
    return (time.time()*1000-bar_end)<=SIGNAL_MAX_AGE_MIN*60000

def _post_block_reason(r,active=None):
    key=f"{r['sym']}:{r['tf']}:{r['bar_t']}"
    with store.lock: already=key in store.data["posted"]
    if already: return "نُشرت نفس شمعة الإشارة سابقاً"
    if not _signal_fresh(r): return "انتهت نافذة صلاحية الإشارة"
    if recently_posted(r["sym"],6): return "تكرار: نُشرت العملة خلال آخر 6 ساعات"
    if in_cooldown(r["sym"]): return "العملة في فترة تهدئة"
    act=active if active is not None else active_signals()
    if len(act)>=MAX_OPEN: return f"بلغ حد الإشارات المفتوحة {MAX_OPEN}"
    sym=str(r.get("sym","")).upper()
    # Include shadow/watch records too: they must not permit the opposite side to publish
    # on the same coin while a previous signal is still being tracked.
    with store.lock:
        same_coin_open=any(
            str(p.get("coin","")).upper()==sym and p.get("state","open") in ("pending","open")
            for p in store.data.get("signals",[])
        )
    if same_coin_open or any(str(p.get("coin","")).upper()==sym for p in act):
        return "توجد إشارة سابقة مفتوحة لنفس العملة (يُمنع LONG/SHORT المتعاكس)"
    return None

def _can_post(r):
    return _post_block_reason(r) is None

def _mark_posted(r):
    key=f"{r['sym']}:{r['tf']}:{r['bar_t']}"
    tracked=track_signal(r)
    with store.lock:
        store.data["posted"][key]=now_s()
        cut=now_s()-14*DAY
        store.data["posted"]={k:v for k,v in store.data["posted"].items() if v>cut}
        store.save("posted")
    return tracked


def _sent_ok(sent,prefix):
    """publish() returns tags like VIP_TEXT / FREE_CHART; the old code compared them to "VIP"/"FREE" and never matched."""
    return any(str(x).startswith(prefix) for x in (sent or []))

def _grade_ok(g): return g in ("A+","A","B") or (g=="C" and ALLOW_C_POSTS)

_VOL_CACHE={"t":0.0,"m":{}}
_OKX_VOL_CACHE={"t":0.0,"m":{}}
def okx_swap_volumes():
    """FALLBACK 24h USDT-margined swap volume from OKX public tickers (cached 10 min). Used when Binance is unreachable from the host (HTTP 403/451 geo-blocks are common on cloud IPs)."""
    if time.time()-_OKX_VOL_CACHE["t"]>600 and _OKX_VOL_CACHE["m"]: return _OKX_VOL_CACHE["m"]
    try:
        r=requests.get("https://www.okx.com/api/v5/market/tickers",params={"instType":"SWAP"},timeout=15)
        if r.status_code!=200: return _OKX_VOL_CACHE["m"] or None
        out={}
        for t in (r.json().get("data") or []):
            inst=str(t.get("instId",""))
            if not inst.endswith("-USDT-SWAP"): continue
            # OKX SWAP: volCcy24h is in BASE currency (coins); convert to USDT so it matches MIN_SIGNAL_VOL_USDT's unit
            out[inst.split("-")[0].upper()]=float(t.get("volCcy24h") or 0)*float(t.get("last") or 0)
        if out: _OKX_VOL_CACHE.update(t=time.time(),m=out)
        return out or _OKX_VOL_CACHE["m"] or None
    except Exception:
        return _OKX_VOL_CACHE["m"] or None

def vol24_usdt(sym):
    """24h USDT-M linear Futures quote volume: Binance, then OKX, then the configured Futures fallback venues."""
    base=str(sym).upper().split("/")[0]
    if time.time()-_VOL_CACHE["t"]>600 or not _VOL_CACHE["m"]:
        rows=all_futures_ticker_rows()
        if rows: _VOL_CACHE.update(t=time.time(),m={x["symbol"].upper():float(x["volume"]) for x in rows})
    v=_VOL_CACHE["m"].get(base)
    if v is None:
        okx=okx_swap_volumes()
        if okx:
            v=okx.get(base)
            if v is not None: _VOL_CACHE["m"][base]=float(v)
    # If Binance and OKX are unavailable, read the quote-turnover from an actual USDT linear swap.
    if v is None:
        for label,exchange_id,options in _V10_FUTURE_EXCHANGES:
            try:
                ex=_v10_get_futures_exchange(exchange_id,options)
                market_symbol=_v10_linear_swap_symbol(ex,base)
                with _v10_futures_locks[exchange_id]: ticker=ex.fetch_ticker(market_symbol)
                info=ticker.get("info") or {}
                last=float(ticker.get("last") or ticker.get("close") or info.get("lastPrice") or 0.0)
                qv=ticker.get("quoteVolume")
                if qv is None:
                    for key in ("turnover24h","quoteVolume","usdtVolume","quote_volume","turnoverOf24h"):
                        raw=info.get(key)
                        if raw not in (None,""):
                            qv=float(raw); break
                if qv is None:
                    raw=info.get("volCcy24h") or info.get("volume24h") or info.get("volume")
                    qv=float(raw)*last if raw not in (None,"") and last>0 else None
                if qv is not None and float(qv)>0:
                    v=float(qv); _VOL_CACHE["m"][base]=v
                    log.info("24h Futures volume fallback %s via %s: %.0f USDT",base,label,v)
                    break
            except Exception as _ex:
                log.debug("24h Futures volume %s via %s: %s",base,label,_ex)
    return float(v) if v is not None else None

def _publish_block_reason(r):
    """Return the exact hard publication-gate blocker; None means pass."""
    if r.get("degraded") and not ALLOW_DEGRADED_SOURCE: return "مصدر Futures احتياطي غير مسموح"
    if r.get("entry_ok") is False: return "الدخول غير صالح/تجاوز حد الانحراف"
    v=vol24_usdt(r["sym"])
    if v is None: return "حجم Futures خلال 24h غير متاح"
    if v<MIN_SIGNAL_VOL_USDT: return f"حجم Futures أقل من ${MIN_SIGNAL_VOL_USDT:,.0f}"
    return None

def _publishable(r):
    """Hard publication gates: linear Futures source, >=$50k 24h volume, and valid entry."""
    return _publish_block_reason(r) is None

def _autopost_scan_universe(limit=500):
    """Same Futures-only universe and +/-10% mover priority for live autopost and read-only /diag."""
    base=trend_universe(500)
    try:
        gainers,losers=get_top_movers()
        mover_rows=[x for x in (gainers+losers)
                    if abs(float(x.get("change",0) or 0))>=DAILY_MIN_CHANGE
                    and float(x.get("volume",0) or 0)>=DAILY_MIN_VOLUME]
    except Exception as ex:
        log.warning("daily Futures movers unavailable: %s",ex); mover_rows=[]
    mover_change={str(x["symbol"]).upper():float(x.get("change",0) or 0) for x in mover_rows}
    symbols=list(dict.fromkeys([str(x["symbol"]).upper() for x in mover_rows]+[str(x).upper() for x in base]))
    return symbols[:max(1,int(limit))],mover_change,mover_rows

async def run_autopost(bot):
    log.info("run_autopost: بدء المسح")
    # Daily Futures momentum first: +10% gainers receive priority; -10% movers remain visible for SHORT setups.
    scan_syms,mover_change,mover_rows=await asyncio.to_thread(_autopost_scan_universe,500)
    log.info("run_autopost: Futures scan=%d | movers(+/-10%%)=%d | volume_floor=$%.0f",len(scan_syms),len(mover_rows),MIN_SIGNAL_VOL_USDT)
    results=await asyncio.to_thread(scan_sync,scan_syms)
    # Publish confirmed setups and C-grade forming alerts; C alerts are clearly marked as watch/higher-risk.
    cands=[r for r in results if (r.get("opportunity") or (ALLOW_C_POSTS and _sys_forming(r))) and _grade_ok(r["grade"])
           and r["sym"] not in WEAK_COINS and r["sym"] not in EXCLUDE_TICKERS and _publishable(r)]
    if len(active_signals())>=MAX_OPEN:
        log.warning(f"MAX_OPEN {len(active_signals())}/{MAX_OPEN}"); return dict(vip=0,free=0,total=0)
    def _priority(r):
        side=1 if int(r.get("side",1))>0 else -1
        ch=mover_change.get(str(r.get("sym","")).upper(),0.0)
        momentum_match=int(abs(ch)>=DAILY_MIN_CHANGE and ch*side>0)
        daily_bias=int((r.get("trends") or {}).get("1d",0) or 0)
        daily_match=int(daily_bias==side)
        # First: daily momentum in the same direction; second: daily trend alignment;
        # then signal grade/score. A +10% move is priority, never an automatic entry.
        return (-momentum_match,-daily_match,-{"A+":3,"A":2,"B":1,"C":0}.get(r["grade"],0),-r.get("score",0),-r["rank"])
    order=sorted(cands,key=_priority)
    vip_n=free_n=posted=0
    for r in order:
        tier=route_tier(r)
        if tier in ("vip","both") and (vip_n>=VIP_POSTS_PER_CYCLE or day_counter("vip")>=VIP_MAX_PER_DAY):
            if tier=="vip": continue
        if tier in ("free","both") and (free_n>=FREE_POSTS_PER_CYCLE or day_counter("free")>=FREE_MAX_PER_DAY):
            if tier=="free": continue
        if not _can_post(r): continue
        ch=mover_change.get(str(r.get("sym","")).upper(),0.0)
        if abs(ch)>=DAILY_MIN_CHANGE:
            direction="صاعد" if ch>0 else "هابط"
            r.setdefault("reasons",[]).append(f"زخم يومي: تغير 24 ساعة {ch:+.2f}% ({direction})")
        try: tier,sent,ok,_r=await dispatch_signal(bot,r,admin_copy=False)
        except Exception as ex:
            log.exception("autopost dispatch exception %s: %s",r.get("sym"),ex)
            continue
        if not ok:
            log.warning("autopost not sent %s %s grade=%s tier=%s sent=%s | check channel IDs / Telegram permissions",r.get("sym"),"LONG" if int(r.get("side",1))>0 else "SHORT",r.get("grade"),tier,sent)
        if ok:
            posted+=1
            if tier in ("vip","both"): vip_n+=1
            if tier in ("free","both"): free_n+=1
            await asyncio.sleep(1.0)
    log.info(f"run_autopost: VIP={vip_n}, FREE={free_n}")
    return dict(vip=vip_n,free=free_n,total=posted)

def build_promo_post():
    lines=["💎✨ <b>لماذا نتداول على هذه المنصات؟</b> ✨💎","━━━━━━━━━━━━━━━━━━━━━","","🚀 <b>مزايا المنصات المعتمدة:</b>",""]
    for key,(name,url) in REFERRAL_LINKS.items():
        lines+=[f"🔗 <b>{name}</b>",f"   <a href='{url}'>سجّل الآن واحصل على مكافآت</a>",""]
    lines+=["━━━━━━━━━━━━━━━━━━━━━","✅ رسوم منخفضة","✅ سيولة عالية",
        "✅ عقود فيوتشر احترافية","✅ دعم فني 24/7","",
        "🎁 <b>للحصول على تجربة مجانية:</b> اكتب كلمة (تجربة) في الردود","",
        RISK_WARNING_AR,f"👤 {BRAND}"]
    return "\n".join(lines)

async def autopost_loop(app):
    await asyncio.sleep(20)
    while True:
        try:
            now=time.time()
            nxt=(int(now//CYCLE_AUTOPOST)+1)*CYCLE_AUTOPOST
            await asyncio.sleep(max(5,nxt-now))
            if RYMA_AUTOPOST: await run_autopost(app.bot)
        except asyncio.CancelledError: raise
        except Exception: log.exception("autopost")
        await asyncio.sleep(60)

def render_result_card(coin,tf,side,e,trade):
    kind=e["kind"]
    titles={"TP":f"TARGET {e.get('j',1)} HIT","SL":"STOP LOSS HIT","BE":"BREAKEVEN EXIT",
            "TRAIL":"TRAILING EXIT","TIME":"TIME EXIT"}
    rr=trade.get("R"); closed=trade.get("state")=="closed" and rr is not None
    good=(kind=="TP") or (closed and rr>0)
    accent="#00ff9c" if good else "#ff4d6d"
    fig=_new_fig(12,6.4,"#050a10")
    ax=fig.add_axes([0,0,1,1]); ax.set_xlim(0,1); ax.set_ylim(0,1); ax.axis("off")
    ax.add_patch(FancyBboxPatch((0.012,0.02),0.976,0.96,boxstyle="round,pad=0,rounding_size=0.03",
                                fc="#0b1220",ec=accent,lw=2.2,zorder=1))
    glow=[pe.withStroke(linewidth=6,foreground=accent,alpha=0.18),pe.Normal()]
    ax.text(0.5,0.84,"RYMA CRYPTO  ·  RESULT",ha="center",va="center",color=accent,fontsize=22,fontweight="bold",zorder=4,path_effects=glow)
    ax.text(0.5,0.68,f"{coin}/USDT  ·  {'LONG' if side==1 else 'SHORT'}  ·  {tf.upper()}",ha="center",va="center",color="#e2e8f0",fontsize=20,fontweight="bold",zorder=4)
    ax.text(0.5,0.50,titles.get(kind,kind),ha="center",va="center",color=accent,fontsize=36,fontweight="bold",zorder=4,path_effects=glow)
    lines=[]
    if kind=="TP": lines.append(f"Move: {float(e.get('pct',0)):+.2f}%  ("+("level reached, trade still open" if e.get("info") else "partial exit")+")")
    if closed: lines.append(f"Result: {rr:+.2f} R")
    for k,line in enumerate(lines):
        ax.text(0.5,0.32-0.08*k,line,ha="center",va="center",color="#e2e8f0",fontsize=18,zorder=4)
    ax.text(0.5,0.08,f"Source: {display_source(trade.get('source', 'binance_fut'))}  ·  Trading involves risk  ·  Not financial advice",
            ha="center",va="center",color="#64748b",fontsize=10,zorder=4)
    return _to_png(fig)

async def send_result_image(bot,img_buf,free_ok):
    # Public channels are text-only: never post the legacy dark result/chart image.
    return False

async def trial_notice_loop(app):
    await asyncio.sleep(120)
    while True:
        try:
            today=dt.datetime.now().strftime("%Y%m%d")
            with store.lock: users=list(store.data["users"].items())
            for uid,rec in users:
                try: st,day=user_status(int(uid),rec)
                except Exception: continue
                if st!="warning" or rec.get("trial_notice")==today: continue
                lang=get_user_lang(int(uid)); left=VIP_FORCE_DAY-day
                kb=InlineKeyboardMarkup([[_btn("💎 اشترك في VIP" if lang=="ar" else "💎 Subscribe to VIP",url=VIP_INVITE_LINK)]])
                try: await app.bot.send_message(int(uid),t("warning_trial",lang,left=left),reply_markup=kb)
                except Exception: continue
                with store.lock:
                    store.data["users"][uid]["trial_notice"]=today; store.save("users")
                await asyncio.sleep(0.5)
        except asyncio.CancelledError: raise
        except Exception: log.exception("trial_notice")
        await asyncio.sleep(3600)

ALG_TZ=dt.timezone(dt.timedelta(hours=1))
MORNING_HOUR=8
async def morning_brief_loop(app):
    await asyncio.sleep(60)
    while True:
        try:
            now=dt.datetime.now(ALG_TZ)
            nxt=now.replace(hour=MORNING_HOUR,minute=0,second=0,microsecond=0)
            if nxt<=now: nxt+=dt.timedelta(days=1)
            await asyncio.sleep((nxt-now).total_seconds())
            txt=await asyncio.to_thread(build_market_summary,["BTC","ETH","BNB","SOL","XRP"])
            if txt:
                txt=txt.replace("📊 تنبيهات السوق","🌅 <b>الإحاطة الصباحية</b>",1)
                with store.lock:
                    posted_24h=sum(1 for v in store.data.get("posted",{}).values() if v>now_s()-86400)
                if posted_24h==0:
                    txt+=("\n\n📡 <b>تحديث شفاف:</b> ما نشرنا صفقة بآخر 24 ساعة — السوق لم يعطِ إعداداً يحقق معايير الجودة لدينا بعد. "
                          "نفضّل الانتظار على نشر صفقة ضعيفة. المسح مستمر كل 15 دقيقة وسننشر فوراً عند ظهور فرصة حقيقية.")
                await notify_both(app.bot,txt,protect=True)
                await notify_free(app.bot,txt)
        except asyncio.CancelledError: raise
        except Exception: log.exception("morning_brief")
        await asyncio.sleep(60)

async def tracker_loop(app):
    await asyncio.sleep(30); cycle=0
    while True:
        try:
            cycle+=1
            if cycle%CLEANUP_EVERY_CYCLES==0: await asyncio.to_thread(smart_cleanup_trades)
            notes=await asyncio.to_thread(check_signals_sync)
            for note in notes:
                coin,tf,side,e,R,trade_id=note[:6]
                found=note[6] if len(note)>6 else None
                if found is None:
                    with store.lock:
                        current=next((p for p in store.data["signals"] if p.get("id")==trade_id),None)
                        found=copy.deepcopy(current) if current else None
                if not found: continue
                try: await _announce_event(app.bot,coin,tf,side,e,R,found)
                except Exception: log.exception("announce event")
        except asyncio.CancelledError: raise
        except Exception: log.exception("tracker")
        await asyncio.sleep(15)

async def short_free_loop(app):
    await asyncio.sleep(300)
    while True:
        try:
            if CHANNEL_ID:
                rows=await asyncio.to_thread(pick_short_opportunities,5)
                if rows:
                    lines=["🔻 فرص الشورت المجانية",f"🕐 {dt.datetime.now().strftime('%Y-%m-%d %H:%M')}","━━━━━━━━━━━━━━━━",""]
                    for s,r in rows:
                        cl=coin_link(s,"binance_fut")
                        lines+=[f"💠 <a href='{cl}'>#{s}</a> 👆 — RSI {r['rsi']}",f"💵 {fmt(r['price'])}",f"🎯 القرار المتوقع: 🔴 بيع",""]
                    lines.append("💎 للأدق → VIP"); lines.append(RISK_WARNING_AR)
                    try: await app.bot.send_message(CHANNEL_ID,"\n".join(lines),protect_content=PROTECT,link_preview_options=NO_PREVIEW)
                    except Exception as _ex: log.debug('ignored: %s', _ex)
        except asyncio.CancelledError: raise
        except Exception: log.exception("short_free")
        await asyncio.sleep(CYCLE_SHORT_FREE)

async def market_summary_loop(app):
    await asyncio.sleep(180)
    FREE_SYMS=["BTC","ETH","BNB","SOL","XRP","ADA","DOGE","DOT","LINK","AVAX"]
    while True:
        try:
            if CHANNEL_ID:
                txt=await asyncio.to_thread(build_market_summary,FREE_SYMS)
                if txt:
                    try: await app.bot.send_message(CHANNEL_ID,txt,protect_content=PROTECT,link_preview_options=NO_PREVIEW)
                    except Exception as _ex: log.debug('ignored: %s', _ex)
            if VIP_CHANNEL_ID:
                txt=await asyncio.to_thread(build_market_summary,ALPHA_COINS[:10])
                if txt:
                    try: await app.bot.send_message(VIP_CHANNEL_ID,txt,protect_content=PROTECT,link_preview_options=NO_PREVIEW)
                    except Exception as _ex: log.debug('ignored: %s', _ex)
        except asyncio.CancelledError: raise
        except Exception: log.exception("market_summary")
        await asyncio.sleep(CYCLE_MARKET_SUMMARY)

_predict_cycle_n=0
async def predict_loop(app):
    global _predict_cycle_n
    await asyncio.sleep(120)
    while True:
        try:
            syms=await asyncio.to_thread(top_symbols,40)
            preds=await asyncio.to_thread(predictive_scan,syms[:40])
            if preds and VIP_CHANNEL_ID:
                lines=["🔮 رادار مبكر — إعدادات قيد التكوّن (قبل التأكيد)",""]
                for p in preds[:7]:
                    icon="🟢" if p["direction"]=="LONG" else "🔴"
                    reasons=" | ".join(p["reasons"][:3])
                    lines+=[f"{icon} #{p['sym']} — {p['direction']} ({p['score']}/9)",f"   {reasons}"]
                lines+=["","⚠️ تنبيه مبكر غير مؤكّد بعد — ينتظر إغلاق الشمعة القادمة؛ ليست توصية للدخول الآن."]
                await app.bot.send_message(VIP_CHANNEL_ID,"\n".join(lines),protect_content=PROTECT,link_preview_options=NO_PREVIEW)
            # once every ~4h (8 cycles of 30min), give FREE a 1-coin teaser so that channel stays visibly active too,
            # without giving away the full VIP-exclusive radar list.
            _predict_cycle_n+=1
            if preds and CHANNEL_ID and _predict_cycle_n%8==0:
                p=preds[0]; icon="🟢" if p["direction"]=="LONG" else "🔴"
                txt=(f"🔮 رادار مبكر\n\n{icon} #{p['sym']} — {p['direction']} ({p['score']}/9)\nإعداد قيد التكوّن، غير مؤكّد بعد.\n\n"
                     f"💎 القائمة الكاملة (حتى 7 عملات، أسرع وأوضح) حصرية لمشتركي VIP → {VIP_INVITE_LINK}")
                await app.bot.send_message(CHANNEL_ID,txt,protect_content=PROTECT,link_preview_options=NO_PREVIEW)
        except asyncio.CancelledError: raise
        except Exception: log.exception("predict")
        await asyncio.sleep(CYCLE_PREDICT)

async def alpha_summary_loop(app):
    await asyncio.sleep(240)
    while True:
        try:
            if VIP_CHANNEL_ID:
                syms=await asyncio.to_thread(top_symbols,60); rows=[]
                for s in syms[:50]:
                    r=await asyncio.to_thread(alpha_radar,s)
                    if r: rows.append((s,r))
                if rows:
                    rows.sort(key=lambda x:-x[1]["change_7d"])
                    lines=["⭐ رادار عملات Alpha",f"🕐 {dt.datetime.now().strftime('%Y-%m-%d %H:%M')}","━━━━━━━━━━━━━━━━",""]
                    for s,r in rows[:10]:
                        lines+=[f"⭐ #{s}",f"   7ي {r['change_7d']:+.2f}% | 30ي {r['change_30d']:+.2f}%",f"   RSI {r['rsi']}",f"   🎯 القرار المتوقع: 🟢 شراء"]
                    await app.bot.send_message(VIP_CHANNEL_ID,"\n".join(lines),protect_content=PROTECT,link_preview_options=NO_PREVIEW)
        except asyncio.CancelledError: raise
        except Exception: log.exception("alpha_summary")
        await asyncio.sleep(CYCLE_ALPHA_SUMMARY)

async def bottoms_auto_loop(app):
    await asyncio.sleep(300)
    while True:
        try:
            if VIP_CHANNEL_ID:
                syms=await asyncio.to_thread(top_symbols,70); rows=[]
                for s in syms[:55]:
                    r=await asyncio.to_thread(bottom_radar,s)
                    if r: rows.append((s,r))
                if rows:
                    rows.sort(key=lambda x:x[1]["diff"])
                    lines=["📉 رادار القيعان الذكي",f"🕐 {dt.datetime.now().strftime('%Y-%m-%d %H:%M')}","━━━━━━━━━━━━━━━━",""]
                    for s,r in rows[:10]:
                        lines+=[f"{r['severity']} #{s}",f"   {r['diff']}% تحت EMA200 | RSI {r['rsi']}",
                                f"   تعافي: +{r['rebound']}% | حجم: x{r['vol_ratio']}",f"   💵 {fmt(r['price'])}",f"   🎯 القرار المتوقع: 🟢 شراء"]
                    await app.bot.send_message(VIP_CHANNEL_ID,"\n".join(lines),protect_content=PROTECT,link_preview_options=NO_PREVIEW)
        except asyncio.CancelledError: raise
        except Exception: log.exception("bottoms_auto")
        await asyncio.sleep(CYCLE_BOTTOMS_AUTO)

async def golden_loop(app):
    await asyncio.sleep(600); _golden_posted={}
    while True:
        try:
            if len(_golden_posted)>500:
                cutoff=time.time()-14*DAY
                _golden_posted={k:v for k,v in _golden_posted.items() if v>cutoff}
            log.info("golden_loop: بدء البحث الشامل")
            results=await asyncio.to_thread(golden_scan,2,None)
            for g in results:
                key=f"{g['sym']}:{g['side']}"
                if key in _golden_posted and time.time()-_golden_posted[key]<48*3600: continue
                _golden_posted[key]=time.time()
                txt=format_golden_post(g,"vip")
                try: await notify_both(app.bot,txt,protect=True)
                except Exception as _ex: log.debug('ignored: %s', _ex)
                log.info(f"الفرصة الذهبية: {g['sym']} (score={g['score']}) - VIP فقط")
                await asyncio.sleep(3)
        except asyncio.CancelledError: raise
        except Exception: log.exception("golden_loop")
        await asyncio.sleep(CYCLE_GOLDEN)

_whale_day = {"date": "", "count": 0}
async def whale_hunter_loop(app):
    await asyncio.sleep(60)
    log.info("whale_hunter_loop: بدء مراقبة الحيتان")
    _seen_whales=set()
    while True:
        try:
            today = dt.datetime.now().strftime("%Y%m%d")
            if _whale_day["date"] != today:
                _whale_day["date"] = today
                _whale_day["count"] = 0
            
            if _whale_day["count"] >= 5:
                await asyncio.sleep(300)
                continue

            syms=await asyncio.to_thread(top_symbols,20)
            for s in syms[:10]:
                if _whale_day["count"] >= 5: break
                try:
                    ex=get_ex("binance")
                    with _ex_lock["binance"]: trades=ex.fetch_trades(f"{s}/USDT",limit=50)
                    for tr in trades:
                        if _whale_day["count"] >= 5: break
                        notional=float(tr.get("price",0))*float(tr.get("amount",0))
                        if notional >= WHALE_MIN_USD:
                            trade_id=f"{s}_{tr.get('id')}"
                            if trade_id in _seen_whales: continue
                            _seen_whales.add(trade_id)
                            if len(_seen_whales)>2000:
                                _seen_whales=set(list(_seen_whales)[-1000:])
                            side=tr.get("side","buy"); price=float(tr.get("price",0))
                            ai=await asyncio.to_thread(get_analysis,s)
                            ai_direction="شراء" if ai["side"]==1 else "بيع"
                            text,share_url=build_whale_tweet(s,side,notional,price)
                            text += f"\n\n🤖 قرار Ryma AI: {ai_direction} · درجة {ai['grade']}"
                            kb=InlineKeyboardMarkup([
                                [_btn("🚀 انشر على تويتر (X)",url=share_url)],
                                [_btn("📋 رابط التسجيل فقط",url=REFERRAL_LINKS["binance"][1])]])
                            await app.bot.send_message(ADMIN_ID,f"🚨 <b>صيد جديد (جاهز للنشر):</b>\n\n{text}",
                                parse_mode=ParseMode.HTML,reply_markup=kb,link_preview_options=NO_PREVIEW)
                            _whale_day["count"] += 1
                except Exception: continue
        except asyncio.CancelledError: raise
        except Exception: log.exception("whale_hunter")
        await asyncio.sleep(120)

async def promo_loop(app):
    await asyncio.sleep(3600)
    while True:
        try:
            txt=build_promo_post()
            try: await notify_both(app.bot,txt)
            except Exception as _ex: log.debug('ignored: %s', _ex)
            try: await notify_free(app.bot,txt)
            except Exception as _ex: log.debug('ignored: %s', _ex)
            log.info("promo_loop: نشر المنشور الترويجي")
        except asyncio.CancelledError: raise
        except Exception: log.exception("promo")
        await asyncio.sleep(CYCLE_PROMO)

def build_weekly_report():
    since = (time.time() - 7*DAY) * 1000
    with store.lock:
        h = [x for x in store.data["history"] if (x.get("closed") or 0) >= since and not x.get("shadow") and x.get("setup")!="RADAR"]
    if len(h) < 5: return None
    R = np.array([float(x.get("R") or 0) for x in h], dtype=float)
    wins = int((R > 0).sum()); g = R[R > 0].sum(); l = -R[R <= 0].sum()
    pf = round(float(g/l), 2) if l > 0 else 999.0
    best = max(h, key=lambda x: x.get("R") or 0)
    lines = ["📊 <b>التقرير الأسبوعي</b>", f"🕐 {dt.datetime.now().strftime('%Y-%m-%d')}",
             "━━━━━━━━━━━━━━━━", "",
             f"📈 الصفقات المغلقة: <b>{len(R)}</b>",
             f"✅ نسبة النجاح: <b>{100*wins/len(R):.1f}%</b>",
             f"⚖️ معامل الربح: <b>{pf}</b>",
             f"💰 صافي النتيجة: <b>{R.sum():+.1f}R</b>", "",
             f"🏆 أفضل صفقة: #{best['coin']} {float(best.get('R') or 0):+.2f}R", "",
             "⚠️ الأرقام من الصفقات المسجلة فعلياً فقط، ونتائج الماضي لا تضمن المستقبل.",
             RISK_WARNING_AR]
    return "\n".join(lines)

async def weekly_report_loop(app):
    await asyncio.sleep(900)
    while True:
        try:
            txt = await asyncio.to_thread(build_weekly_report)
            if txt:
                await notify_both(app.bot, txt, protect=True)
                await notify_free(app.bot, txt)
        except asyncio.CancelledError: raise
        except Exception: log.exception("weekly_report")
        await asyncio.sleep(CYCLE_PROMO)

def recently_posted(sym, hours=3):
    cut = now_s() - hours*3600
    wanted=str(sym).upper()+":"
    with store.lock:
        return any(str(k).upper().startswith(wanted) and v > cut for k, v in store.data["posted"].items())


def predictive_scan(symbols):
    """Radar of setups that are FORMING: 3 of the 4 SYS conditions of a side are met on the last closed 4H bar.
    The moment the 4th is met on a bar close the coin becomes an opportunity (autopost), so it leaves this list."""
    out=[]
    for sym in symbols:
        try:
            r=get_analysis(sym)
            if not r or not r.get("lv") or not _sys_forming(r): continue
            miss=_sys_missing(r)
            out.append(dict(sym=sym,score=float(r.get("score",0)),direction="LONG" if r["side"]==1 else "SHORT",
              grade=r.get("grade","C"),reasons=[f"{sys_engine_name(r['side'])}: {(r.get('factor_scores') or {}).get('conds_met','?')}/{(r.get('factor_scores') or {}).get('conds_total','?')} شروط متحققة — الناقص: {', '.join(miss) or '—'}"]))
        except Exception as ex: log.debug("predictive scan %s: %s",sym,ex)
    out.sort(key=lambda x:x["score"],reverse=True)
    return out[:PREDICT_TOP_N]

def binance_futures_klines_long(sym, tf, bars):
    """Long Binance USD-M history. Returns normalized OHLCV rows or None."""
    interval = BINANCE_INTERVAL_MAP.get(tf)
    if not interval or _binance_skip(): return None
    out, end = [], None
    try:
        while len(out) < bars:
            params = {"symbol": f"{sym}USDT", "interval": interval, "limit": 1500}
            if end is not None: params["endTime"] = end
            r = requests.get(f"{BINANCE_FAPI_BASE}/fapi/v1/klines", params=params, timeout=15)
            _binance_trip(r.status_code)
            if r.status_code != 200:
                log.warning("V10 history Binance %s %s HTTP %s: %s", sym, tf, r.status_code, r.text[:180])
                break
            data = r.json()
            if not isinstance(data, list) or not data: break
            page = [[int(k[0]), float(k[1]), float(k[2]), float(k[3]), float(k[4]), float(k[5])] for k in data]
            out = page + out
            new_end = int(data[0][0]) - 1
            if end is not None and new_end >= end: break
            end = new_end
            if len(data) < 1500: break
    except Exception as ex:
        log.warning("V10 history Binance %s %s exception: %s", sym, tf, str(ex)[:180])
    return out[-bars:] if out else None

# Dedicated CCXT instances for linear perpetual history. The ordinary exchange
# instances used elsewhere in the bot may be configured for spot markets.
_v10_futures_ex = {}
_v10_futures_locks = {}
_v10_futures_init_lock = threading.Lock()
_V10_FUTURE_EXCHANGES = [
    ("okx", "okx", {"defaultType": "swap"}),
    ("kucoin", "kucoinfutures", {"defaultType": "swap"}),
    ("gateio", "gateio", {"defaultType": "swap"}),
    ("bitget", "bitget", {"defaultType": "swap"}),
    ("mexc", "mexc", {"defaultType": "swap"}),
    ("htx", "htx", {"defaultType": "swap"}),
]

def _v10_get_futures_exchange(exchange_id, options):
    key = exchange_id
    with _v10_futures_init_lock:
        if key not in _v10_futures_ex:
            cls = _ccxt_cls(exchange_id)
            _v10_futures_ex[key] = cls({
                "enableRateLimit": True, "timeout": 25000,
                "options": dict(options),
            })
            _v10_futures_locks[key] = threading.Lock()
    return _v10_futures_ex[key]

def _v10_linear_swap_symbol(ex, base):
    markets = ex.load_markets()
    candidates = []
    for market in markets.values():
        if market.get("base") != base or market.get("quote") != "USDT":
            continue
        if not market.get("swap") or market.get("settle") != "USDT":
            continue
        if market.get("active") is False:
            continue
        candidates.append(market)
    if not candidates:
        raise PairNotFound(f"لا يوجد عقد USDT-M نشط لـ {base}")
    candidates.sort(key=lambda m: (not bool(m.get("linear")), not bool(m.get("active", True))))
    return candidates[0]["symbol"]

def _v10_fetch_ccxt_futures_long(exchange_id, base, tf, bars, options):
    ex = _v10_get_futures_exchange(exchange_id, options)
    symbol = _v10_linear_swap_symbol(ex, base)
    tfms = TF_MS[tf]
    since = int(time.time() * 1000) - int(bars) * tfms
    rows, last_seen = [], None
    lock = _v10_futures_locks[exchange_id]
    with lock:
        # CCXT venues usually cap a single OHLCV request at 500-1000 bars.
        # Paginate forward and reject non-advancing pages to avoid infinite loops.
        for _ in range(min(120, int(bars / 200) + 10)):
            chunk = ex.fetch_ohlcv(symbol, timeframe=tf, since=since, limit=1000)
            if not chunk:
                break
            clean = []
            for k in chunk:
                if len(k) < 6 or k[0] is None: continue
                clean.append([int(k[0]), float(k[1]), float(k[2]), float(k[3]), float(k[4]), float(k[5])])
            if not clean: break
            clean.sort(key=lambda x: x[0])
            newest = clean[-1][0]
            if last_seen is not None and newest <= last_seen:
                break
            rows.extend(clean)
            last_seen = newest
            since = newest + tfms
            if len(rows) >= bars or newest + tfms >= int(time.time() * 1000):
                break
    # Normalize duplicate timestamps and keep only completed candles.
    dedup = {r[0]: r for r in rows}
    now_ms = int(time.time() * 1000)
    out = [dedup[k] for k in sorted(dedup) if k + tfms <= now_ms]
    return out[-bars:], f"{exchange_id}_linear_swap"

def v10_futures_history(sym, tf, bars, preferred_source=None, minimum_override=None):
    """Fetch only linear Futures; optionally pin the request to one venue."""
    errors = []
    minimum = max(1,int(minimum_override)) if minimum_override is not None else {"2h": 420, "4h": 210, "1h": 205, "15m": 60}.get(tf, 60)
    preferred_source=normalize_futures_source(preferred_source) if preferred_source else None
    if preferred_source is None or preferred_source in ("binance_fut","binance_usdm"):
        try: rows = binance_futures_klines_long(sym, tf, bars)
        except Exception as ex:
            rows = None
            errors.append(f"binance: {type(ex).__name__}: {str(ex)[:100]}")
        if rows and len(rows) >= minimum: return rows, "binance_usdm"
        errors.append(f"binance: only {len(rows or [])}/{minimum} minimum bars")
    # Prefer the trade's current venue, then fail over through the existing Futures list.
    exchanges=list(_V10_FUTURE_EXCHANGES)
    if preferred_source and preferred_source.endswith("_linear_swap"):
        preferred_label=preferred_source[:-len("_linear_swap")]
        exchanges.sort(key=lambda item: item[0] != preferred_label)
    for label, exchange_id, options in exchanges:
        try:
            rows, _source = _v10_fetch_ccxt_futures_long(exchange_id, sym, tf, bars, options)
            if rows and len(rows) >= minimum:
                log.info("V10 historical data %s %s from %s (%d bars)", sym, tf, label, len(rows))
                return rows, f"{label}_linear_swap"
            errors.append(f"{label}: only {len(rows or [])} bars")
        except Exception as ex:
            errors.append(f"{label}: {type(ex).__name__}: {str(ex)[:100]}")
            log.warning("V10 history fallback failed %s %s via %s: %s", sym, tf, label, str(ex)[:180])
    raise NoData(f"{sym}: لا توجد بيانات Futures كافية لـ {tf}. " + " | ".join(errors[:5]))

def metrics(trs):
    if not trs: return dict(n=0,wr=0.0,pf=0.0,total=0.0,avg=0.0,dd=0.0,tp1=0.0)
    srt=sorted(trs,key=lambda z:z["t"]); R=np.array([x["R"] for x in srt],dtype=float)
    g,l=R[R>0].sum(),-R[R<=0].sum(); eq=np.r_[0.0,np.cumsum(R)]
    peak=np.maximum.accumulate(eq)
    return dict(n=len(R),wr=round(100*float((R>0).mean()),1),pf=round(float(g/l),2) if l>0 else 999.0,
                total=round(float(R.sum()),1),avg=round(float(R.mean()),3),
                dd=round(float((peak-eq).max()),1),
                tp1=round(100*float(np.mean([x.get("tps",0)>=1 for x in srt])),1))

def split_trades_by_symbol(trades, tmin=None, tmax=None, ratio=0.65):
    """Split each symbol by its own available history, avoiding one global cut."""
    groups={}
    for item in trades or []:
        if not isinstance(item,dict): continue
        groups.setdefault(item.get("sym",item.get("coin","__all__")),[]).append(item)
    train=[]; test=[]
    for _,items in groups.items():
        starts=[x.get("data_start") for x in items if isinstance(x.get("data_start"),(int,float))]
        ends=[x.get("data_end") for x in items if isinstance(x.get("data_end"),(int,float))]
        a=min(starts) if starts else tmin
        b=max(ends) if ends else tmax
        if not isinstance(a,(int,float)) or not isinstance(b,(int,float)) or b<=a:
            # If no usable per-symbol range exists, keep the sample in TEST, never TRAIN.
            test.extend(items); continue
        cut=a+float(ratio)*(b-a)
        train.extend(x for x in items if x.get("t",0)<cut)
        test.extend(x for x in items if x.get("t",0)>=cut)
    return sorted(train,key=lambda x:x.get("t",0)),sorted(test,key=lambda x:x.get("t",0))


# ======================= SYS backtest: replays the SAME live code (sys_flags / sys_levels / trade_step) =======================
def _sys_frames(sym,years=2.0,need_1h=None):
    """Primary SYS TF (+1H for scalp mode) linear-futures history with warm-up, from one venue. Returns (raw, source, raw1h|None)."""
    years=min(max(float(years),0.1),4.0)
    if need_1h is None: need_1h=sys_params().get("mode")=="scalp"
    bars_per_day=max(1, int(86400_000 // TF_MS[SYS_TF]))
    bars=int(years*365*bars_per_day)+SYS_MIN_BARS
    rows,source=v10_futures_history(sym,SYS_TF,bars,minimum_override=SYS_MIN_BARS+30)
    raw=_rows_to_df(rows,SYS_TF,bars)
    if len(raw)<SYS_MIN_BARS+30: raise NoData(f"{sym}: بيانات {SYS_TF} غير كافية ({len(raw)}/{SYS_MIN_BARS+30})")
    source=normalize_futures_source(source); raw1=None
    if need_1h:
        b1=int(years*365*24)+SYS_MIN_BARS*4
        rows1,_s1=v10_futures_history(sym,"1h",b1,preferred_source=source,minimum_override=500)
        raw1=_rows_to_df(rows1,"1h",b1)
        if len(raw1)<500: raise NoData(f"{sym}: بيانات 1H غير كافية ({len(raw1)})")
    return raw,source,raw1

def sys_replay_scalp(sym,d4,d1,prm):
    """Scalp replay: SYS 2H signal on closed bar j -> entry at the open of the first 1H bar after it closes (+slippage);
    stop/targets from sys_levels with ATR(1H) of the last closed 1H bar; managed with the SAME trade_step on 1H bars
    (stop first, 4 targets, BE after TP1, time cap = cap_h hours). One open trade per symbol."""
    d=sys_add_ind(d4.reset_index(drop=True)); n4=len(d)
    if n4<SYS_MIN_BARS+30 or d1 is None or len(d1)<500: return [],0,0
    sg=sys_flags(d,prm); t4=d["t"].to_numpy("int64"); a4=d["s_atr"].to_numpy(float)
    d1=d1.reset_index(drop=True)
    t1=d1["t"].to_numpy("int64"); o1=d1["open"].to_numpy(float); h1=d1["high"].to_numpy(float)
    l1=d1["low"].to_numpy(float); c1=d1["close"].to_numpy(float); a1=sys_atr_1h(d1).to_numpy(float)
    H4,H1=TF_MS[SYS_TF],TF_MS["1h"]; first=SYS_MIN_BARS-1
    data_start=max(int(t4[first])+H4,int(t1[30])); data_end=int(t1[-1])+H1
    cap=sys_cap_bars(None,prm) if prm["cap_h"]<=0 else int(prm["cap_h"])
    if prm["cap_h"]<=0: cap=10**6
    base=sym.split("/")[0].upper(); trades=[]; next_free=0
    for j in np.nonzero(sg)[0]:
        if j<first: continue
        sig_close=int(t4[j])+H4
        if sig_close<max(next_free,data_start): continue
        k=int(np.searchsorted(t1,sig_close,side="left"))
        if k<30 or k>=len(t1)-1 or int(t1[k])-sig_close>H1: continue
        s=int(sg[j]); fill=float(o1[k])*(1+REAL_SLIP*s)
        if not np.isfinite(a1[k-1]) or a1[k-1]<=0: continue
        lv=sys_levels(fill,s,float(a4[j]),prm,atr_1h=float(a1[k-1]))
        p=new_trade(sym,"1h",s,lv,int(t1[k-1]),"B" if base in SYS_CFG[s]["weak"] else "A",SYS_CFG[s]["name"]); p["max_bars"]=cap
        m=k
        while m<len(t1) and p["state"] in ("pending","open"):
            trade_step(p,o1[m],h1[m],l1[m],c1[m],a1[m]); m+=1
        if p["state"]!="closed": break
        gross=round(p["realized"],4)
        trades.append(dict(coin=sym,sym=sym,t=int(t1[k]),signal_t=sig_close,exit_t=int(t1[m-1])+H1,R=p["R"],R_nofund=p["R_nofund"],gross_R=gross,
            exit=p["result"],bars=p["bars"],tps=sum(1 for x in p["tps"] if x["hit"]),cost=round(gross-p["R"],4),grade=p["grade"],score=10,side=s,
            setup=p["setup"],strategy=f"Ryma {p['setup']} scalp",risk_pct=round(100*p["risk"]/p["fill"],4),hours=p["bars"],entry=p["fill"],
            exit_px=p.get("exit_px"),sl0=p["original_sl"],lev=p.get("lev"),mae_r=round(p["mae"],3),mfe_r=round(p["mfe"],3),
            data_start=data_start,data_end=data_end,signal_tf=SYS_TF,trigger_tf="1h",regime_tf=SYS_TF))
        next_free=int(t1[m-1])+H1
    return trades,data_start,data_end

def sys_replay(sym,d4,params=None,parity=False,d1=None):
    """Replay the LIVE SYS engine on every closed 2H candle.
    - signal = sys_flags on the closed bar j  (same function as the live decision); entry = open of bar j+1 (+slippage)
    - stop/levels = sys_levels (same as live); management = trade_step (same as live): stop -> ATR trail -> time cap
    - one open position per symbol; costs = REAL_FEE+REAL_SLIP per side on entry+exit notional (+ funding estimate as extra column)
    - parity=True reproduces the research engine.py exactly (entry bar is not stop-tested); default False is stricter: the
      stop is active from the entry bar itself, as in real life.
    Returns (trades, data_start_ms, data_end_ms)."""
    prm=params or sys_params()
    if prm.get("mode","scalp")=="scalp" and not parity: return sys_replay_scalp(sym,d4,d1,prm)
    d=sys_add_ind(d4.reset_index(drop=True)); n=len(d)
    if n<SYS_MIN_BARS+30: return [],0,0
    sg=sys_flags(d,prm)
    t=d["t"].to_numpy(dtype="int64"); o=d["open"].to_numpy(float); h=d["high"].to_numpy(float)
    l=d["low"].to_numpy(float); c=d["close"].to_numpy(float); a=d["s_atr"].to_numpy(float)
    step=TF_MS[SYS_TF]; first=SYS_MIN_BARS-1
    data_start,data_end=int(t[first]),int(t[-1])+step
    base=sym.split("/")[0].upper(); cap=sys_cap_bars(None,prm)
    trades=[]; p=None; ent_i=0; ent_fill=0.0
    def _record(p,k):
        gross=round(p["realized"],4); side=p["side"]
        trades.append(dict(coin=sym,sym=sym,t=int(t[ent_i]),signal_t=int(t[ent_i]),exit_t=int(t[k])+step,R=p["R"],R_nofund=p["R_nofund"],gross_R=gross,
            exit=p["result"],bars=p["bars"],tps=(sum(1 for x in p["tps"] if x.get("hit")) if p.get("mode")=="dyn" else 0),cost=round(gross-p["R"],4),grade=p["grade"],score=10,side=side,
            setup=p["setup"],strategy=f"Ryma {p['setup']}",risk_pct=round(100*p["risk"]/p["fill"],4),hours=p["bars"]*step/3_600_000,
            entry=p["fill"],exit_px=p.get("exit_px"),sl0=p["original_sl"],lev=p.get("lev"),mae_r=round(p["mae"],3),mfe_r=round(p["mfe"],3),
            data_start=data_start,data_end=data_end,signal_tf=SYS_TF,trigger_tf=SYS_TF,regime_tf=SYS_TF))
    for i in range(1,n):
        if p is not None:
            trade_step(p,o[i],h[i],l[i],c[i],a[i])
            if p["state"]=="closed": _record(p,i); p=None
        if p is None and i>=max(2,first+1):
            s=int(sg[i-1])
            if s!=0 and np.isfinite(a[i-1]) and a[i-1]>0:
                fill=float(o[i])*(1+REAL_SLIP*s)
                lv=sys_levels(fill,s,float(a[i-1]),prm,ctx=(sys_dyn_context(d,i-1) if prm.get("mode")=="dyn" else None))
                if lv.get("mode")=="dyn" and lv["stop_pct"]>DYN_MAX_STOP_PCT: continue      # same abstain rule as the live decision
                weak=base in SYS_CFG[s]["weak"]
                p=new_trade(sym,SYS_TF,s,lv,int(t[i-1]),"B" if weak else "A",sys_engine_name(s,prm))
                p["max_bars"]=cap; ent_i=i
                if not parity:                      # strict: the entry bar itself can stop the trade
                    trade_step(p,o[i],h[i],l[i],c[i],a[i])
                    if p["state"]=="closed": _record(p,i); p=None
    return trades,data_start,data_end   # a trade still open at the end of data is not counted

_TREND_BT_CACHE={}
def _trend_frames(sym,years=2.0):
    """Daily linear-futures history (+warm-up for the SMA200 gate). Returns (raw1d, source)."""
    years=min(max(float(years),0.1),5.0)
    bars=int(years*365)+TREND_WARM+30
    rows,source=v10_futures_history(sym,"1d",bars,minimum_override=TREND_WARM+30)
    raw=_rows_to_df(rows,"1d",bars)
    if len(raw)<TREND_WARM+30: raise NoData(f"{sym}: شموع يومية غير كافية ({len(raw)}/{TREND_WARM+30})")
    return raw,normalize_futures_source(source)

def _trend_gate_map(years):
    """day-index -> BTC close > SMA200 (as-of that day's close). Cached 1h per span."""
    key=round(float(years),2); hit=_TREND_BT_CACHE.get(key)
    if hit and time.time()-hit[0]<3600: return hit[1]
    bars=int(min(max(float(years),0.1),5.0)*365)+TREND_WARM+280
    rows,_src=v10_futures_history("BTC","1d",bars,minimum_override=TREND_GATE_N+40)
    b=_rows_to_df(rows,"1d",bars); c=b["close"].astype(float); g=(c>c.rolling(TREND_GATE_N).mean()).to_numpy()
    gm={int(t)//TF_MS["1d"]:bool(v) for t,v in zip(b["t"].to_numpy("int64"),g)}
    _TREND_BT_CACHE[key]=(time.time(),gm); return gm

def sys_replay_trend(sym,d1,gate_map,params=None,parity=False,tiers=("A","B","C")):
    """Replay of the LIVE daily trend plan: signal on the closed daily bar i (BTC gate AND close > 20d high); entry at the open of bar
    i+1 (+slippage); stop/levels = sys_levels (same as live); management = trade_step -> _trend_step (same as live).
    parity=True enters at close[i] with no slippage, reproducing the research replay (trend2.py). One position per symbol."""
    prm=params or sys_params({"mode":"trend"})
    d=d1.reset_index(drop=True); n=len(d)
    if n<TREND_WARM+30: return [],0,0
    H,M=trend_arrays(d); a=trend_atr(d)
    t=d["t"].to_numpy("int64"); o=d["open"].to_numpy(float); h=d["high"].to_numpy(float)
    l=d["low"].to_numpy(float); c=d["close"].to_numpy(float)
    vol=d["volume"].astype(float); rvol=(vol/vol.rolling(20).mean().shift(1)).to_numpy(); ema50=d["close"].astype(float).ewm(span=50,adjust=False).mean().to_numpy()
    step=TF_MS["1d"]; first=TREND_WARM
    data_start,data_end=int(t[first]),int(t[-1])+step
    trades=[]; p=None; ent_i=0
    def _record(p,k):
        gross=round(p["realized"],4)
        trades.append(dict(coin=sym,sym=sym,t=int(t[ent_i]),signal_t=int(t[ent_i-1]),exit_t=int(t[k])+step,R=p["R"],R_nofund=p["R_nofund"],gross_R=gross,
            exit=p["result"],bars=p["bars"],tps=0,cost=round(gross-p["R"],4),grade=p["grade"],score=10,side=1,setup=p["setup"],
            strategy=f"Ryma {p['setup']}",risk_pct=round(100*p["risk"]/p["fill"],4),hours=p["bars"]*24.0,entry=p["fill"],exit_px=p.get("exit_px"),
            sl0=p["original_sl"],lev=p.get("lev"),mae_r=round(p["mae"],3),mfe_r=round(p["mfe"],3),nn=p.get("nn"),
            data_start=data_start,data_end=data_end,signal_tf="1d",trigger_tf="1d",regime_tf="1d"))
    for i in range(first,n):
        if p is not None:
            trade_step(p,o[i],h[i],l[i],c[i],a[i],mid=M[p["nn"]][i])
            if p["state"]=="closed": _record(p,i); p=None
            continue
        if i+1>=n or not np.isfinite(H[20][i]): continue
        g_=gate_map.get(int(t[i])//step,False); brk_=bool(c[i]>H[20][i])
        tier=trend_setup(g_,brk_,(H[20][i]/c[i]-1),(float(rvol[i]) if np.isfinite(rvol[i]) else None),bool(c[i]>ema50[i]))
        if tier in tiers:
            nn=trend_pick(c[i],H,i) if tier=="A" else 20; fill=float(c[i]) if parity else float(o[i+1])*(1+REAL_SLIP)
            lv=sys_levels(fill,1,float(a[i]) if np.isfinite(a[i]) and a[i]>0 else fill*0.04,prm,stop_px=float(M[nn][i]),nn=nn)
            p=new_trade(sym,"1d",1,lv,int(t[i]),tier,TREND_NAME); p["max_bars"]=10**6; ent_i=i+1
    return trades,data_start,data_end   # a trade still open at the end of data is not counted

def sys_replay_ladder(sym,d1,raw1,gate_map,params=None):
    """Ladder plan replay: daily trend signal on closed daily bar i -> entry at the open of the first 1H bar after it closes (+slippage);
    stop 3% / targets 2-4-8-12% from sys_levels; managed with the SAME trade_step on 1H bars (stop first, targets, BE after TP1, cap_h)."""
    prm=params or sys_params({"mode":"ladder"})
    d=d1.reset_index(drop=True); n=len(d)
    if n<TREND_WARM+30 or raw1 is None or len(raw1)<500: return [],0,0
    H,M=trend_arrays(d); a=trend_atr(d); t=d["t"].to_numpy("int64"); c=d["close"].to_numpy(float)
    r=raw1.reset_index(drop=True); t1=r["t"].to_numpy("int64"); o1=r["open"].to_numpy(float); h1=r["high"].to_numpy(float)
    l1=r["low"].to_numpy(float); c1=r["close"].to_numpy(float)
    D1,H1=TF_MS["1d"],TF_MS["1h"]; first=TREND_WARM
    data_start=max(int(t[first])+D1,int(t1[1])); data_end=int(t1[-1])+H1
    cap=10**6 if prm["cap_h"]<=0 else int(prm["cap_h"])
    trades=[]; next_free=0
    for i in range(first,n-1):
        if not (np.isfinite(H[20][i]) and gate_map.get(int(t[i])//D1,False) and c[i]>H[20][i]): continue
        sig_close=int(t[i])+D1
        if sig_close<max(next_free,data_start): continue
        k=int(np.searchsorted(t1,sig_close,side="left"))
        if k<2 or k>=len(t1)-1 or int(t1[k])-sig_close>H1: continue
        fill=float(o1[k])*(1+REAL_SLIP)
        lv=sys_levels(fill,1,float(a[i]) if np.isfinite(a[i]) and a[i]>0 else fill*0.04,prm)
        p=new_trade(sym,"1h",1,lv,int(t1[k-1]),"A",LADDER_NAME); p["max_bars"]=cap
        m=k
        while m<len(t1) and p["state"] in ("pending","open"):
            trade_step(p,o1[m],h1[m],l1[m],c1[m],0.0); m+=1
        if p["state"]!="closed": break
        gross=round(p["realized"],4)
        trades.append(dict(coin=sym,sym=sym,t=int(t1[k]),signal_t=sig_close,exit_t=int(t1[m-1])+H1,R=p["R"],R_nofund=p["R_nofund"],gross_R=gross,
            exit=p["result"],bars=p["bars"],tps=sum(1 for x in p["tps"] if x["hit"]),cost=round(gross-p["R"],4),grade="A",score=10,side=1,
            setup=LADDER_NAME,strategy=f"Ryma {LADDER_NAME}",risk_pct=round(100*p["risk"]/p["fill"],4),hours=p["bars"],entry=p["fill"],
            exit_px=p.get("exit_px"),sl0=p["original_sl"],lev=p.get("lev"),mae_r=round(p["mae"],3),mfe_r=round(p["mfe"],3),
            data_start=data_start,data_end=data_end,signal_tf="1d",trigger_tf="1h",regime_tf="1d"))
        next_free=int(t1[m-1])+H1
    return trades,data_start,data_end

def backtest_symbol(sym,years=2.0,params=None):
    if str(sym).upper() in TREND_SKIP: raise NoData(f"{sym}: stable / wrapped / gold asset — skipped")
    if (params or sys_params()).get("mode")=="ladder":
        raw,source=_trend_frames(sym,years)
        b1=int(min(max(float(years),0.1),4.0)*365*24)+TREND_WARM*24
        rows1,_s1=v10_futures_history(sym,"1h",b1,preferred_source=source,minimum_override=500)
        raw1=_rows_to_df(rows1,"1h",b1)
        trades,a,b=sys_replay_ladder(sym,raw,raw1,_trend_gate_map(years),params or sys_params())
        for tr in trades: tr["data_source"]=source
        if not a: raise NoData(f"{sym}: تاريخ غير كافٍ للتشغيل")
        return trades,a,b
    if (params or sys_params()).get("mode")=="trend":
        raw,source=_trend_frames(sym,years)
        trades,a,b=sys_replay_trend(sym,raw,_trend_gate_map(years),params or sys_params())
        for tr in trades: tr["data_source"]=source
        if not a: raise NoData(f"{sym}: تاريخ غير كافٍ للتشغيل")
        return trades,a,b
    raw,source,raw1=_sys_frames(sym,years,need_1h=(params or sys_params()).get("mode")=="scalp")
    trades,a,b=sys_replay(sym,raw,params,d1=raw1)
    for tr in trades: tr["data_source"]=source
    if not a: raise NoData(f"{sym}: تاريخ غير كافٍ للتشغيل")
    return trades,a,b

def backtest_many(symbols,years=2.0,max_workers=1,params=None):
    """Run backtest_symbol over a list of symbols; every failure is recorded per symbol, never swallowed."""
    per,tmin,tmax,errors={},None,None,{}
    symbols=list(dict.fromkeys(s.strip().upper() for s in (symbols or []) if isinstance(s,str) and s.strip()))
    if not symbols: return per,tmin,tmax,errors
    def _one(sym):
        last=None
        for attempt in range(4):                       # exchanges answer RateLimitExceeded under a long scan: wait and retry
            try:
                trs,a,b=backtest_symbol(sym,years,params)
                if len(symbols)>20: time.sleep(0.4)
                return sym,(trs,int(a),int(b)),None
            except Exception as ex:
                last=ex
                if "ratelimit" in (type(ex).__name__+str(ex)).lower().replace(" ","") and attempt<3: time.sleep(3*(attempt+1)); continue
                break
        log.warning("backtest_symbol failed for %s: %s",sym,str(last)[:160])
        return sym,None,f"{type(last).__name__}: {last}"
    workers=1 if len(symbols)>20 else max(1,min(int(max_workers or 1),2,len(symbols)))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for sym,result,error in pool.map(_one,symbols):
            if error: errors[sym]=error; continue
            trs,a,b=result; per[sym]=trs
            tmin=a if tmin is None else min(tmin,a); tmax=b if tmax is None else max(tmax,b)
    return per,tmin,tmax,errors

SYS_MAX_CONCURRENT=8     # at most 8 positions x 10% margin = 80% of capital (on your data: 3 slots +16%, 5 slots +99%, 8 slots +177% in 2y, because trend entries cluster when BTC turns up)

def sys_portfolio(trades,max_open=SYS_MAX_CONCURRENT,start=1.0):
    """Capital-level simulation with YOUR sizing: every trade uses 10% of CURRENT equity as margin at its own leverage
    (trade['lev'], already capped by stop distance). Capital P/L = margin x lev x net price return (net R x stop%),
    floored at -100% of the margin (liquidation). Realised-equity curve; trades that find the book full are skipped."""
    ev=sorted([x for x in trades if x.get("exit_t")],key=lambda x:x["t"])
    eq=start; peak=start; maxdd=0.0; open_=[]; taken=skipped=liq=0; rets=[]; worst=0.0
    def realise(upto):
        nonlocal eq,peak,maxdd,worst,liq
        for e in sorted([q for q in open_ if q[0]<=upto]):
            open_.remove(e); eq+=e[1]; peak=max(peak,eq); maxdd=max(maxdd,1-eq/peak)
            worst=min(worst,e[2])
    for x in ev:
        realise(x["t"])
        if len(open_)>=max_open: skipped+=1; continue
        lev=float(x.get("lev") or 1); ret=float(x["R"])*float(x["risk_pct"])/100.0
        m_ret=max(-1.0,lev*ret)                      # % of margin, liquidation floor
        if m_ret<=-1.0: liq+=1
        pnl=SYS_MARGIN_PCT*eq*m_ret
        open_.append((x["exit_t"],pnl,SYS_MARGIN_PCT*m_ret)); taken+=1; rets.append(SYS_MARGIN_PCT*m_ret)
    realise(10**18)
    return dict(taken=taken,skipped=skipped,final=round(eq,4),ret_pct=round(100*(eq/start-1),1),max_dd_pct=round(100*maxdd,1),
                worst_trade_pct=round(100*worst,2),liquidations=liq,avg_trade_pct=round(100*float(np.mean(rets)),2) if rets else 0.0)

def bt_verdict(mt,me):
    """Verdict needs a big enough TEST sample, positive expectancy AFTER costs and a TRAIN period that does not contradict it."""
    if me["n"]<30: return "⚪ عينة TEST صغيرة (أقل من 30 صفقة) — لا حكم"
    if me["avg"]<=0 or me["pf"]<1.1: return "🔴 ضعيف: لا ربح بعد الرسوم"
    if mt["n"]<30 or mt["pf"]<=1.0: return "🟡 ربح في TEST لكن TRAIN لا يدعمه — غير مستقر"
    if me["pf"]<1.5: return "🟡 مقبول"
    return "✅ جيد" if me["pf"]<1.8 else "🏆 ممتاز (أعد الاختبار على فترة/عملات أخرى قبل الاعتماد)"

def bt_report(per,tmin,tmax,label,errors=None,params=None):
    errors=errors or {}; prm=params or sys_params()
    allt=[x for tr in (per or {}).values() if isinstance(tr,list) for x in tr
          if isinstance(x,dict) and isinstance(x.get("t"),(int,float)) and isinstance(x.get("R"),(int,float))]
    cap=f"{prm['cap_h']}h" if prm["cap_h"]>0 else "بلا حد زمني"
    lines=[f"📊 Backtest SYS · {label} ({len(per or {})} عملة صالحة) · {BOT_VERSION}",
           f"📥 عملات فشل تحميلها/اختبارها: {len(errors)}",
           "🧠 المُختبَر = نفس كود الأنظمة الحية: LONG L_vol_break + SHORT S_keltner (إشارة 4H، كل نظام مستقل).",
           (f"🕯️ خطة سكالب: دخول عند افتتاح أول شمعة 1H بعد إغلاق إشارة 4H، وقف {prm['stop_k']:g}×ATR(1H)، 4 أهداف = {prm['tp_k']:g}×(0.6/1.0/1.5/2.0)×ATR(1H) بنسب إغلاق 40/30/20/10%، الوقف للدخول بعد الهدف 1، خروج زمني بعد {prm['cap_h']} ساعة." if prm.get("mode")=="scalp" else
            "🕯️ خطة swing: الدخول عند افتتاح شمعة 2H التالية، الوقف 4×ATR (لونغ) / 3×ATR (شورت)، خروج بوقف متحرك 5×/4×ATR بلا هدف ثابت."),
           f"⚙️ الوضع: {prm.get('mode','scalp')} | حد زمني: {cap} | رافعة: {prm['lev']}x (سقف {SYS_LEV_MAX}x، وتنخفض تلقائياً إن كان الوقف واسعاً) | هامش {SYS_MARGIN_PCT*100:g}% لكل صفقة",
           f"💸 رسوم {REAL_FEE*100:.2f}% + انزلاق {REAL_SLIP*100:.2f}% لكل جهة + تمويل تقديري {FUNDING_8H*100:.3f}%/8س يُعرض منفصلاً. الوقف فعّال من شمعة الدخول نفسها.",
           "🧪 تقسيم زمني لكل عملة 2/3 TRAIN و1/3 TEST. القواعد ثابتة من أبحاثك وغير مضبوطة على هذه البيانات."]
    if prm.get("mode")=="ladder":
        lines[2]="🧠 المُختبَر = نفس كود النظام الحي: إشارة اتجاه يومي LONG (BTC فوق SMA200 + إغلاق فوق أعلى 20 يوماً) بتنفيذ سلّم الأهداف (T_ladder)."
        lines[3]=f"🕯️ الدخول عند افتتاح أول شمعة 1H بعد إغلاق الشمعة اليومية، وقف {LADDER_STOP*100:g}%، أهداف {'/'.join(f'{x*100:g}' for x in LADDER_TPS)}% بنسب 40/30/20/10، نقل الوقف للدخول بعد الهدف 1، أقصى مدة {prm['cap_h']} ساعة."
    if prm.get("mode")=="trend":
        lines[2]="🧠 المُختبَر = نفس كود النظام الحي (T_trend1d، LONG فقط، فلتر BTC فوق SMA200): A اختراق أعلى 20 يوماً (قناة 20/40/80)، B إعداد مبكر قبل الاختراق بحجم ≥1.5×، C إعداد اتجاه تحت الاختراق بـ0–8% وفوق EMA50."
        lines[3]="🕯️ الدخول عند افتتاح الشمعة اليومية التالية، الوقف = منتصف القناة (يرتفع ولا ينزل)، الخروج عند إغلاق يومي تحت الوقف، بلا هدف ثابت ولا حد زمني."
        lines[4]=(f"⚙️ الوضع: trend | رافعة: {prm['lev']}x (سقف {SYS_LEV_MAX}x، وتنخفض تلقائياً إن كان الوقف واسعاً) | هامش {SYS_MARGIN_PCT*100:g}% من رأس المال | حد أقصى {SYS_MAX_CONCURRENT} صفقات متزامنة في المحفظة" if SHOW_SIZING else "⚙️ الوضع: trend | النتائج بالوحدة R وبنسبة تحرك السعر (بدون رافعة أو حجم)")
    if str(label).upper().startswith("TOP"):
        lines.append("⚠️ قائمة TOP مبنية على سيولة اليوم؛ فيها انحياز بقاء (survivorship).")
    if not allt:
        lines += ["","⚠️ لم تنتج الفترة أي صفقة للاختبار — لا يمكن الحكم، ولا أرقام وهمية."]
    else:
        tr,te=split_trades_by_symbol(allt,tmin,tmax,2.0/3.0)
        mt,me=metrics(tr),metrics(te); ma=metrics(allt)
        lines += ["",f"📈 TRAIN: n={mt['n']} | WR {mt['wr']}% | PF {mt['pf']} | {mt['total']:+}R | متوسط {mt['avg']:+}R",
                  f"📊 TEST : n={me['n']} | WR {me['wr']}% | PF {me['pf']} | {me['total']:+}R | متوسط {me['avg']:+}R | أقصى تراجع {me['dd']}R",
                  f"📦 الكل : n={ma['n']} | WR {ma['wr']}% | PF {ma['pf']} | {ma['total']:+}R"]
        if allt:
            gross=float(np.mean([x["gross_R"] for x in allt])); nof=float(np.mean([x["R_nofund"] for x in allt]))
            lines.append(f"🧮 قبل التكلفة {gross:+.3f}R | بعد الرسوم والانزلاق {nof:+.3f}R | بعد التمويل التقديري {ma['avg']:+.3f}R  (متوسط/صفقة)")
            if prm.get("mode")=="trend":
                lines.append(f"⏱ وسيط مدة الصفقة {np.median([x['hours'] for x in allt])/24:.0f} يوماً | متوسط {np.mean([x['hours'] for x in allt])/24:.1f} يوماً")
            else:
                lines.append(f"⏱ متوسط مدة الصفقة {np.mean([x['hours'] for x in allt]):.1f} ساعة | وصول TP1: {metrics(allt)['tp1']}%")
        lines.append("")
        for side,name in (((1,"LONG T_trend1d"),) if prm.get("mode")=="trend" else ((1,"LONG T_ladder"),) if prm.get("mode")=="ladder" else ((1,"LONG "+sys_engine_name(1,prm)),(-1,"SHORT "+sys_engine_name(-1,prm)))):
            for lbl,rows in (("كل الفترة",[x for x in allt if int(x['side'])==side]),("TEST",[x for x in te if int(x['side'])==side])):
                if rows:
                    m=metrics(rows); lines.append(f"{name} [{lbl}]: n={m['n']} · WR {m['wr']}% · PF {m['pf']} · {m['total']:+}R · متوسط {m['avg']:+}R")
        for g,gn in ((("A","درجة A: اختراق مؤكَّد"),("B","درجة B: إعداد مبكر (حجم)"),("C","درجة C: إعداد اتجاه")) if prm.get("mode")=="trend" else (("A","درجة A"),("B","درجة B (عملات ضعيفة تاريخياً)"))):
            sub=[x for x in allt if x.get("grade")==g]
            if sub:
                m=metrics(sub); lines.append(f"{gn}: n={m['n']} · PF {m['pf']} · {m['total']:+}R")
        for kind,name in (("SL","ضرب الوقف الأولي"),("BE","خروج على التعادل بعد TP1"),("TP","إكمال كل الأهداف"),("TRAIL","خروج بالوقف المتحرك"),("TIME","خروج زمني")):
            sub=[x for x in allt if x.get("exit")==kind]
            if sub: lines.append(f"{name}: {len(sub)} صفقة · {sum(float(x['R']) for x in sub):+.1f}R")
        bysym=sorted(((c,metrics([x for x in allt if x.get('sym')==c])) for c in {x.get("sym") for x in allt}),key=lambda z:z[1]["total"])
        if bysym:
            lines.append("أسوأ: "+" | ".join(f"{c} {m['total']:+.1f}R (n={m['n']})" for c,m in bysym[:4]))
            lines.append("أفضل: "+" | ".join(f"{c} {m['total']:+.1f}R (n={m['n']})" for c,m in bysym[::-1][:4]))
        for lbl,rows in (("كل الفترة",allt),("TEST فقط",te)):
            pf=sys_portfolio(rows)
            if SHOW_SIZING and pf["taken"]:
                lines.append(f"💼 محفظة بهامش {SYS_MARGIN_PCT*100:g}% ورافعة النظام [{lbl}]: {pf['taken']} صفقة (تخطّي {pf['skipped']} لامتلاء {SYS_MAX_CONCURRENT} مراكز) → "
                             f"{pf['ret_pct']:+}% | أقصى تراجع {pf['max_dd_pct']}% | أسوأ صفقة {pf['worst_trade_pct']}% من رأس المال | تصفيات {pf['liquidations']}")
        if prm.get("mode") in ("trend","ladder") and allt:
            Rs=sorted((float(x["R"]) for x in allt),reverse=True); tot=sum(Rs)
            months=len({dt.datetime.fromtimestamp(x["t"]/1000,dt.timezone.utc).strftime("%Y-%m") for x in allt})
            span=max(1,round((tmax-tmin)/(30.4*86400000))) if tmin and tmax else 0
            lines += ["",f"⚠️ تركّز: أكبر صفقة = {100*Rs[0]/tot:.0f}% من إجمالي R ({Rs[0]:+.1f}R)، ووسيط الصفقة {float(np.median(Rs)):+.2f}R؛ الصفقات تأتي في أشهر محددة ({months} شهراً فيها صفقات من أصل {span}) لأن فلتر BTC يغلق في السوق الهابط."]
        lines += ["",f"الحكم: {bt_verdict(mt,me)}",
                  "ℹ️ الأرقام تاريخية بتكلفة تقديرية وبلا تمويل فعلي ولا تضمن المستقبل. "+("نتائج أبحاثك كانت بمخاطرة 1%؛ هنا هامش 10% × رافعة فالتذبذب والتراجع أكبر بكثير." if SHOW_SIZING else "الأرقام بالوحدة R (1R = المسافة من الدخول إلى الوقف الأولي)."),]
    if errors:
        lines += ["","⚠️ أسباب الفشل:"]+[f"• {s}: {str(e)[:110]}" for s,e in list(errors.items())[:5]]
    return "\n".join(lines),""



def admin_only(fn):
    @functools.wraps(fn)
    async def wrapper(update,ctx):
        if not ADMIN_ID or ADMIN_ID == 0 or not update.effective_user or update.effective_user.id!=ADMIN_ID:
            lang=get_user_lang(update.effective_user.id) if update.effective_user else "ar"
            await update.message.reply_text(t("admin_only",lang)); return
        try: return await fn(update,ctx)
        except Exception as e:
            log.exception("admin"); await update.message.reply_text(f"⚠️ {str(e)[:200]}")
    return wrapper

def vip_only(fn):
    @functools.wraps(fn)
    async def wrapper(update,ctx):
        u=update.effective_user
        if not u: return
        lang=get_user_lang(u.id)
        rec=store.data["users"].get(str(u.id),{})
        st,_=user_status(u.id,rec)
        if st not in ("admin","vip","trial","warning"):
            kb=InlineKeyboardMarkup([[_btn("💎 اشترك في VIP" if lang=="ar" else "💎 Subscribe to VIP",url=VIP_INVITE_LINK)]])
            await update.message.reply_text(t("vip_only",lang),reply_markup=kb); return
        try: return await fn(update,ctx)
        except Exception as e:
            log.exception("vip"); await update.message.reply_text(f"⚠️ {str(e)[:200]}")
    return wrapper

_cb_last={}
def cb_throttled(uid,secs=5):
    now=time.time()
    if now-_cb_last.get(uid,0)<secs: return True
    _cb_last[uid]=now; return False

def clean_symbol(text):
    s=(text or "").upper().strip().replace("$","").replace("/","").replace("-","")
    for suf in ("USDT","USDC","PERP","USD"):
        if s.endswith(suf) and len(s)>len(suf): s=s[:-len(suf)]
    return s if re.fullmatch(r"[A-Z0-9]{1,12}",s) else ""

_cooldown={}

async def gate(update):
    user=update.effective_user
    lang=get_user_lang(user.id)
    if is_maintenance() and user.id!=ADMIN_ID:
        await update.message.reply_text(t("maintenance",lang,contact=(CONTACT_LINK or CHANNEL_LINK))); return "maintenance",False
    rec=touch_user(user); st,day=user_status(user.id,rec)
    if st=="blocked":
        await update.message.reply_text(t("blocked",lang,contact=(CONTACT_LINK or CHANNEL_LINK))); return st,False
    if st=="warning":
        left=VIP_FORCE_DAY-day
        await update.message.reply_text(t("warning_trial",lang,left=left))
    if st not in ("admin", "grace"):
        if time.time()-_cooldown.get(user.id,0)<3:
            await update.message.reply_text(t("wait_3s",lang)); return st,False
        _cooldown[user.id]=time.time()
    return st,True

async def cmd_start(update,ctx):
    if is_maintenance() and update.effective_user.id!=ADMIN_ID:
        lang=get_user_lang(update.effective_user.id)
        await update.message.reply_text(t("maintenance",lang,contact=(CONTACT_LINK or CHANNEL_LINK))); return
    u=update.effective_user; uid=str(u.id); lang=get_user_lang(u.id)
    if ctx.args and len(ctx.args)>0 and ctx.args[0].startswith("ref_"):
        try:
            referrer_id=int(ctx.args[0][4:])
            if referrer_id!=u.id:
                is_new=uid not in store.data["users"]
                if is_new:
                    awarded=False
                    with store.lock:
                        ref_uid=str(referrer_id)
                        if ref_uid in store.data["users"]:
                            store.data["users"][ref_uid]["points"]=store.data["users"][ref_uid].get("points",0)+POINTS_REFERRAL
                            store.save("users"); awarded=True
                    if awarded:
                        new_pts,reward=check_points_reward(referrer_id)
                        try:
                            ref_lang=get_user_lang(referrer_id)
                            if ref_lang=="en":
                                msg=f"🎉 Someone joined via your link!\n💰 +{POINTS_REFERRAL} points\n📊 Balance: {new_pts}/{VIP_THRESHOLD}"
                                if reward: msg+=f"\n\n🎁 <b>Congrats!</b> Reached {VIP_THRESHOLD} → VIP {reward} day free!"
                            else:
                                msg=f"🎉 شخص جديد انضم عبر رابطك!\n💰 +{POINTS_REFERRAL} نقطة\n📊 رصيدك: {new_pts}/{VIP_THRESHOLD}"
                                if reward: msg+=f"\n\n🎁 <b>مبروك!</b> وصلت {VIP_THRESHOLD} → VIP {reward} يوم مجاناً!"
                            await ctx.bot.send_message(referrer_id,msg,parse_mode=ParseMode.HTML)
                        except Exception as _ex: log.debug('ignored: %s', _ex)
        except Exception as _ex: log.debug('ignored: %s', _ex)
    rec=touch_user(u,"/start"); st,day=user_status(u.id,rec)
    reward_pts,reward_days=check_points_reward(u.id)
    if reward_days:
        try:
            if lang=="en": reward_msg=f"🎉 <b>Congrats!</b> Reached {VIP_THRESHOLD} points\n✅ You got <b>VIP {reward_days} day free</b>!"
            else: reward_msg=f"🎉 <b>مبروك!</b> وصلت {VIP_THRESHOLD} نقطة\n✅ حصلت على <b>VIP {reward_days} يوم مجاناً</b>!"
            await update.message.reply_text(reward_msg,parse_mode=ParseMode.HTML)
        except Exception as _ex: log.debug('ignored: %s', _ex)
        rec["points"]=reward_pts
    bot_username=ctx.application.bot_data.get("username","")
    ref_link=f"https://t.me/{bot_username}?start=ref_{u.id}" if bot_username else None
    if lang=="en":
        rows=[[_btn("📊 My Portfolio",callback_data="my_portfolio")]]
        if ref_link: rows.append([_btn("🔗 Referral Link",copy_text=CopyTextButton(text=ref_link))])
        rows+=[ [_btn("💎 Subscribe to VIP ✨",url=VIP_INVITE_LINK)],
            [_btn("🆓 Signals Channel",url=CHANNEL_LINK)],
            [_btn("📞 Contact",url=CONTACT_URL)]]
        ref_text=f"\n\n🔗 Your link:\n<code>{ref_link}</code>" if ref_link else ""
        welcome=(f"Welcome {u.first_name}! 👋\n\nSend any coin symbol to analyze.\n\n"
            f"{points_visual(rec.get('points',0))}\n\n📌 <b>Ways to earn points:</b>\n"
            f"• Daily login = <b>{POINTS_DAILY}</b>\n• Share channel/bot link = <b>{POINTS_PROMO} points</b>\n"
            f"• Invite new subscriber = <b>{POINTS_REFERRAL} points</b>\n\n"
            f"🎁 {VIP_THRESHOLD} points = VIP {VIP_REWARD_DAYS} day free{ref_text}")
    else:
        rows=[[_btn("📊 محفظتي",callback_data="my_portfolio")]]
        if ref_link: rows.append([_btn("🔗 رابط الإحالة",copy_text=CopyTextButton(text=ref_link))])
        rows+=[ [_btn("💎 اشترك في VIP ✨",url=VIP_INVITE_LINK)],
            [_btn("🆓 قناة التوصيات",url=CHANNEL_LINK)],
            [_btn("📞 تواصل",url=CONTACT_URL)]]
        ref_text=f"\n\n🔗 رابطك:\n<code>{ref_link}</code>" if ref_link else ""
        welcome=(f"أهلاً {u.first_name}! 👋\n\nأرسل اسم أي عملة لتحليلها.\n\n"
            f"{points_visual(rec.get('points',0))}\n\n📌 <b>طرق جمع النقاط:</b>\n"
            f"• دخول يومي = <b>{POINTS_DAILY}</b>\n• نشر رابط القناة أو البوت = <b>{POINTS_PROMO} نقاط</b>\n"
            f"• دعوة مشترك جديد = <b>{POINTS_REFERRAL} نقطة</b>\n\n"
            f"🎁 {VIP_THRESHOLD} نقطة = VIP {VIP_REWARD_DAYS} يوم مجاناً{ref_text}")
    await update.message.reply_text(welcome,reply_markup=InlineKeyboardMarkup(rows),
                                    parse_mode=ParseMode.HTML,link_preview_options=NO_PREVIEW)

async def cmd_help(update,ctx):
    touch_user(update.effective_user,"/help")
    u=update.effective_user; lang=get_user_lang(u.id)
    rec=store.data["users"].get(str(u.id),{})
    st,_=user_status(u.id,rec)
    if st in ("admin","vip"):
        await update.message.reply_text(
            "ℹ️ <b>مساعدة VIP</b>\n\n📝 إرسال رمز عملة → تحليل + 4 أهداف\n"
            "📋 /menu — قائمة VIP\n💎✨ /golden — الفرصة الذهبية\n"
            "🎯 /daily — صفقة اليوم\n📊 /futures BTC — الفيوتشر\n"
            "📈 /portfolio — محفظتي\n🎯 /points — نقاطي\n🔗 /myref — رابط الإحالة"
            if lang=="ar" else
            "ℹ️ <b>VIP Help</b>\n\n📝 Send coin symbol → analysis + 4 targets\n"
            "📋 /menu — VIP menu\n💎✨ /golden — Golden Setup\n"
            "🎯 /daily — Daily trade\n📊 /futures BTC — Futures data\n"
            "📈 /portfolio — My portfolio\n🎯 /points — My points\n🔗 /myref — Referral link",
            parse_mode=ParseMode.HTML); return
    await update.message.reply_text(
        "ℹ️ مساعدة Ryma Crypto\n\n📝 إرسال رمز عملة للتحليل\n🆔 /myid\n💎 /vip\n📈 /portfolio\n🎯 /points\n🔗 /myref"
        if lang=="ar" else
        "ℹ️ Ryma Crypto Help\n\n📝 Send coin symbol to analyze\n🆔 /myid\n💎 /vip\n📈 /portfolio\n🎯 /points\n🔗 /myref")

async def cmd_myid(update,ctx):
    touch_user(update.effective_user,"/myid")
    await update.message.reply_text(f"🆔 رقم الحساب: {update.effective_user.id}")

async def cmd_vip(update,ctx):
    u=update.effective_user; touch_user(u,"/vip")
    kb=InlineKeyboardMarkup([
        [_btn("💎 اشترك الآن ✨",url=VIP_INVITE_LINK)],
        [_btn("🆓 قناة التوصيات المجانية",url=CHANNEL_LINK)],
        [_btn("📞 تواصل معنا",url=CONTACT_URL)]])
    await update.message.reply_text(build_vip_page(),reply_markup=kb)


async def _is_channel_admin_user(update):
    u=update.effective_user
    return bool(u and ADMIN_ID and u.id==ADMIN_ID)

async def cmd_pinfreeinfo(update,ctx):
    if not await _is_channel_admin_user(update): return
    if not CHANNEL_ID:
        await update.message.reply_text("CHANNEL_ID غير مضبوط في Railway"); return
    body=("💎 <b>RYMA CRYPTO VIP</b>\n\n"
          "ماذا ستحصل عليه عند الانضمام؟\n"
          "✅ إشارات Futures حصرية وتحليلات إضافية\n"
          "✅ دخول واحد + أربعة أهداف + وقف خسارة واحد\n"
          "✅ متابعة تحقق الأهداف والوقف\n"
          "✅ رادارات الفرص والحيتان والسيولة والشورت\n"
          "✅ تنبيهات VIP وميزات إضافية\n\n"
          "📩 الأسعار والتفاصيل عبر التواصل المباشر.\n"
          "⚠️ لا توجد أرباح مضمونة؛ التداول ينطوي على مخاطر.")
    kb=InlineKeyboardMarkup([[
        _btn("📋 مميزات VIP والتفاصيل",url="https://t.me/rym_rima1"),
        _btn("💎 الاشتراك في VIP",url=VIP_INVITE_LINK)
    ]])
    try:
        msg=await ctx.bot.send_message(CHANNEL_ID,body,parse_mode=ParseMode.HTML,reply_markup=kb,protect_content=PROTECT)
        await ctx.bot.pin_chat_message(CHANNEL_ID,msg.message_id,disable_notification=True)
        await update.message.reply_text("✅ نُشر وثُبّت منشور تعريف VIP في القناة المجانية.")
    except Exception as e: await update.message.reply_text(f"تعذر النشر/التثبيت: {str(e)[:180]}")


async def cmd_clearfree(update,ctx):
    if not await _is_channel_admin_user(update): return
    if not CHANNEL_ID:
        await update.message.reply_text("CHANNEL_ID غير مضبوط في Railway"); return
    with store.lock:
        rows=list(store.data.setdefault("settings",{}).get("free_channel_posts",[]))
    deleted=skipped=failed=0; keep=[]
    for rec in rows:
        mid=int(rec.get("message_id",0) or 0); created=int(rec.get("created_at",0) or 0)
        if not mid: continue
        if now_s()-created>47*3600:
            skipped+=1; keep.append(rec); continue
        try:
            await ctx.bot.delete_message(CHANNEL_ID,mid); deleted+=1
        except Exception:
            failed+=1; keep.append(rec)
    with store.lock:
        store.data.setdefault("settings",{})["free_channel_posts"]=keep
        store.save("settings")
    await update.message.reply_text(
        f"🧹 انتهى التنظيف: حذف {deleted} منشوراً من منشورات البوت.\n"
        f"تجاوز {skipped} منشوراً أقدم من حد الحذف، وفشل حذف {failed}.\n\n"
        "ملاحظة: لا يستطيع Bot API جلب أو حذف كامل تاريخ القناة؛ المنشورات القديمة غير المسجلة تُحذف من إدارة Telegram يدوياً.")

async def cmd_pinvipinfo(update,ctx):
    if not await _is_channel_admin_user(update): return
    if not VIP_CHANNEL_ID:
        await update.message.reply_text("VIP_CHANNEL_ID غير مضبوط في Railway"); return
    body=("💎 <b>RYMA CRYPTO VIP</b>\n\n"
          "كل أدواتك وخدماتك في مكان واحد. اضغط الزر لفتح القائمة الخاصة بالمشتركين:\n"
          "🐋 رادارات الحيتان والسيولة\n⚡ الفرص المبكرة والانفجارات\n🔻 رادار الشورت والفرص الذهبية\n📊 بيانات الفيوتشر والصفقات النشطة")
    kb=InlineKeyboardMarkup([[_btn("📋 فتح قائمة الرادارات والفرص والخدمات",callback_data="vip_menu")]])
    try:
        msg=await ctx.bot.send_message(VIP_CHANNEL_ID,body,reply_markup=kb,protect_content=PROTECT)
        await ctx.bot.pin_chat_message(VIP_CHANNEL_ID,msg.message_id,disable_notification=True)
        await update.message.reply_text("✅ نُشر وثُبّت منشور ميزات VIP.")
    except Exception as e: await update.message.reply_text(f"تعذر النشر/التثبيت: {str(e)[:180]}")

async def cmd_menu(update,ctx):
    touch_user(update.effective_user,"/menu")
    u=update.effective_user; rec=store.data["users"].get(str(u.id),{})
    st,_=user_status(u.id,rec)
    if st=="admin":
        await update.message.reply_text(build_admin_menu_text(),reply_markup=keyboard_admin_menu(),parse_mode=ParseMode.HTML); return
    if st not in ("vip","trial","warning"):
        kb=InlineKeyboardMarkup([[_btn("💎 اشترك في VIP",url=VIP_INVITE_LINK)]])
        await update.message.reply_text("🔒 القائمة لمشتركي VIP فقط",reply_markup=kb); return
    await update.message.reply_text(build_vip_menu_text(),reply_markup=keyboard_vip_menu())

async def cmd_daily(update,ctx):
    u=update.effective_user
    if not u: return
    rec=store.data["users"].get(str(u.id),{}); st,_=user_status(u.id,rec)
    if st not in ("admin","vip","trial","warning"):
        kb=InlineKeyboardMarkup([[_btn("💎 اشترك في VIP",url=VIP_INVITE_LINK)]])
        await update.message.reply_text("🔒 الأمر حصري للمشتركين",reply_markup=kb); return
    touch_user(u,"/daily")
    wait=await update.message.reply_text("🎯 جلب Top Movers...")
    try:
        longs,shorts=await asyncio.to_thread(_build_daily_lists)
        if not longs and not shorts:
            await wait.edit_text("🎯 لا توجد صفقات مطابقة حالياً بمعايير العقل المركزي."); return
        await wait.delete()
        for idx,item in enumerate(longs,1):
            txt=_format_daily_card(item["res"],f"🟢 LONG {idx}",item.get("change",0),item.get("volume",0))
            await update.message.reply_text(txt,parse_mode=ParseMode.HTML,link_preview_options=NO_PREVIEW)
            await asyncio.sleep(0.7)
        for idx,item in enumerate(shorts,1):
            txt=_format_daily_card(item["res"],f"🔴 SHORT {idx}",item.get("change",0),item.get("volume",0))
            await update.message.reply_text(txt,parse_mode=ParseMode.HTML,link_preview_options=NO_PREVIEW)
            await asyncio.sleep(0.7)
        await update.message.reply_text(f"📊 النتيجة: {len(longs)} LONG + {len(shorts)} SHORT\n\n"
            f"💡 الصفقات جاهزة للنشر يدوياً\n\n{RISK_WARNING_AR}",parse_mode=ParseMode.HTML)
    except Exception as e:
        log.exception("daily"); await wait.edit_text(f"⚠️ {str(e)[:200]}")

async def cmd_portfolio(update,ctx):
    u=update.effective_user; uid=str(u.id); touch_user(u,"/portfolio")
    port=store.data["portfolios"].get(uid,[])
    if not port:
        await update.message.reply_text("محفظتك فارغة. استخدم زر (إضافة للمحفظة) في أي تحليل."); return
    msg="📊 <b>محفظتك الاستثمارية:</b>\n\n"; total_pnl=0
    for item in port:
        p,_=live_price(item["sym"])
        if p:
            pnl=(p-item["entry"])*(item["amount"]/item["entry"]); total_pnl+=pnl
            emoji="🟢" if pnl>=0 else "🔴"
            msg+=f"{emoji} <b>#{item['sym']}</b> | دخل: {fmt(item['entry'])} | حالي: {fmt(p)}\n"
            msg+=f"   استثمرت: ${item['amount']} | الربح: {pnl:+.2f}$\n\n"
    msg+=f"━━━━━━━━━━━━━━━\nإجمالي الأرباح/الخسائر: <b>{total_pnl:+.2f}$</b>"
    await update.message.reply_text(msg,parse_mode=ParseMode.HTML)

async def cmd_myref(update,ctx):
    u=update.effective_user
    bot_username=ctx.application.bot_data.get("username","")
    if not bot_username:
        await update.message.reply_text("⚠️ غير متاح حالياً، جرب بعد دقيقة"); return
    ref_link=f"https://t.me/{bot_username}?start=ref_{u.id}"
    rec=store.data["users"].get(str(u.id),{}); pts=rec.get("points",0)
    await update.message.reply_text(
        f"🔗 <b>رابط الإحالة الخاص بك:</b>\n\n<code>{ref_link}</code>\n\n"
        f"💰 كل مشترك جديد = <b>{POINTS_REFERRAL} نقطة</b>\n\n"
        f"🎯 نقاطك: <b>{pts}/{VIP_THRESHOLD}</b>\n{points_visual(pts)}",
        parse_mode=ParseMode.HTML,link_preview_options=NO_PREVIEW)

async def cmd_points(update,ctx):
    u=update.effective_user; rec=store.data["users"].get(str(u.id),{}); pts=rec.get("points",0)
    bot_username=ctx.application.bot_data.get("username","")
    ref_link=f"https://t.me/{bot_username}?start=ref_{u.id}" if bot_username else "—"
    await update.message.reply_text(
        f"🎯 <b>نقاطك:</b> {pts}/{VIP_THRESHOLD}\n\n{points_visual(pts)}\n\n"
        f"📌 <b>طرق جمع النقاط:</b>\n• دخول يومي = <b>{POINTS_DAILY}</b>\n"
        f"• نشر رابط القناة أو البوت = <b>{POINTS_PROMO} نقاط</b>\n"
        f"• دعوة مشترك جديد = <b>{POINTS_REFERRAL} نقطة</b>\n\n"
        f"🔗 <b>رابط البوت (إحالتك):</b>\n<code>{ref_link}</code>\n\n"
        f"📢 <b>قناة التوصيات:</b>\n<code>{CHANNEL_LINK}</code>\n\n"
        f"🎁 عند {VIP_THRESHOLD} نقطة = <b>VIP {VIP_REWARD_DAYS} يوم مجاناً</b>",
        parse_mode=ParseMode.HTML)

@admin_only
async def cmd_addpoints(update,ctx):
    if len(ctx.args)<2:
        await update.message.reply_text(
            "📝 <b>الصيغة:</b>\n/addpoints ID POINTS [reason]\n\n"
            f"مثال: <code>/addpoints 123456789 {POINTS_PROMO} ترويج</code>",parse_mode=ParseMode.HTML); return
    try:
        target_uid=int(ctx.args[0]); pts=int(ctx.args[1])
        reason=" ".join(ctx.args[2:]) if len(ctx.args)>2 else "مكافأة"
        with store.lock:
            exists=str(target_uid) in store.data["users"]
            if exists:
                store.data["users"][str(target_uid)]["points"]=store.data["users"][str(target_uid)].get("points",0)+pts
                store.save("users"); new_pts=store.data["users"][str(target_uid)]["points"]
        if not exists:
            await update.message.reply_text("❌ المستخدم غير موجود"); return
        await update.message.reply_text(
            f"✅ +{pts} نقطة → <code>{target_uid}</code>\n📝 السبب: {reason}\n📊 رصيده: {new_pts}/{VIP_THRESHOLD}",
            parse_mode=ParseMode.HTML)
        final_pts,reward=check_points_reward(target_uid)
        try:
            msg=f"🎁 حصلت على <b>+{pts} نقطة</b> ({reason})\n📊 رصيدك: {new_pts}/{VIP_THRESHOLD}"
            if reward: msg+=f"\n\n🎉 <b>مبروك!</b> {VIP_THRESHOLD} نقطة → VIP {reward} يوم مجاناً!"
            await ctx.bot.send_message(target_uid,msg,parse_mode=ParseMode.HTML)
        except Exception as _ex: log.debug('ignored: %s', _ex)
    except ValueError: await update.message.reply_text("⚠️ صيغة خاطئة")

@admin_only
async def cmd_cross(update,ctx):
    """Legacy /cross shortcut now runs the canonical AI market scan."""
    wait=await update.message.reply_text("🤖 جارٍ فحص فرص AI...")
    try:
        syms=await asyncio.to_thread(top_symbols,20)
        rows=await asyncio.to_thread(scan_sync,syms[:20],3)
        rows.sort(key=lambda r:({"A+":4,"A":3,"B":2,"C":1}.get(r.get("grade"),0),float(r.get("score",0))),reverse=True)
        if not rows:
            await wait.edit_text("⚠️ لم تتوفر نتائج AI. تحقق من مفتاح المزود والبيانات."); return
        lines=["🤖 <b>مسح فرص السوق بواسطة AI</b>","━━━━━━━━━━━━━━━━",""]
        for r in rows[:12]:
            side="🟢 شراء" if r["side"]==1 else "🔴 بيع"
            lines.append(f"{side} <b>#{r['sym']}</b> · درجة {r['grade']} · {fmt(r['price'])}")
            lines.append(f"  دخول {fmt(r['lv']['entry'])} | وقف {fmt(r['lv']['sl'])} | مرجع1 {fmt(r['lv']['tps'][0]['px'])}")
        await wait.edit_text("\n".join(lines)[:3900],parse_mode=ParseMode.HTML,link_preview_options=NO_PREVIEW)
    except Exception as ex:
        log.exception("AI scan command")
        await wait.edit_text(f"⚠️ تعذر مسح AI: {str(ex)[:180]}")

@vip_only
async def cmd_active(update,ctx):
    act=active_signals()
    if not act: await update.message.reply_text("📊 لا توجد صفقات نشطة"); return
    act.sort(key=lambda p:-p.get("created",0))
    lines=[f"📊 الصفقات النشطة ({len(act)}/{MAX_OPEN})",""]
    for p in act[:20]:
        side_icon="🟢" if p["side"]==1 else "🔴"
        decision="🟢 شراء" if p["side"]==1 else "🔴 بيع"
        cur_r=p.get("realized",0.0); tp_hits=sum(1 for t in p["tps"] if t["hit"])
        lines+=[f"{side_icon} #{p['coin']}/{p['tf']} R:{cur_r:+.2f} TP:{tp_hits}/4",f"   🎯 القرار المتوقع: {decision}"]
    await update.message.reply_text("\n".join(lines)[:4000],link_preview_options=NO_PREVIEW)

@vip_only
async def cmd_predict(update,ctx):
    wait=await update.message.reply_text("🔮 جارٍ الفحص...")
    try:
        syms=await asyncio.to_thread(top_symbols,40)
        preds=await asyncio.to_thread(predictive_scan,syms[:30])
        if not preds: await wait.edit_text("🔮 لا توجد عملات"); return
        lines=["🔮 رادار التنبؤ (أنظمة LONG/SHORT على 2H — شرط واحد ناقص):",""]
        for p in preds[:7]:
            icon="🟢" if p["direction"]=="LONG" else "🔴"
            decision="🟢 شراء" if p["direction"]=="LONG" else "🔴 بيع"
            lines.append(f"{icon} #{p['sym']} — {p['score']}/10")
            for r in p["reasons"][:3]: lines.append(f"   ✅ {r}")
            lines+=[f"   🎯 القرار المتوقع: {decision}",""]
        await wait.edit_text("\n".join(lines),link_preview_options=NO_PREVIEW)
    except Exception as e: await wait.edit_text(f"⚠️ {str(e)[:150]}")

@vip_only
async def cmd_whales(update,ctx):
    wait=await update.message.reply_text("🐋 فحص الصفقات الكبيرة...")
    syms=await asyncio.to_thread(top_symbols,30); rows=[]
    for s in syms[:15]:
        w,largest,bv,sv=await asyncio.to_thread(whale_radar,s)
        if w and w>=1: rows.append((s,w,largest,bv,sv))
    lines=[]
    if rows:
        rows.sort(key=lambda x:-x[2])
        lines+=["🐋 <b>رادار الصفقات الكبيرة (فوق 5 آلاف دولار)</b>","━━━━━━━━━━━━━━━━",""]
        for s,w,largest,bv,sv in rows[:10]:
            total=bv+sv; buy_pct=(bv/total*100) if total>0 else 0
            direction="🟢 شراء" if buy_pct>55 else ("🔴 بيع" if buy_pct<45 else "⚖️ متذبذب")
            lines+=[f"🐋 <b>#{s}</b>",f"   🔢 {w} صفقة كبيرة",f"   💰 أكبر صفقة: <b>${largest:,.0f}</b>",
                    f"   📊 الاتجاه: <b>{direction}</b> ({buy_pct:.0f}%)",f"   🎯 القرار المتوقع: {direction}",""]
    else:
        fallback_syms=await asyncio.to_thread(top_symbols,5)
        lines+=["🐋 <b>لا توجد صفقات كبيرة حالياً على Binance</b>","👇 إليك أنشط العملات للمراقبة:",""]
        for s in fallback_syms: lines.append(f"• #{s} — 🎯 القرار المتوقع: مراقبة")
    if ETHERSCAN_KEY and ETH_WATCH:
        eth_flows=await asyncio.to_thread(eth_exchange_flows,1)
        if eth_flows: lines+=["","🔷 <b>تدفقات ETH من عناوين البورصات (آخر ساعة):</b>"]+eth_flows
    if WHALE_ALERT_KEY:
        onchain=await asyncio.to_thread(whale_alert_recent,1_000_000)
        if onchain: lines+=["","🌍 <b>تحويلات on-chain كبيرة (آخر 60 دقيقة):</b>"]+onchain[:6]
    await wait.edit_text("\n".join(lines)[:4000],parse_mode=ParseMode.HTML,link_preview_options=NO_PREVIEW)

@vip_only
async def cmd_liquidity(update,ctx):
    if not ctx.args: await update.message.reply_text("مثال: /liquidity BTC"); return
    sym=clean_symbol(ctx.args[0]); wait=await update.message.reply_text(f"💧 تحليل {sym}...")
    liq=await asyncio.to_thread(liquidity_radar,sym)
    if not liq: await wait.edit_text("💧 لا توجد بيانات"); return
    bias="🟢 ضغط شراء" if liq["ratio"]>0.55 else ("🔴 ضغط بيع" if liq["ratio"]<0.45 else "⚖️")
    decision="🟢 شراء" if liq["ratio"]>0.55 else ("🔴 بيع" if liq["ratio"]<0.45 else "⚖️ حياد")
    await wait.edit_text(f"💧 {sym}\n🟢 ${liq['bids']:,.0f}\n🔴 ${liq['asks']:,.0f}\n"
        f"📊 {liq['ratio']*100:.1f}% | {bias}\n\n🎯 القرار المتوقع: {decision}")

@vip_only
async def cmd_futures(update,ctx):
    if not ctx.args: await update.message.reply_text("مثال: /futures BTC"); return
    sym=clean_symbol(ctx.args[0]); wait=await update.message.reply_text(f"⏳ {sym}...")
    try:
        oi=await asyncio.to_thread(futures_oi_history,sym,"4h",20)
        fr=await asyncio.to_thread(futures_funding_rate,sym)
        ls=await asyncio.to_thread(futures_long_short_ratio,sym)
        lines=[f"📊 <b>الفيوتشر - {sym}/USDT</b>","━━━━━━━━━━━━━━━━",""]
        if oi and oi.get("current",0)>0:
            lines.append(f"📈 OI: <code>{oi['current']:,.0f}</code>")
            if oi.get("change_pct",0)!=0:
                icon="🟢" if oi["change_pct"]>0 else "🔴"
                lines.append(f"{icon} تغير OI: <b>{oi['change_pct']:+.2f}%</b>")
        else: lines.append("📈 OI: <i>لا توجد بيانات</i>")
        if fr is not None:
            icon="🟢" if fr>0 else "🔴"; lines.append(f"{icon} Funding: <b>{fr:+.4f}%</b>")
        else: lines.append("💰 Funding: <i>لا توجد بيانات</i>")
        if ls is not None:
            icon="🟢" if ls>1.2 else ("🔴" if ls<0.83 else "⚖️")
            lines.append(f"{icon} L/S: <b>{ls}</b>")
        else: lines.append("⚖️ L/S: <i>لا توجد بيانات</i>")
        sig=await asyncio.to_thread(futures_signal,sym)
        if sig and sig["direction"]:
            decision="🟢 شراء" if sig['direction']=='LONG' else "🔴 بيع"
            lines+=["","━━━━━━━━━━━━━━━━",
                f"🎯 <b>الإشارة: {'🟢 شراء (LONG)' if sig['direction']=='LONG' else '🔴 بيع (SHORT)'}</b>",
                f"💪 القوة: {sig['confidence']} (Score: {sig['score']:+d})",
                f"🎯 <b>القرار المتوقع: {decision}</b>","","🔍 <b>الأسباب:</b>"]
            for r in sig["reasons"][:5]: lines.append(f"  • {r}")
        else: lines+=["","━━━━━━━━━━━━━━━━","⚖️ <b>لا توجد إشارة واضحة</b>"]
        await wait.edit_text("\n".join(lines),parse_mode=ParseMode.HTML,link_preview_options=NO_PREVIEW)
    except Exception as e:
        log.exception("futures")
        try: await wait.edit_text(f"⚠️ {str(e)[:150]}")
        except Exception as _ex: log.debug('ignored: %s', _ex)

@vip_only
async def cmd_golden(update,ctx):
    wait=await update.message.reply_text("💎 جارٍ البحث...\n⏳ فحص 500 عملة")
    try: running_loop=asyncio.get_running_loop()
    except RuntimeError: running_loop=asyncio.new_event_loop()
    async def update_progress(processed,total,found):
        try:
            await wait.edit_text(
                f"💎 <b>جارٍ المسح الشامل...</b>\n\n📊 تم فحص: <b>{processed}</b> من <b>{total}</b> عملة\n"
                f"🎯 تم إيجاد: <b>{found}</b> فرصة حتى الآن\n\n⏳ يرجى الانتظار...",parse_mode=ParseMode.HTML)
        except Exception as _ex: log.debug('ignored: %s', _ex)
    def sync_progress(proc,tot,fnd):
        try: asyncio.run_coroutine_threadsafe(update_progress(proc,tot,fnd),running_loop)
        except Exception as _ex: log.debug('ignored: %s', _ex)
    try:
        results=await asyncio.to_thread(golden_scan,2,sync_progress)
        if not results:
            syms=await asyncio.to_thread(top_symbols,20,True)
            near_misses=[]
            for s in syms[:8]:
                try:
                    r=await asyncio.to_thread(golden_score,s,True,True)
                    if r: near_misses.append(r)
                except Exception: continue
            near_misses.sort(key=lambda x:-x["score"])
            msg="💎 <b>لا توجد فرصة ذهبية حالياً</b>\n\n"
            if near_misses:
                msg+="🔍 <b>أقرب العملات للفرصة (Score):</b>\n"
                for nm in near_misses[:3]:
                    msg+=f"<b>#{nm['sym']}</b> — النقاط: {nm['score']}\n  ↳ {', '.join(nm['reasons'][:4])}\n\n"
            msg+="💡 <b>ملاحظة:</b> لم يجد نموذج AI فرصة بدرجة كافية في هذه الجولة."
            await wait.edit_text(msg,parse_mode=ParseMode.HTML,link_preview_options=NO_PREVIEW); return
        await wait.delete()
        for g in results:
            txt=format_golden_post(g,"vip")
            await update.message.reply_text(txt,parse_mode=ParseMode.HTML,link_preview_options=NO_PREVIEW)
            await asyncio.sleep(1)
    except Exception as e:
        log.exception("golden")
        try: await wait.edit_text(f"⚠️ {str(e)[:200]}")
        except Exception as _ex: log.debug('ignored: %s', _ex)

@vip_only
async def cmd_alpha_radar_v2(update,ctx):
    wait=await update.message.reply_text("🚀 <b>رادار النخبة (Alpha/Web3/DEX)</b>\n⏳ جلب الترند + فحص...",parse_mode=ParseMode.HTML)
    try:
        trending_url="https://api.coingecko.com/api/v3/search/trending"
        r=await asyncio.to_thread(requests.get,trending_url,timeout=10)
        trending_coins=r.json().get("coins",[]) if r.status_code==200 else []
        if not trending_coins:
            await wait.edit_text("⚠️ تعذر جلب بيانات الزخم"); return
        lines=["💎 <b>رادار النخبة (Alpha/Web3/DEX)</b>","━━━━━━━━━━━━━━━━",
            "🔍 <i>مستبعد: BTC, ETH, BNB, العملات الأساسية والستيبل</i>",""]
        count=0
        for item in trending_coins:
            if count>=6: break
            cd=item.get("item",{}); symbol=(cd.get("symbol","") or "").upper()
            name=cd.get("name",""); rank=cd.get("market_cap_rank","N/A"); score=cd.get("score",0)
            if symbol in ALPHA_MAJORS_EXCLUDE: continue
            pd_=cd.get("data",{}) or {}
            ch_raw=(pd_.get("price_change_percentage_24h") or {}).get("usd",0)
            try: change=float(ch_raw or 0)
            except Exception: change=0.0
            try:
                ai=await asyncio.to_thread(get_analysis,symbol)
                ai_side="🟢 شراء" if ai["side"]==1 else "🔴 بيع"
                ai_grade=ai.get("grade","C")
            except Exception:
                continue
            emoji="🟢" if ai["side"]==1 else "🔴"
            lines+=[f"{emoji} <b>{name} ({symbol})</b>",f"   📊 ترتيب: #{rank} | زخم خارجي: {score} | 24س: {change:+.1f}%",
                    f"   🤖 قرار AI: {ai_side} · درجة {ai_grade}",""]
            count+=1
        if count==0:
            await wait.edit_text("⚠️ لا توجد عملات Alpha/Web3 في الترند حالياً"); return
        lines+=["━━━━━━━━━━━━━━━━","💡 <b>استراتيجية:</b>",
            "1. هذه العملات جديدة/صغيرة (Web3, DEX, Alpha)",
            "2. ابحث عن الرمز في محفظتك (MetaMask, Trust, إلخ)",
            "3. استخدم حاسبة المخاطر لتحديد الحجم","",RISK_WARNING_AR,f"👤 {BRAND}"]
        await wait.edit_text("\n".join(lines),parse_mode=ParseMode.HTML,link_preview_options=NO_PREVIEW)
    except Exception as e:
        log.exception("alpha_radar_v2")
        try: await wait.edit_text(f"⚠️ {str(e)[:150]}")
        except Exception as _ex: log.debug('ignored: %s', _ex)

@vip_only
async def cmd_explosions(update,ctx):
    wait=await update.message.reply_text("💥 رادار الانفجارات...")
    syms=await asyncio.to_thread(top_symbols,40); rows=[]
    for s in syms[:30]:
        r=await asyncio.to_thread(explosion_radar,s)
        if r: rows.append((s,r))
    if not rows:
        fallback_syms=await asyncio.to_thread(top_symbols,5)
        lines=["💥 <b>لا توجد انفجارات حالياً (السوق هادئ)</b>","👇 إليك أنشط العملات للمراقبة:",""]
        for s in fallback_syms: lines.append(f"• #{s} — 🎯 القرار المتوقع: مراقبة")
        await wait.edit_text("\n".join(lines),parse_mode=ParseMode.HTML,link_preview_options=NO_PREVIEW); return
    rows.sort(key=lambda x:-x[1]["vol_ratio"])
    lines=["💥 رادار الانفجارات:",""]
    for s,r in rows[:10]:
        decision="🟢 شراء" if r["side"]==1 else "🔴 بيع"
        lines+=[f"💥 #{s}: حجم x{r['vol_ratio']} | تغير {r['price_change']:+.2f}% | AI {r['grade']}",f"   🎯 قرار AI: {decision}"]
    await wait.edit_text("\n".join(lines),link_preview_options=NO_PREVIEW)

@vip_only
async def cmd_pump(update,ctx):
    wait=await update.message.reply_text("🚀 عملات صاعدة...")
    syms=await asyncio.to_thread(top_symbols,40); rows=[]
    for s in syms[:30]:
        r=await asyncio.to_thread(pump_radar,s)
        if r: rows.append((s,r))
    if not rows:
        fallback_syms=await asyncio.to_thread(top_symbols,5)
        lines=["🚀 <b>لا توجد عملات صاعدة حالياً (السوق هادئ)</b>","👇 إليك أنشط العملات للمراقبة:",""]
        for s in fallback_syms: lines.append(f"• #{s} — 🎯 القرار المتوقع: مراقبة")
        await wait.edit_text("\n".join(lines),parse_mode=ParseMode.HTML,link_preview_options=NO_PREVIEW); return
    rows.sort(key=lambda x:-x[1]["change_1h"])
    lines=["🚀 عملات في صعود:",""]
    for s,r in rows[:10]:
        lines+=[f"🚀 #{s}: 1س {r['change_1h']:+.2f}% | 4س {r['change_4h']:+.2f}%",f"   🎯 القرار المتوقع: 🟢 شراء"]
    await wait.edit_text("\n".join(lines),link_preview_options=NO_PREVIEW)

@vip_only
async def cmd_plan(update,ctx):
    """/plan dca|grid ... معلومات فقط — بدون تنفيذ."""
    touch_user(update.effective_user,"/plan")
    args = ctx.args or []
    try:
        mode = (args[0] if args else "").lower()
        if mode not in ("dca","grid"):
            msg = (
                "📋 <b>خطط معلوماتية فقط (لا تنفيذ)</b>\n\n"
                "DCA: <code>/plan dca سعر رأس_المال [شرائح] [نسبة_الخطوة]</code>\n"
                "مثال: <code>/plan dca 0.05 500 3 5</code>\n\n"
                "Grid: <code>/plan grid منتصف رأس_المال [عدد] [تباعد%]</code>\n"
                "مثال: <code>/plan grid 65000 1000 6 1.5</code>\n\n"
                "⚠️ البوت لا يرسل أوامر للبورصة."
            )
            await update.message.reply_text(msg, parse_mode=ParseMode.HTML)
            return
        if mode == "dca":
            entry=float(args[1]); cap=float(args[2])
            slices=int(args[3]) if len(args)>3 else 3
            step=float(args[4]) if len(args)>4 else 4.0
            pl=info_dca_plan(entry,cap,slices,step)
            lines=["📥 <b>خطة DCA (معلومات فقط)</b>",f"رأس المال: ${pl['capital']}",f"متوسط دخول تقريبي: {pl['avg_entry']}",""]
            for lv in pl["levels"]:
                lines.append(f"• شريحة {lv['n']}: {lv['price']} ≈ ${lv['amount']} ({lv['qty']})")
            lines+=["", "⚠️ لا تنفيذ تلقائي — للتنبيه والتخطيط اليدوي فقط."]
            await update.message.reply_text("\n".join(lines),parse_mode=ParseMode.HTML)
        else:
            mid=float(args[1]); cap=float(args[2])
            grids=int(args[3]) if len(args)>3 else 6
            sp=float(args[4]) if len(args)>4 else 1.5
            pl=info_grid_plan(mid,cap,grids,sp)
            lines=["▦ <b>خطة Grid (معلومات فقط)</b>",f"المحور: {pl['mid']} | رأس المال: ${pl['capital']}",""]
            for lv in pl["levels"]:
                lines.append(f"• {lv['side']}: {lv['price']} ≈ ${lv['amount']}")
            lines+=["", "⚠️ لا تنفيذ تلقائي — للمستويات على الشارت يدوياً."]
            await update.message.reply_text("\n".join(lines),parse_mode=ParseMode.HTML)
    except Exception:
        await update.message.reply_text("صيغة غير صحيحة. مثال: /plan dca 0.05 500 3 5")

async def cmd_spot(update,ctx):
    wait=await update.message.reply_text("🌱 جارٍ مسح فرص السبوت (أفق 1–2 شهر)...")
    try:
        rows=await asyncio.to_thread(spot_opportunities,12)
        lang=get_user_lang(update.effective_user.id)
        txt=build_spot_text(rows,lang)
        await wait.edit_text(txt[:4000],parse_mode=ParseMode.HTML,link_preview_options=NO_PREVIEW)
    except Exception as e:
        log.exception("cmd_spot")
        try: await wait.edit_text(f"⚠️ {str(e)[:150]}")
        except Exception: pass

async def cmd_bottoms(update,ctx):
    wait=await update.message.reply_text("📉 رادار القيعان...")
    syms=await asyncio.to_thread(top_symbols,70); rows=[]
    for s in syms[:55]:
        r=await asyncio.to_thread(bottom_radar,s)
        if r: rows.append((s,r))
    if not rows: await wait.edit_text("📉 لا توجد قيعان حالياً (السوق في حالة استقرار)."); return
    rows.sort(key=lambda x:x[1]["diff"])
    lines=["📉 رادار القيعان:",""]
    for s,r in rows[:10]:
        lines+=[f"{r['severity']} #{s}",f"   {r['diff']}% تحت EMA200 | RSI {r['rsi']} | تعافي +{r['rebound']}%",
                f"   🎯 القرار المتوقع: 🟢 شراء"]
    await wait.edit_text("\n".join(lines)[:4000],link_preview_options=NO_PREVIEW)

@vip_only
async def cmd_shorts_radar(update,ctx):
    wait=await update.message.reply_text("🔻 فرص الشورت...")
    syms=await asyncio.to_thread(top_symbols,40); rows=[]
    for s in syms[:30]:
        r=await asyncio.to_thread(short_radar,s)
        if r: rows.append((s,r))
    if not rows:
        fallback_syms=await asyncio.to_thread(top_symbols,5)
        lines=["🔻 <b>لا توجد فرص شورت حالياً (السوق يميل للصعود)</b>","👇 إليك أنشط العملات للمراقبة:",""]
        for s in fallback_syms: lines.append(f"• #{s} — 🎯 القرار المتوقع: مراقبة")
        await wait.edit_text("\n".join(lines),parse_mode=ParseMode.HTML,link_preview_options=NO_PREVIEW); return
    lines=["🔻 رادار الشورت:",""]
    for s,r in rows[:10]:
        lines+=[f"🔻 #{s}: RSI {r['rsi']} | {fmt(r['price'])}",f"   🎯 القرار المتوقع: 🔴 بيع"]
    await wait.edit_text("\n".join(lines),link_preview_options=NO_PREVIEW)

@vip_only
async def cmd_alpha(update,ctx):
    wait=await update.message.reply_text("⭐ رادار Alpha...")
    syms=await asyncio.to_thread(top_symbols,50); rows=[]
    for s in syms[:35]:
        r=await asyncio.to_thread(alpha_radar,s)
        if r: rows.append((s,r))
    if not rows: await wait.edit_text("⭐ لا توجد عملات Alpha قوية حالياً."); return
    rows.sort(key=lambda x:-x[1]["change_7d"])
    lines=["⭐ رادار Alpha:",""]
    for s,r in rows[:10]:
        lines+=[f"⭐ #{s} 7ي {r['change_7d']:+.2f}% | 30ي {r['change_30d']:+.2f}% | AI {r['grade']}",f"   🎯 قرار AI: 🟢 شراء"]
    await wait.edit_text("\n".join(lines),link_preview_options=NO_PREVIEW)

@admin_only
async def cmd_patterns(update,ctx):
    if ctx.args:
        sym=clean_symbol(ctx.args[0])
        wait=await update.message.reply_text(f"🕯️ فحص النماذج لـ {sym} على كل الفريمات...")
        try:
            all_pats=[]
            for tf in ["1d","4h","1h","15m"]:
                try:
                    df=await asyncio.to_thread(get_candles,sym,tf,300,300,100)
                    if df.empty or len(df)<100: continue
                    df=add_indicators(df,100); pats=detect_all_patterns(df,tf); all_pats.extend(pats)
                except Exception: continue
            if not all_pats:
                await wait.edit_text(f"🕯️ #{sym} — لا نماذج مؤكدة على أي فريم"); return
            lines=[f"🕯️ <b>نماذج #{sym}</b>","━━━━━━━━━━━━━━━━",""]
            for p in all_pats:
                em="🟢" if p["bias"]=="bullish" else ("🔴" if p["bias"]=="bearish" else "⚪")
                lines.append(f"{em} <b>{p['name']}</b> [{p.get('tf','?').upper()}]")
                if p.get("neckline"): lines.append(f"   📏 Neckline: {fmt(p['neckline'])}")
                lines.append("")
            await wait.edit_text("\n".join(lines),parse_mode=ParseMode.HTML,link_preview_options=NO_PREVIEW)
        except Exception as e: await wait.edit_text(f"⚠️ {str(e)[:150]}")
        return
    wait=await update.message.reply_text(
        "🕯️ <b>جاري فحص النماذج على كل العملات النشطة وكل الفريمات...</b>\n\n⏳ قد يستغرق 30-60 ثانية",parse_mode=ParseMode.HTML)
    try:
        syms=await asyncio.to_thread(top_symbols,40); all_results=[]
        for sym in syms[:25]:
            for tf in ["1d","4h","1h"]:
                try:
                    df=await asyncio.to_thread(get_candles,sym,tf,300,600,100)
                    if df.empty or len(df)<100: continue
                    df=add_indicators(df,100); pats=detect_all_patterns(df,tf)
                    for p in pats: all_results.append({**p,"sym":sym})
                except Exception: continue
        if not all_results:
            await wait.edit_text("🕯️ <b>لا نماذج مؤكدة على السوق حالياً</b>\n\nالسوق في حالة عرضية، انتظر فرصة أفضل.",parse_mode=ParseMode.HTML); return
        by_sym={}
        for p in all_results: by_sym.setdefault(p["sym"],[]).append(p)
        ordered=sorted(by_sym.items(),key=lambda x:-len(x[1]))[:15]
        lines=["🕯️ <b>النماذج المكتشفة على السوق</b>",f"📊 {len(all_results)} نموذج على {len(by_sym)} عملة","━━━━━━━━━━━━━━━━",""]
        for sym,pats in ordered:
            cl=coin_link(sym,"binance_fut"); lines.append(f"<a href='{cl}'>#{sym}</a> 👆")
            for p in pats[:3]:
                em="🟢" if p["bias"]=="bullish" else ("🔴" if p["bias"]=="bearish" else "⚪")
                lines.append(f"  {em} {p['name']} [{p.get('tf','?').upper()}]")
            lines.append("")
        lines+=["━━━━━━━━━━━━━━━━",RISK_WARNING_AR]
        await wait.edit_text("\n".join(lines)[:4000],parse_mode=ParseMode.HTML,link_preview_options=NO_PREVIEW)
    except Exception as e:
        log.exception("patterns_scan")
        try: await wait.edit_text(f"⚠️ {str(e)[:150]}")
        except Exception as _ex: log.debug('ignored: %s', _ex)

@admin_only
async def cmd_share(update,ctx):
    if not ctx.args: await update.message.reply_text("مثال: /share BTC"); return
    sym=clean_symbol(ctx.args[0]); wait=await update.message.reply_text(f"⏳ جارٍ تجهيز {sym}...")
    try:
        res=await asyncio.to_thread(get_analysis,sym,True)
        if res.get("wait"):
            await wait.edit_text("⏳ لا توجد صفقة مؤهلة لـ "+sym+" (انتظار)."); return
        await wait.delete()
        img=await asyncio.to_thread(render_chart,res,"vip")
        await update.message.reply_photo(photo=img)
        await update.message.reply_text("👇 اختر المنصة:",reply_markup=keyboard_share_post(res),link_preview_options=NO_PREVIEW)
    except Exception as e:
        log.exception("share")
        try: await wait.edit_text(f"⚠️ {str(e)[:200]}")
        except Exception as _ex: log.debug('ignored: %s', _ex)

@admin_only
async def cmd_neon(update,ctx):
    if not ctx.args:
        await update.message.reply_text("مثال: /neon BTC"); return
    sym = clean_symbol(ctx.args[0])
    wait = await update.message.reply_text(f"💳 جارٍ توليد بطاقة النيون لـ {sym}...")
    try:
        res = await asyncio.to_thread(get_analysis, sym, True)
        if res.get("wait"):
            await wait.edit_text("⏳ لا توجد صفقة مؤهلة لـ "+sym+" (انتظار)."); return
        card = await asyncio.to_thread(render_trade_card, res, "admin")
        await update.message.reply_photo(photo=card)
        await wait.delete()
    except Exception as e:
        await wait.edit_text(f"⚠️ {str(e)[:150]}")

@admin_only
@admin_only
async def cmd_source(update,ctx):
    "/source [N] — READ-ONLY: shows which engine (TrendSpider or Ryma scanner) published each recent trade."
    try: n=min(max(int(ctx.args[0]) if ctx.args else 15,5),100)
    except (ValueError,TypeError): n=15
    with store.lock:
        rows=[dict(p) for p in store.data.get("signals",[]) if not p.get("shadow")][-n:]
    if not rows:
        await update.message.reply_text("لا توجد صفقات منشورة في السجل بعد."); return
    counts={}
    for p in rows:
        k=str(p.get("trigger") or "غير معروف"); counts[k]=counts.get(k,0)+1
    lines=["🔎 مصدر آخر الصفقات المنشورة (قراءة فقط)",""]
    lines.append("الإجمالي حسب المصدر: "+" · ".join(f"{k}: {v}" for k,v in counts.items()))
    lines.append("")
    for p in reversed(rows):
        ts=p.get("created_at") or p.get("opened_at") or p.get("bar_t")
        try:
            if ts and float(ts)>1e11: ts=float(ts)/1000.0
            when=dt.datetime.fromtimestamp(float(ts),tz=dt.timezone.utc).strftime("%m-%d %H:%M UTC") if ts else "—"
        except Exception: when="—"
        side="LONG" if int(p.get("side",1))>0 else "SHORT"
        lines.append(f"• {p.get('coin','?')} {side} · {p.get('tier','?')} · {p.get('trigger','?')} · {when}")
    await update.message.reply_text("\n".join(lines)[:4000])

RESEARCH_FEE_PCT_PER_SIDE=0.08      # taker fee per side (research assumption)
RESEARCH_SLIP_PCT_PER_SIDE=0.05     # slippage per side (research assumption)

def _approx_replay_2h(df, tf_label, cost_pct=None, last_days=None):
    """RESEARCH ONLY: simplified LONG/SHORT rules on one timeframe, with fees + slippage deducted in R.
    Entry = next bar open, stop 1.5 ATR, target 2R, max 30 bars, conservative tie = stop.
    Reports the full period and the last `last_days` (holdout). Not the live SYS engine."""
    if df is None or len(df)<260: return None
    if cost_pct is None: cost_pct=2*(RESEARCH_FEE_PCT_PER_SIDE+RESEARCH_SLIP_PCT_PER_SIDE)
    d=df.copy()
    c,h,l,v=d["close"].astype(float),d["high"].astype(float),d["low"].astype(float),d["volume"].astype(float)
    d["ema200"]=c.ewm(span=200,adjust=False).mean(); d["ema50"]=c.ewm(span=50,adjust=False).mean()
    d["sma20"]=c.rolling(20).mean(); d["don_hi"]=h.rolling(20).max().shift(1)
    tr=pd.concat([h-l,(h-c.shift()).abs(),(l-c.shift()).abs()],axis=1).max(axis=1)
    d["atr"]=tr.rolling(14).mean(); d["rvol"]=v/v.rolling(20).mean()
    cutoff=(int(d["t"].iloc[-1])-int(last_days)*86_400_000) if last_days else None
    trades=[]; i=220; n=len(d)
    while i<n-2:
        r=d.iloc[i]
        if pd.isna(r["atr"]) or r["atr"]<=0: i+=1; continue
        side=0
        if r["close"]>r["ema200"] and r["close"]>r["don_hi"] and r["rvol"]>1.2: side=1
        elif r["close"]<r["ema200"] and r["ema50"]<r["ema200"] and r["close"]<r["sma20"]-2*r["atr"]: side=-1
        if side==0: i+=1; continue
        entry=float(d.iloc[i+1]["open"]); risk=1.5*float(r["atr"])
        if risk<=0 or entry<=0: i+=1; continue
        stop=entry-risk if side==1 else entry+risk
        tp=entry+2*risk if side==1 else entry-2*risk
        outcome=None; exit_i=min(i+1+30,n-1)
        for j in range(i+1,min(i+1+30,n)):
            bh,bl=float(d.iloc[j]["high"]),float(d.iloc[j]["low"])
            if side==1:
                if bl<=stop: outcome=-1.0; exit_i=j; break
                if bh>=tp: outcome=2.0; exit_i=j; break
            else:
                if bh>=stop: outcome=-1.0; exit_i=j; break
                if bl<=tp: outcome=2.0; exit_i=j; break
        if outcome is None:
            last=float(d.iloc[exit_i]["close"]); outcome=((last-entry)*side)/risk
        cost_R=(cost_pct/100.0)*entry/risk
        trades.append((int(d.iloc[i]["t"]),outcome-cost_R))
        i=exit_i+1
    def _stats(rows):
        if not rows: return {"trades":0}
        vals=[x for _,x in rows]; wins=sum(1 for x in vals if x>0)
        return {"trades":len(vals),"win_rate":round(100*wins/len(vals),1),
                "avg_R":round(sum(vals)/len(vals),2),"total_R":round(sum(vals),1)}
    out={"tf":tf_label,"all":_stats(trades)}
    if cutoff is not None: out["holdout"]=_stats([x for x in trades if x[0]>=cutoff])
    return out

@admin_only
async def cmd_bt2h(update,ctx):
    """/bt2h SYMBOL [days] — RESEARCH: same simplified rules on 2h vs 4h, net of fees+slippage, with a 182-day holdout."""
    if not ctx.args:
        await update.message.reply_text("الاستعمال: /bt2h BEAT 365"); return
    sym=clean_symbol(ctx.args[0].upper())
    try: days=max(200,min(int(ctx.args[1]),730)) if len(ctx.args)>1 else 365
    except ValueError: days=365
    wait=await update.message.reply_text(f"⏳ مقارنة 2h مقابل 4h على {sym} · {days} يوم (بحث فقط، بعد العمولة)")
    def _run():
        out=[]
        for tf in ("4h","2h"):
            bars=int(days*24*3600_000//TF_MS[tf])+260
            rows,_src=v10_futures_history(sym,tf,bars,minimum_override=260)
            df=_rows_to_df(rows,tf,bars)
            out.append(_approx_replay_2h(df,tf,last_days=182))
        return out
    try:
        res=await asyncio.to_thread(_run)
        lines=[f"🔬 مقارنة تقريبية (بحث فقط) · {sym} · {days} يوم","قواعد مبسطة · بعد العمولة والانزلاق ليست محرك SYS الحي",""]
        for r in res:
            if not r: lines.append("لا بيانات"); continue
            a=r["all"]
            lines.append(f"{r['tf']} · كامل: صفقات {a.get('trades',0)} · إصابة {a.get('win_rate','-')}% · متوسط {a.get('avg_R','-')}R · إجمالي {a.get('total_R','-')}R")
            h=r.get("holdout",{})
            lines.append(f"   آخر 182 يوم: صفقات {h.get('trades',0)} · متوسط {h.get('avg_R','-')}R · إجمالي {h.get('total_R','-')}R")
        await wait.edit_text("\n".join(lines)[:4000])
    except Exception as ex:
        log.warning("bt2h failed: %s",ex)
        await wait.edit_text(f"❌ تعذّر التشغيل: {str(ex)[:200]}")

@admin_only
async def cmd_bt2hbatch(update,ctx):
    """/bt2hbatch [COIN ...] — RESEARCH: up to 10 coins, 4h vs 2h, net of fees+slippage, 365d and 182-day holdout."""
    coins=[clean_symbol(c.upper()) for c in (ctx.args or [])][:10] or ["AKE","BEAT","POWER","PIPPIN","EVAA"]
    coins=list(dict.fromkeys(coins))
    wait=await update.message.reply_text(f"⏳ اختبار {len(coins)} عملة: 4h مقابل 2h (365 يوم، بعد العمولة). قد يستغرق عدة دقائق.")
    def _run_one(sym):
        out={}
        for tf in ("4h","2h"):
            bars=int(365*24*3600_000//TF_MS[tf])+260
            rows,_src=v10_futures_history(sym,tf,bars,minimum_override=260)
            df=_rows_to_df(rows,tf,bars)
            out[tf]=_approx_replay_2h(df,tf,last_days=182)
        return out
    results={}
    for k,sym in enumerate(coins,1):
        try: results[sym]=await asyncio.to_thread(_run_one,sym)
        except Exception as ex:
            log.warning("bt2hbatch %s: %s",sym,str(ex)[:120]); results[sym]=None
        try: await wait.edit_text(f"⏳ {k}/{len(coins)} تم: {sym}")
        except Exception: pass
    def _g(r,tf,key,field):
        try: return r[tf][key][field]
        except Exception: return None
    lines=["🔬 اختبار دفعة (بحث فقط، بعد العمولة والانزلاق)","","العملة | 4h كامل | 2h كامل | 4h آخر 182ي | 2h آخر 182ي  (متوسط R)"]
    cols={"4h_all":[],"2h_all":[],"4h_ho":[],"2h_ho":[]}; wins_ho=0; n_ho=0
    for sym in coins:
        r=results.get(sym)
        if not r:
            lines.append(f"{sym}: تعذّر الاختبار"); continue
        vals={"4h_all":_g(r,"4h","all","avg_R"),"2h_all":_g(r,"2h","all","avg_R"),
              "4h_ho":_g(r,"4h","holdout","avg_R"),"2h_ho":_g(r,"2h","holdout","avg_R")}
        for k2,v2 in vals.items():
            if v2 is not None: cols[k2].append(v2)
        if vals["4h_ho"] is not None and vals["2h_ho"] is not None:
            n_ho+=1; wins_ho+= 1 if vals["2h_ho"]>vals["4h_ho"] else 0
        lines.append(f"{sym}: {vals['4h_all']} | {vals['2h_all']} | {vals['4h_ho']} | {vals['2h_ho']}")
    def _avg(xs): return round(sum(xs)/len(xs),3) if xs else None
    lines.append("")
    lines.append(f"المتوسط: 4h كامل {_avg(cols['4h_all'])} · 2h كامل {_avg(cols['2h_all'])} · 4h 182ي {_avg(cols['4h_ho'])} · 2h 182ي {_avg(cols['2h_ho'])}")
    lines.append(f"2h يتفوق في آخر 182 يوم على {wins_ho} من {n_ho} عملة")
    try: await wait.edit_text("\n".join(lines)[:4000])
    except Exception as ex:
        log.warning("bt2hbatch report: %s",ex); await wait.edit_text("❌ تعذّر إرسال التقرير")

def _fetch_fear_greed():
    try:
        r=requests.get("https://api.alternative.me/fng/?limit=1",timeout=10)
        if r.status_code!=200: return None
        d=(r.json().get("data") or [{}])[0]
        return int(d.get("value")), str(d.get("value_classification",""))
    except Exception as ex:
        log.debug("fear&greed: %s",str(ex)[:120]); return None

@admin_only
async def cmd_mood(update,ctx):
    """/mood — READ-ONLY market context: Fear & Greed index + top movers across the merged futures universe.
    Context only; not a signal source (research shows these alone do not produce a reliable edge)."""
    wait=await update.message.reply_text("⏳ جاري جلب مؤشر الخوف والطمع وأعلى الحركات...")
    fg=await asyncio.to_thread(_fetch_fear_greed)
    rows=await asyncio.to_thread(all_futures_ticker_rows)
    lines=["🧭 سياق السوق (قراءة فقط، ليس إشارة)",""]
    if fg: lines.append(f"😨 الخوف والطمع: {fg[0]} ({fg[1]})")
    else: lines.append("😨 الخوف والطمع: تعذّر الجلب")
    ranked=[r for r in rows if float(r.get("volume") or 0)>=MIN_SIGNAL_VOL_USDT]
    ranked.sort(key=lambda r: float(r.get("change") or 0), reverse=True)
    if ranked:
        lines.append(""); lines.append("🚀 أعلى 5 رابحين (24س، حجم فوق الحد):")
        for r in ranked[:5]: lines.append(f"• {r['symbol']} {float(r['change']):+.1f}%")
        lines.append(""); lines.append("📉 أعلى 5 خاسرين (24س، حجم فوق الحد):")
        for r in ranked[-5:][::-1]: lines.append(f"• {r['symbol']} {float(r['change']):+.1f}%")
    else:
        lines.append(""); lines.append("لا توجد بيانات حركة حالياً.")
    lines.append(""); lines.append("⚠️ للمتابعة فقط. الأبحاث المنشورة لا تثبت ربح ثابت من هذه المؤشرات وحدها.")
    try: await wait.edit_text("\n".join(lines)[:4000])
    except Exception as ex:
        log.warning("mood report: %s",ex); await wait.edit_text("❌ تعذّر إرسال التقرير")

def _cap_replay(df4h, df1d, cost_pct, last_days=None):
    """RESEARCH ONLY — mechanical approximation of the CAP rules as published (not the original, which uses judgement):
    regime = daily EMA50 vs EMA200 (closed daily bars only); BOS = 4H close beyond the 20-bar swing;
    OTE = pullback into 61.8%-76.4% of the impulse within 15 bars; confirmation = next 4H close beyond the
    pullback bar's extreme (CHoCH proxy); stop below the OTE zone + 0.2 ATR; target 2R; max 30 bars; fees+slippage in R."""
    if df4h is None or df1d is None or len(df4h)<260 or len(df1d)<220: return None
    h4=df4h.copy().sort_values("t").reset_index(drop=True)
    d1=df1d.copy().sort_values("t").reset_index(drop=True)
    d1["ema50"]=d1["close"].astype(float).ewm(span=50,adjust=False).mean()
    d1["ema200"]=d1["close"].astype(float).ewm(span=200,adjust=False).mean()
    d1["tc"]=d1["t"].astype("int64")+TF_MS["1d"]          # a daily bar is usable only after it closes
    h4=pd.merge_asof(h4,d1[["tc","ema50","ema200"]],left_on="t",right_on="tc",direction="backward")
    c=h4["close"].astype(float); hi=h4["high"].astype(float); lo=h4["low"].astype(float); op=h4["open"].astype(float)
    tr=pd.concat([hi-lo,(hi-c.shift()).abs(),(lo-c.shift()).abs()],axis=1).max(axis=1)
    atr=tr.rolling(14).mean().values
    cl=c.values; H=hi.values; L=lo.values; O=op.values; T=h4["t"].astype("int64").values
    e50=h4["ema50"].values; e200=h4["ema200"].values
    cutoff=(int(T[-1])-int(last_days)*86_400_000) if last_days else None
    if cost_pct is None: cost_pct=2*(RESEARCH_FEE_PCT_PER_SIDE+RESEARCH_SLIP_PCT_PER_SIDE)
    trades=[]; n=len(h4); i=220
    while i<n-40:
        if np.isnan(e200[i]) or np.isnan(atr[i]) or atr[i]<=0: i+=1; continue
        side=0
        if e50[i]>e200[i] and cl[i]>H[i-20:i].max(): side=1
        elif e50[i]<e200[i] and cl[i]<L[i-20:i].min(): side=-1
        if side==0: i+=1; continue
        if side==1:
            imp_lo=L[i-20:i].min(); imp_hi=cl[i]; rng=imp_hi-imp_lo
            z_hi=imp_hi-0.618*rng; z_lo=imp_hi-0.764*rng
        else:
            imp_hi=H[i-20:i].max(); imp_lo=cl[i]; rng=imp_hi-imp_lo
            z_lo=imp_lo+0.618*rng; z_hi=imp_lo+0.764*rng
        if rng<=0: i+=1; continue
        entry_k=None; stop=None
        for j in range(i+1,min(i+16,n-2)):
            in_zone = (L[j]<=z_hi and H[j]>=z_lo)
            if not in_zone: continue
            k=j+1                                   # confirmation bar (CHoCH proxy)
            if side==1 and cl[k]>H[j]: entry_k=k+1; stop=(z_lo-0.2*atr[i]); break
            if side==-1 and cl[k]<L[j]: entry_k=k+1; stop=(z_hi+0.2*atr[i]); break
        if entry_k is None or entry_k>=n-1: i+=1; continue
        entry=O[entry_k]; risk=abs(entry-stop)
        if risk<=0 or entry<=0 or (side==1 and stop>=entry) or (side==-1 and stop<=entry): i+=1; continue
        tp=entry+2*risk if side==1 else entry-2*risk
        outcome=None; exit_i=min(entry_k+30,n-1)
        for m in range(entry_k,min(entry_k+30,n)):
            if side==1:
                if L[m]<=stop: outcome=-1.0; exit_i=m; break
                if H[m]>=tp: outcome=2.0; exit_i=m; break
            else:
                if H[m]>=stop: outcome=-1.0; exit_i=m; break
                if L[m]<=tp: outcome=2.0; exit_i=m; break
        if outcome is None: outcome=((cl[exit_i]-entry)*side)/risk
        cost_R=(cost_pct/100.0)*entry/risk
        trades.append((int(T[entry_k]),outcome-cost_R))
        i=exit_i+1
    def _stats(rows):
        if not rows: return {"trades":0}
        vals=[x for _,x in rows]; wins=sum(1 for x in vals if x>0)
        return {"trades":len(vals),"win_rate":round(100*wins/len(vals),1),
                "avg_R":round(sum(vals)/len(vals),2),"total_R":round(sum(vals),1)}
    out={"all":_stats(trades)}
    if cutoff is not None: out["holdout"]=_stats([x for x in trades if x[0]>=cutoff])
    return out

@admin_only
async def cmd_capbt(update,ctx):
    """/capbt SYMBOL [days] — RESEARCH: mechanical approximation of the published CAP rules, net of fees+slippage, 182-day holdout."""
    if not ctx.args:
        await update.message.reply_text("الاستعمال: /capbt BTC 730"); return
    sym=clean_symbol(ctx.args[0].upper())
    try: days=max(400,min(int(ctx.args[1]),1460)) if len(ctx.args)>1 else 730
    except ValueError: days=730
    wait=await update.message.reply_text(f"⏳ اختبار CAP (تطبيق آلي تقريبي) على {sym} · {days} يوم")
    def _run():
        b4=int(days*24*3600_000//TF_MS["4h"])+260
        b1=int(days)+260
        r4,_=v10_futures_history(sym,"4h",b4,minimum_override=260)
        r1,_=v10_futures_history(sym,"1d",b1,minimum_override=220)
        return _cap_replay(_rows_to_df(r4,"4h",b4),_rows_to_df(r1,"1d",b1),None,last_days=182)
    try:
        r=await asyncio.to_thread(_run)
        if not r: await wait.edit_text("❌ بيانات غير كافية"); return
        a=r["all"]; h=r.get("holdout",{})
        lines=[f"🔬 CAP (تطبيق آلي تقريبي، ليس البروتوكول الأصلي) · {sym} · {days} يوم",
               "بعد العمولة والانزلاق",""]
        lines.append(f"كامل: صفقات {a.get('trades',0)} · إصابة {a.get('win_rate','-')}% · متوسط {a.get('avg_R','-')}R · إجمالي {a.get('total_R','-')}R")
        lines.append(f"آخر 182 يوم: صفقات {h.get('trades',0)} · متوسط {h.get('avg_R','-')}R · إجمالي {h.get('total_R','-')}R")
        await wait.edit_text("\n".join(lines)[:4000])
    except Exception as ex:
        log.warning("capbt failed: %s",ex)
        await wait.edit_text(f"❌ تعذّر التشغيل: {str(ex)[:200]}")

async def cmd_diag(update,ctx):
    "/diag [N] — READ-ONLY: mirrors the live Futures scan and counts every publication/posting gate. Never publishes."
    try: n=min(max(int(ctx.args[0]) if ctx.args else 60,10),200)
    except (ValueError,TypeError): n=60
    wait=await update.message.reply_text(f"⏳ تشخيص مسار النشر الحقيقي بدون نشر · حتى {n} عملة...")
    try:
        syms,mover_change,mover_rows=await asyncio.to_thread(_autopost_scan_universe,n)
        results=await asyncio.to_thread(scan_sync,syms)
        active=active_signals()
        confirmed=sum(1 for r in results if r.get("opportunity"))
        forming=sum(1 for r in results if _sys_forming(r))
        grades={}; conds={}; warnings={}; blocks={}
        for r in results:
            g=r.get("grade","?"); grades[g]=grades.get(g,0)+1
            fs=r.get("factor_scores") or {}; c=int(fs.get("conds_met",0)); total=int(fs.get("conds_total",4) or 4)
            key=f"{c}/{total}"; conds[key]=conds.get(key,0)+1
            for w in (r.get("warnings") or []):
                k=str(w).split(":")[0][:75]; warnings[k]=warnings.get(k,0)+1
        # Match the exact candidate expression used by run_autopost.
        raw=[r for r in results if (r.get("opportunity") or (ALLOW_C_POSTS and _sys_forming(r))) and _grade_ok(r.get("grade","C"))]
        excluded=[r for r in raw if r.get("sym") in WEAK_COINS or r.get("sym") in EXCLUDE_TICKERS]
        eligible=[r for r in raw if r.get("sym") not in WEAK_COINS and r.get("sym") not in EXCLUDE_TICKERS]
        pub_ok=[]; post_ok=[]; route_ok=[]
        for r in eligible:
            why=_publish_block_reason(r)
            if why:
                blocks[why]=blocks.get(why,0)+1
                continue
            pub_ok.append(r)
            why=_post_block_reason(r,active)
            if why:
                blocks[why]=blocks.get(why,0)+1
                continue
            post_ok.append(r)
            tier=route_tier(r)
            if tier in ("free","both") and not CHANNEL_ID:
                blocks["قناة FREE غير مضبوطة (CHANNEL_ID فارغ)"]=blocks.get("قناة FREE غير مضبوطة (CHANNEL_ID فارغ)",0)+1
                continue
            if tier in ("vip","both") and not VIP_CHANNEL_ID and tier=="vip":
                blocks["قناة VIP غير مضبوطة (VIP_CHANNEL_ID فارغ)"]=blocks.get("قناة VIP غير مضبوطة (VIP_CHANNEL_ID فارغ)",0)+1
                continue
            if tier=="vip" and day_counter("vip")>=VIP_MAX_PER_DAY:
                blocks["بلغ الحد اليومي VIP"]=blocks.get("بلغ الحد اليومي VIP",0)+1; continue
            if tier=="free" and day_counter("free")>=FREE_MAX_PER_DAY:
                blocks["بلغ الحد اليومي FREE"]=blocks.get("بلغ الحد اليومي FREE",0)+1; continue
            route_ok.append(r)
        # API health: Binance may be geo-blocked; OKX/Futures fallbacks must still provide linear swaps.
        try:
            pr=await asyncio.to_thread(lambda: requests.get(f"{BINANCE_FAPI_BASE}/fapi/v1/ping",timeout=8))
            bin_code=str(pr.status_code)
        except Exception as ex: bin_code=type(ex).__name__
        try: okx_vol=await asyncio.to_thread(okx_swap_volumes)
        except Exception: okx_vol=None
        try: fallback_rows=sum(len(_linear_futures_ticker_rows(eid,opt)) for _lbl,eid,opt in _V10_FUTURE_EXCHANGES)
        except Exception: fallback_rows=0
        top_warn=sorted(warnings.items(),key=lambda kv:-kv[1])[:4]
        top_blocks=sorted(blocks.items(),key=lambda kv:-kv[1])[:7]
        side_counts={"LONG":sum(1 for r in results if int(r.get("side",0))==1),"SHORT":sum(1 for r in results if int(r.get("side",0))==-1)}
        lines=[
            f"🔬 تشخيص مسار النشر · {len(results)}/{len(syms)} عملة محللة (بدون نشر)",
            f"🌐 Binance FAPI: HTTP {bin_code} · OKX Futures volumes: {'✅' if okx_vol else '❌'} · عقود احتياطية المقروءة: {fallback_rows}",
            f"📏 حد الحجم الموحد: ${MIN_SIGNAL_VOL_USDT:,.0f} / 24h Futures · محركات الحركة: ±{DAILY_MIN_CHANGE:.0f}% مع حجم ≥ ${DAILY_MIN_VOLUME:,.0f}",
            f"🔥 عملات الحركة اليومية: {len(mover_rows)} · أولوية +10% للـLONG و-10% للـSHORT",
            f"🧭 اتجاهات التحليل: LONG {side_counts['LONG']} · SHORT {side_counts['SHORT']}",
            f"🎯 فرص مؤكدة: {confirmed} · قيد التكوّن: {forming} · درجة C مسموحة: {'نعم' if ALLOW_C_POSTS else 'لا'}",
            f"🧱 مرشحو منطق الإشارة: {len(raw)} · مستبعدون بقائمة الحظر: {len(excluded)}",
            f"💧 اجتازوا بوابة البيانات/الحجم/الدخول: {len(pub_ok)} من {len(eligible)}",
            f"📨 اجتازوا منع التكرار/الانتهاء/حد الصفقات: {len(post_ok)} من {len(pub_ok)}",
            f"📣 مؤهلون للنشر قبل سقف الدورة: {len(route_ok)} · قناة FREE {'مضبوطة' if CHANNEL_ID else 'غير مضبوطة'} · VIP {'مضبوطة' if VIP_CHANNEL_ID else 'غير مضبوطة'}",
            f"📦 الإشارات المفتوحة: {len(active)}/{MAX_OPEN} · حدود الدورة VIP {VIP_POSTS_PER_CYCLE}/FREE {FREE_POSTS_PER_CYCLE} · اليوم VIP {day_counter('vip')}/{VIP_MAX_PER_DAY} FREE {day_counter('free')}/{FREE_MAX_PER_DAY}",
            "",
            "توزيع الشروط: "+(" · ".join(f"{k}:{v}" for k,v in sorted(conds.items())) or "—"),
            "توزيع الدرجات: "+(" · ".join(f"{k}:{v}" for k,v in sorted(grades.items())) or "—"),
        ]
        if top_blocks:
            lines += ["", "🚫 أسباب المنع الفعلية:"]+[f"• {k} ({v})" for k,v in top_blocks]
        if top_warn:
            lines += ["", "⚠️ ملاحظات التحليل (ليست كلها بوابات نشر):"]+[f"• {k} ({v})" for k,v in top_warn]
        if route_ok:
            samples=[]
            for r in route_ok[:8]:
                ch=mover_change.get(str(r.get("sym","")).upper())
                samples.append(f"{r.get('sym')} {'LONG' if int(r.get('side',1))>0 else 'SHORT'} C{(' '+format(ch,'+.1f')+'%') if ch is not None else ''}")
            lines += ["", "✅ أمثلة جاهزة: "+" · ".join(samples)]
        await wait.edit_text("\n".join(lines)[:3900])
    except Exception as e:
        log.exception("diag"); await wait.edit_text(f"⚠️ {type(e).__name__}: {str(e)[:180]}")

async def cmd_forcepost(update,ctx):
    wait=await update.message.reply_text("⏳ جارٍ المسح والنشر...")
    try:
        res=await run_autopost(ctx.bot); stats=res or {}
        await wait.edit_text(f"✅ انتهى\n\nVIP: {stats.get('vip',0)} | FREE: {stats.get('free',0)}\nإجمالي: {stats.get('total',0)}")
    except Exception as e:
        log.exception("forcepost"); await wait.edit_text(f"⚠️ {str(e)[:200]}")

@admin_only
async def cmd_clearsignals(update,ctx):
    with store.lock:
        n=len(store.data["signals"]); store.data["signals"]=[]; store.save("signals")
    await update.message.reply_text(f"✅ تم حذف {n} صفقة")

@admin_only
async def cmd_smartcleanup(update,ctx):
    wait=await update.message.reply_text("🧹 جارٍ التنظيف...")
    n=await asyncio.to_thread(smart_cleanup_trades)
    await wait.edit_text(f"✅ تم إغلاق {n} صفقة")

@admin_only
async def cmd_debug(update,ctx):
    lines=["🔍 تشخيص","",f"💾 Storage: {store.remote_msg}",
        f"🔧 Maintenance: {'ON' if is_maintenance() else 'OFF'}",
        f"🌐 Multi-Exchange: {'ON' if is_multi_exchange() else 'OFF'}",
        f"📢 FREE: {'✅' if CHANNEL_ID else '❌'} | VIP: {'✅' if VIP_CHANNEL_ID else '❌'}",
        f"📊 MAX_OPEN: {MAX_OPEN} | نشطة: {len(active_signals())}",
        f"📝 posted: {len(store.data['posted'])}",
        f"📡 Binance Futures API: {BINANCE_FAPI_BASE}",
        f"🤖 محرك القرار: {RYMA_AI_PROVIDER} / {RYMA_AI_MODEL} | النموذج المحلي: {'جاهز' if os.path.isfile(RYMA_ML_MODEL_PATH) else 'بانتظار التدريب'}",
        f"💎 AI Golden scan: كل {CYCLE_GOLDEN//3600}س | Model: {RYMA_AI_MODEL}",
        f"🕯️ Patterns: MTF (1D+2H+1H) ✅",
        f"🎯 Points: {VIP_THRESHOLD}=VIP{VIP_REWARD_DAYS}d | +{POINTS_REFERRAL}/referral"]
    syms=await asyncio.to_thread(top_symbols,60); lines.append(f"🎯 top_symbols: {len(syms)}")
    if syms: lines.append(f"   {', '.join(syms[:10])}")
    g,l=await asyncio.to_thread(get_top_movers,True)
    lines.append(f"🟢 Gainers: {len(g)} | 🔴 Losers: {len(l)}")
    await update.message.reply_text("\n".join(lines)[:4000],link_preview_options=NO_PREVIEW)

def _runtime_health_report():
    lines=[f"🧪 Ryma Crypto Health Check",f"نسخة التشغيل: {BOT_VERSION}"]
    try:
        lines.append(f"CCXT: {getattr(ccxt,'__version__','unknown')}")
    except Exception as ex:
        lines.append(f"CCXT: ERROR {type(ex).__name__}: {ex}")
    try:
        df=get_candles("BTC","2h",480,ttl=0,min_bars=400)
        ed=add_indicators(df,100)
        ready=len(ed)>=100 and pd.notna(ed['atr'].iloc[-1])
        lines.append(f"شموع BTC 2H: {len(df)} | المصدر: {df.attrs.get('source','unknown')} | المؤشرات: {'OK' if ready else 'FAIL'}")
        if ready:
            last=ed.iloc[-1]
            lines.append(f"ATR: {float(last['atr']):.6g} | RSI: {float(last['rsi']):.1f}")
    except Exception as ex:
        lines.append(f"بيانات BTC: FAIL — {type(ex).__name__}: {str(ex)[:100]}")
    try:
        snap=derivatives_snapshot("BTC",ttl=60)
        ok=sum(1 for k in ("oi","funding","ls_ratio","liquidations","taker") if snap.get(k) is not None)
        lines.append(f"مصادر المشتقات: {ok}/5 متاحة")
        for k,v in snap.get("source_status",{}).items():
            if v!="ok": lines.append(f"  • {k}: {str(v)[:70]}")
    except Exception as ex:
        lines.append(f"المشتقات: FAIL — {type(ex).__name__}: {str(ex)[:100]}")
    lines.append(f"Decision Engine: {RYMA_AI_PROVIDER} | Local model: {'READY' if os.path.isfile(RYMA_ML_MODEL_PATH) else 'NOT TRAINED'}")
    lines.append(f"AI cache: {len(_ai_decision_cache)} | AI daily cap: {RYMA_AI_DAILY_CALL_CAP} | min interval: {RYMA_AI_MIN_INTERVAL}s")
    try:
        _u=_ai_usage_read(); lines.append(f"AI requests today (UTC): {_u.get('calls',0)}/{RYMA_AI_DAILY_CALL_CAP}")
    except Exception: pass
    lines.append(f"Cache: candles={len(_candle_cache)} | prices={len(_price_cache)} | derivatives={len(_derivatives_snapshot_cache)}")
    lines.append("ملاحظة: هذا فحص اتصال وصحة بيانات، وليس حكماً على ربحية الاستراتيجية.")
    return "\n".join(lines)

@vip_only
async def cmd_regime(update,ctx):
    wait=await update.message.reply_text("⏳ أفحص حالة السوق عبر BTC...")
    data=await asyncio.to_thread(market_regime_snapshot)
    lines=[f"🌐 نظام السوق: {data.get('regime','غير معروف')}",
           f"ميل الاتجاه: {data.get('bias',0):+d}"]
    lines += data.get("details",[])
    lines.append("⚠️ هذا سياق عام للسوق وليس إشارة دخول مستقلة.")
    await wait.edit_text("\n".join(lines)[:3900])

@vip_only
async def cmd_smartmoney(update,ctx):
    if not ctx.args:
        await update.message.reply_text("مثال: /smartmoney BTC")
        return
    sym=clean_symbol(ctx.args[0])
    wait=await update.message.reply_text(f"⏳ أفحص تدفقات {sym}...")
    data=await asyncio.to_thread(smart_money_snapshot,sym)
    lines=[f"🧭 رادار التدفقات: {sym}",f"النتيجة: {data['bias']} ({data['score']:+d})",
           f"المصادر المتاحة: {data['available']}/6"]
    lines += ["• "+x for x in data.get("notes",[])]
    lines += ["", "⚠️ "+data["warning"]]
    await wait.edit_text("\n".join(lines)[:3900])


@admin_only
async def cmd_health(update,ctx):
    wait=await update.message.reply_text("⏳ فحص صحة المحرك ومصادر البيانات...")
    try:
        report=await asyncio.to_thread(_runtime_health_report)
        await wait.edit_text(report[:3900],link_preview_options=NO_PREVIEW)
    except Exception as ex:
        await wait.edit_text(f"Health check failed: {type(ex).__name__}: {str(ex)[:200]}")

@admin_only
async def cmd_post(update,ctx):
    if not ctx.args: await update.message.reply_text("مثال: /post BTC"); return
    sym=clean_symbol(ctx.args[0])
    res=await asyncio.to_thread(get_analysis,sym,True)
    force=len(ctx.args)>1 and ctx.args[1].lower()=="force"
    if res.get("wait") or (not res.get("opportunity") and not force):
        await update.message.reply_text(f"⛔ {sym}: ليست فرصة مؤكدة (رادار فقط) — لا تُنشر. للنشر القسري: /post {sym} force"); return
    tier,sent,ok,_res=await dispatch_signal(ctx.bot,res,admin_copy=False)
    if not ok:
        await update.message.reply_text(f"⛔ لم تُنشر {sym}: {', '.join(sent) if sent else 'العملة محجوبة بسبب إشارة سابقة أو محاولة نشر أخرى'}")
        return
    await update.message.reply_text(f"✅ نُشرت {sym} ضمن {tier.upper()}: {', '.join(sent)}")


def _parse_bt_span(value=None,default_years=2.0):
    """'2y' / '1.5y' / '365d' / '24m' / plain number (years). Result in years, 0.1..4."""
    if not value: return default_years
    s=str(value).strip().lower()
    try:
        if s.endswith("d"): y=float(s[:-1])/365.0
        elif s.endswith("m"): y=float(s[:-1])/12.0
        elif s.endswith("y"): y=float(s[:-1])
        else: y=float(s)
    except ValueError: return default_years
    return min(max(y,0.1),4.0)

_BT_BUSY=[False]

async def _run_bt(update,ctx,syms,label,years):
    """SYS backtest runner (long + short systems exactly as the live code runs them)."""
    syms=[x for x in (syms or []) if x]
    if not syms:
        await update.message.reply_text("❌ لا توجد عملات للاختبار"); return
    if _BT_BUSY[0]:
        await update.message.reply_text("⏳ يوجد اختبار آخر قيد التشغيل؛ انتظر حتى ينتهي."); return
    _BT_BUSY[0]=True
    try:
        label=f"{label} · {years:g}y"
        wait=await update.message.reply_text(
            f"⏳ Backtest SYS على {len(syms)} عملة · {years:g} سنة\n"+("نظام الاتجاه اليومي T_trend1d (A/B/C) — نفس الكود الحي."+(" قد يستغرق عدة دقائق." if len(syms)>50 else "") if sys_params().get("mode")=="trend" else "نظام LONG ونظام SHORT على 2H — نفس الكود الحي."))
        per,a,b,errors=await asyncio.to_thread(backtest_many,syms,years,(1 if len(syms)<=20 else 3))
        text,_=bt_report(per,a,b,label,errors)
        await wait.edit_text(text[:4000],link_preview_options=NO_PREVIEW)
        rows=[dict(x) for tr in (per or {}).values() for x in (tr or []) if isinstance(x,dict)]
        if rows:
            buf=io.BytesIO(pd.DataFrame(rows).to_csv(index=False).encode("utf-8-sig"))
            safe_label=re.sub(r"[^A-Za-z0-9_-]+","_",str(label)).strip("_") or "ALL"
            buf.name=f"Ryma_SYS_{safe_label}_trades.csv"
            try:
                await ctx.bot.send_document(update.effective_chat.id,document=buf,filename=buf.name,
                    caption=f"سجل صفقات Backtest SYS {BOT_VERSION} · {len(rows)} صفقة · للتحليل فقط",
                    protect_content=False,read_timeout=120,write_timeout=120,connect_timeout=30)
            except Exception as ex:
                log.warning("bt csv export failed: %s",ex)
                await update.message.reply_text("⚠️ تعذّر إرسال ملف CSV (التقرير أعلاه سليم).")
    finally:
        _BT_BUSY[0]=False

@admin_only
async def cmd_bt(update,ctx):
    """/bt [SYMBOL|ALL|TOPn] [2y|1y|365d] — backtest of the NEW systems (ALL = your 17 research coins; TOP200 / TOP500 = the top-n liquid coins; default 2 years)."""
    arg=ctx.args[0].upper() if ctx.args else "ALL"
    years=_parse_bt_span(ctx.args[1] if len(ctx.args)>1 else None,2.0)
    if arg in ("ALL",""): syms,label=list(COINS),"ALL"
    elif arg=="TOP" or (arg.startswith("TOP") and (arg[3:]=="" or arg[3:].isdigit())):
        k=int(arg[3:]) if arg[3:].isdigit() else 50; k=max(5,min(k,500))     # /bt TOP200 , /bt TOP500 ...
        syms,label=await asyncio.to_thread(trend_universe,k),f"TOP{k}"
    else: syms,label=[clean_symbol(arg)],clean_symbol(arg)
    await _run_bt(update,ctx,syms,label,years)

@admin_only
async def cmd_btdiag(update,ctx):
    """Quick diagnostic of the new systems on the 3 most liquid coins."""
    years=_parse_bt_span(ctx.args[0] if ctx.args else None,2.0)
    syms=await asyncio.to_thread(top_symbols,3)
    await _run_bt(update,ctx,syms,"TOP3",years)

@admin_only
async def cmd_bt50(update,ctx):
    years=_parse_bt_span(ctx.args[0] if ctx.args else None,2.0)
    syms=await asyncio.to_thread(top_symbols,50)
    await _run_bt(update,ctx,syms if isinstance(syms,(list,tuple)) else [],"TOP50",years)

def sys_variants_report(data,years):
    """Compare scalp variants (stop / target scale / time cap) and the researched swing plan on the SAME signals.
    Ranked by TRAIN only; TEST (last third of each symbol's history) is for verification. Nothing here is auto-applied."""
    grid=[dict(mode="swing",cap_h=48)]+[dict(mode="scalp",stop_k=sk,tp_k=tk,cap_h=ch)
          for sk in (1.0,1.5,2.0) for tk in (0.6,1.0,1.5) for ch in (4,8)]
    rows=[]
    for g in grid:
        prm=_sys_clean({**sys_params(),**g}); allt=[]; a=b=None
        for sym,(raw4,raw1) in data.items():
            trs,s,e=sys_replay(sym,raw4,prm,d1=raw1); allt+=trs
            if s: a=s if a is None else min(a,s); b=e if b is None else max(b,e)
        if not allt: continue
        tr,te=split_trades_by_symbol(allt,a,b,2.0/3.0); pf=sys_portfolio(te) if te else None
        rows.append((g,metrics(tr),metrics(te),pf,metrics(allt)))
    L=[f"🔬 مقارنة الخطط · {len(data)} عملة · {years:g} سنة · {BOT_VERSION}",
       "نفس إشارات النظامين؛ المتغير فقط الوقف/الأهداف/المدة. الترتيب حسب TRAIN ثم نعرض TEST للتحقق.",
       f"⚠️ {len(grid)} تركيبة = احتمال رابح بالصدفة؛ لا تعتمد إلا ما كان موجباً في TEST ثم أعده على فترة/عملات أخرى.",""]
    base=[r for r in rows if r[0]["mode"]=="swing"]
    sc=sorted([r for r in rows if r[0]["mode"]=="scalp"],key=lambda r:r[1]["avg"],reverse=True)
    def line(r):
        g,mt,me,pf,ma=r
        name="swing 4H (الأبحاث)" if g["mode"]=="swing" else f"scalp stop={g['stop_k']:g} tp×{g['tp_k']:g} cap={g['cap_h']}h"
        return (f"{name}\n   TRAIN n={mt['n']} avg {mt['avg']:+}R PF {mt['pf']} | TEST n={me['n']} WR {me['wr']}% avg {me['avg']:+}R PF {me['pf']} TP1 {me['tp1']}%"
                +(f"\n   محفظة TEST: {pf['ret_pct']:+}% DD {pf['max_dd_pct']}%" if pf else ""))
    for r in base: L.append(line(r))
    L.append("")
    for r in sc[:6]: L.append(line(r)+("  ✅" if r[2]["avg"]>0 and r[2]["pf"]>=1.1 and r[1]["avg"]>0 else "  ❌"))
    ok=[r for r in sc[:6] if r[2]["avg"]>0 and r[2]["pf"]>=1.1 and r[1]["avg"]>0]
    L.append("")
    if ok:
        g=ok[0][0]; L.append(f"المقترح (أعلى TRAIN وموجب في TEST):\n/v10set mode=scalp stop_k={g['stop_k']:g} tp_k={g['tp_k']:g} cap_h={g['cap_h']}")
    else: L.append("🔴 لا توجد خطة سكالب موجبة وصامدة في TEST على هذه البيانات: لا تعتمد أهداف قصيرة بالاعتماد على الأمل. جرّب فترة/عملات أخرى أو أبقِ swing.")
    return "\n".join(L)

@admin_only
async def cmd_btopt(update,ctx):
    """/btopt [TOP12|ALL|BTC,ETH,...] [years] — compare holding caps and leverage on the SAME fixed rules."""
    arg=(ctx.args[0].upper() if ctx.args else "TOP12")
    years=_parse_bt_span(ctx.args[1] if len(ctx.args)>1 else None,2.0)
    if arg=="ALL": syms=list(COINS)[:20]
    elif arg.startswith("TOP"):
        try: n=min(max(int(arg[3:] or 12),3),20)
        except ValueError: n=12
        syms=list(await asyncio.to_thread(top_symbols,n))
    else: syms=[clean_symbol(x) for x in arg.replace(" ","").split(",") if x][:20]
    if _BT_BUSY[0]:
        await update.message.reply_text("⏳ يوجد اختبار آخر قيد التشغيل؛ انتظر."); return
    _BT_BUSY[0]=True
    wait=await update.message.reply_text(f"⏳ مقارنة المتغيرات على {len(syms)} عملة · {years:g} سنة …")
    try:
        def work():
            data={}; errors={}
            for sym in syms:
                try: data[sym]=_sys_frames(sym,years,need_1h=True)[0::2]
                except Exception as ex: errors[sym]=str(ex)[:100]
            return (sys_variants_report(data,years) if data else "⚠️ لم يُحمَّل أي بيان: "+"; ".join(f"{k}: {v}" for k,v in list(errors.items())[:3]))
        await wait.edit_text((await asyncio.to_thread(work))[:4000],link_preview_options=NO_PREVIEW)
    except Exception as ex:
        log.exception("btopt")
        try: await wait.edit_text(f"⚠️ {type(ex).__name__}: {str(ex)[:150]}")
        except Exception: pass
    finally: _BT_BUSY[0]=False

@admin_only
async def cmd_v10show(update,ctx):
    p=sys_params()
    await update.message.reply_text(
        "⚙️ إعدادات الأنظمة (حي + باك تست):\n"
        f"• LONG  {SYS_CFG[1]['name']}: وقف {SYS_CFG[1]['stop']:g}×ATR | وقف متحرك {SYS_CFG[1]['trail']:g}×ATR | ATR-rank ≥ {SYS_CFG[1]['vol']:.2f} | {'مفعّل' if p['long'] else 'متوقف'}\n"
        f"• SHORT {SYS_CFG[-1]['name']}: وقف {SYS_CFG[-1]['stop']:g}×ATR | وقف متحرك {SYS_CFG[-1]['trail']:g}×ATR | ATR-rank ≥ {SYS_CFG[-1]['vol']:.2f} | {'مفعّل' if p['short'] else 'متوقف'}\n"
        f"• long_engine={p['long_engine']} | short_engine={p['short_engine']} | حد المدة الأقصى الصارم {HARD_MAX_HOLD_HOURS}h | mode=trend {'مسموح' if ALLOW_TREND_MODE else 'معطّل (ALLOW_TREND_MODE=0)'}\n"
        f"• mode={p['mode']} | stop_k={p['stop_k']:g}×ATR(1H) | tp_k={p['tp_k']:g} (الأهداف = tp_k×0.6/1.0/1.5/2.0×ATR 1H) — يخصّ mode=scalp\n"
        f"• lev={p['lev']} (السقف {SYS_LEV_MAX}x، وتُخفَّض تلقائياً إن كان الوقف واسعاً) | الهامش {SYS_MARGIN_PCT*100:g}% لكل صفقة\n"
        f"• cap_h={p['cap_h']} ({'بلا حد' if p['cap_h']==0 else 'ساعات'})\n"
        "تغيير: /v10set mode=scalp stop_k=1.2 tp_k=1.0 cap_h=4 lev=10 long=1 short=1\nإرجاع الافتراضي: /v10set reset")

@admin_only
async def cmd_v10set(update,ctx):
    if not ctx.args:
        await update.message.reply_text("مثال: /v10set mode=scalp stop_k=1.2 tp_k=1.0 cap_h=4 lev=10\nأو: /v10set reset"); return
    try:
        if ctx.args[0].lower()=="reset": new=dict(SYS_DEFAULTS)
        else:
            upd={}
            for a in ctx.args:
                k,_,v=a.partition("=")
                if k not in SYS_DEFAULTS or not v: raise ValueError(f"معامل غير معروف أو بلا قيمة: {a}")
                upd[k]=(v.lower() in ("1","true","yes","on")) if k in ("long","short") else v
            new=_sys_clean({**sys_params(),**upd})
    except (ValueError,TypeError) as ex:
        await update.message.reply_text(f"❌ {ex}"); return
    with store.lock:
        store.data.setdefault("settings",{})["sys_params"]=new; store.save("settings")
    _analysis_cache.clear()
    await update.message.reply_text(f"✅ حُفظت وتعمل فوراً في الإشارات الحية و/bt.\nmode={new['mode']} | stop_k={new['stop_k']:g} | tp_k={new['tp_k']:g} | cap_h={new['cap_h']} | lev={new['lev']} | long={new['long']} | short={new['short']}\nlong_engine={new['long_engine']} | short_engine={new['short_engine']} | regime={new['regime']} | حد أقصى {HARD_MAX_HOLD_HOURS}h")

@admin_only
async def cmd_btx(update,ctx):
    """/btx [long|short|all] [TOP12|ALL|BTC,ETH] [years] — backtest one SYS system on its own."""
    arg=(ctx.args[0].lower() if ctx.args else "all")
    if arg not in ("long","short","all"):
        await update.message.reply_text("الاستعمال: /btx long|short|all [TOP12|ALL|BTC,ETH] [years]"); return
    sel=(ctx.args[1].upper() if len(ctx.args)>1 else "TOP12")
    years=_parse_bt_span(ctx.args[2] if len(ctx.args)>2 else None,2.0)
    if sel=="ALL": syms=list(COINS)[:30]
    elif sel.startswith("TOP"):
        try: n=min(max(int(sel[3:] or 12),3),30)
        except ValueError: n=12
        syms=list(await asyncio.to_thread(top_symbols,n))
    else: syms=[clean_symbol(x) for x in sel.replace(" ","").split(",") if x][:30]
    prm=_sys_clean({**sys_params(),"long":arg in ("long","all"),"short":arg in ("short","all")})
    if _BT_BUSY[0]:
        await update.message.reply_text("⏳ يوجد اختبار آخر قيد التشغيل؛ انتظر."); return
    _BT_BUSY[0]=True
    wait=await update.message.reply_text(f"⏳ SYS {arg.upper()} · {len(syms)} عملة · {years:g} سنة")
    try:
        per,a,b,errors=await asyncio.to_thread(backtest_many,syms,years,1,prm)
        text,_=bt_report(per,a,b,f"{arg.upper()} {sel}·{years:g}y",errors,prm)
        await wait.edit_text(text[:4000],link_preview_options=NO_PREVIEW)
    except Exception as ex:
        log.exception("btx")
        try: await wait.edit_text(f"⚠️ {type(ex).__name__}: {str(ex)[:150]}")
        except Exception: pass
    finally: _BT_BUSY[0]=False


def perf_stats(h):
    R=np.array([float(x.get("R") or 0) for x in h],float)
    if len(R)==0: return None
    g,l=R[R>0].sum(),-R[R<=0].sum(); eq=np.r_[0.0,np.cumsum(R)]
    return dict(n=len(R),wr=round(100*float((R>0).mean()),1),pf=(round(float(g/l),2) if l>0 else 999.0),avg=round(float(R.mean()),3),
                total=round(float(R.sum()),1),dd=round(float((np.maximum.accumulate(eq)-eq).max()),1))

def build_perf_report(days=30):
    """LIVE ledger (what the bot really published and tracked, after fees/slippage/funding). The honest answer to 'is it working?'."""
    since=(time.time()-days*DAY)*1000
    with store.lock: h=[x for x in store.data.get("history",[]) if (x.get("closed") or 0)>=since and not x.get("shadow") and x.get("setup")!="RADAR"]
    if not h: return f"📒 لا صفقات مغلقة خلال {days} يوماً."
    m=perf_stats(h); L=[f"📒 السجل الحي — آخر {days} يوماً (بعد الرسوم والانزلاق والتمويل)",
        f"صفقات {m['n']} · WR {m['wr']}% · PF {m['pf']} · متوسط {m['avg']:+g}R · مجموع {m['total']:+g}R · DD {m['dd']}R"]
    if m["n"]<30: L.append(f"⚠️ العينة {m['n']} صفقة فقط (<30): لا تُبنى عليها قرارات.")
    def grp(title,key,fmt_=str):
        d={}
        for x in h: d.setdefault(fmt_(key(x)),[]).append(x)
        L.append(f"\n{title}")
        for k,v in sorted(d.items(),key=lambda kv:-len(kv[1])):
            q=perf_stats(v); L.append(f"• {k}: {q['n']} · WR {q['wr']}% · PF {q['pf']} · {q['avg']:+g}R · Σ{q['total']:+g}R")
    grp("حسب الاتجاه",lambda x:"LONG" if x.get("side")==1 else "SHORT")
    grp("حسب المحرك",lambda x:x.get("system") or x.get("setup") or "؟")
    grp("حسب الدرجة",lambda x:x.get("grade","؟"))
    grp("حسب القناة",lambda x:x.get("tier","؟"))
    grp("حسب سبب الخروج",lambda x:x.get("result","؟"))
    n=len(h); tp=[sum(1 for t in (x.get("tps_list") or []) if t.get("hit")) for x in h]
    L.append("\nوصول الأهداف: "+" · ".join(f"TP{k}≥ {100*sum(1 for v in tp if v>=k)/n:.0f}%" for k in (1,2,3,4)))
    hrs=[(x.get("bars") or 0)*4 for x in h]; L.append(f"متوسط مدة الصفقة {np.mean(hrs):.0f}h · أطول {max(hrs)}h")
    nf=[x for x in h if x.get("R_nofund") is not None]
    if nf: L.append(f"تكلفة التمويل المقدّرة: −{sum(x['R_nofund']-x['R'] for x in nf):.1f}R (مشمولة في الأرقام أعلاه)")
    L.append("قارنها بنتائج /btcmp: فرق كبير بين الحي والباكتست = مشكلة في التنفيذ أو الانزلاق، وليس في الإشارة.")
    return "\n".join(L)

@admin_only
async def cmd_perf(update,ctx):
    """/perf [days] — live results ledger by side / engine / grade / channel / exit reason."""
    try: days=min(max(int(ctx.args[0]),1),365) if ctx.args else 30
    except (ValueError,IndexError): days=30
    await update.message.reply_text(build_perf_report(days)[:4000])


# ======================= RC8: engine comparison (/btcmp) — same live code, same costs, OOS + regimes =======================
CMP_MIN_TEST_TRADES=30
def _sharpe_trades(R,hours_per_year=8760.0,avg_hours=48.0):
    R=np.asarray(R,dtype=float)
    if len(R)<5 or R.std()==0: return 0.0
    return float(R.mean()/R.std()*np.sqrt(max(1.0,hours_per_year/max(avg_hours,1.0))))

def _btc_regime_map():
    """4H BTC bull/bear label as-of each closed bar (close > EMA200 = bull). Used only to LABEL trades after the fact."""
    raw,_src,_=_sys_frames("BTC",3.0,need_1h=False)
    c=raw["close"].astype(float); e=c.ewm(span=200,adjust=False).mean()
    return {int(t):bool(x) for t,x in zip(raw["t"].to_numpy("int64"),(c>e).to_numpy())}

def cmp_stats(trs,regime=None):
    """Full metric row for one candidate (net of fees+slippage+estimated funding, i.e. trade['R'])."""
    if not trs: return dict(n=0)
    srt=sorted(trs,key=lambda z:z["t"]); R=np.array([x["R"] for x in srt],float); m=metrics(srt)
    tr,te=split_trades_by_symbol(srt); mt,me=metrics(tr),metrics(te)
    yrs={}
    for x in srt:
        y=dt.datetime.fromtimestamp(x["t"]/1000,dt.timezone.utc).year; yrs.setdefault(y,[]).append(x["R"])
    out=dict(n=m["n"],wr=m["wr"],pf=m["pf"],total=m["total"],avg=m["avg"],dd=m["dd"],
             sharpe=round(_sharpe_trades(R,avg_hours=float(np.mean([x["hours"] for x in srt]))),2),
             hours=round(float(np.mean([x["hours"] for x in srt])),1),maxh=round(max(x["hours"] for x in srt),1),
             longs=sum(1 for x in srt if x["side"]==1),shorts=sum(1 for x in srt if x["side"]==-1),
             fees=round(float(sum(x["cost"] for x in srt)),1),fund=round(float(sum(x["R_nofund"]-x["R"] for x in srt)),1),
             train=mt,test=me,years={y:(len(v),round(float(sum(v)),1)) for y,v in sorted(yrs.items())})
    if regime:
        for lab,flag in (("bull",True),("bear",False)):
            sub=[x["R"] for x in srt if regime.get(int(x["signal_t"])-TF_MS[SYS_TF],None) is flag]
            out["reg_"+lab]=(len(sub),round(float(np.mean(sub)),3) if sub else 0.0)
    return out

def cmp_candidate_ok(row,base):
    """A challenger replaces the stable engine ONLY with a clear out-of-sample advantage; otherwise the stable one stays."""
    te=row.get("test") or {}; bt=(base or {}).get("test") or {}
    if te.get("n",0)<CMP_MIN_TEST_TRADES: return False,"عينة TEST صغيرة"
    if te.get("avg",0)<=0 or te.get("pf",0)<1.1: return False,"لا ربح بعد التكاليف في TEST"
    if (row.get("train") or {}).get("pf",0)<=1.0: return False,"TRAIN لا يدعم TEST"
    if base and bt.get("n",0)>=CMP_MIN_TEST_TRADES and not (te["avg"]>bt.get("avg",0)*1.15 and te["pf"]>bt.get("pf",0)): return False,"لا تفوق واضح على المحرك الحالي"
    return True,"تفوق خارج العينة"

def bt_compare(symbols,years=2.0,modes=("dyn",)):
    """Replay every LONG engine alone, every SHORT engine alone, and the dual combination of the defaults, on identical data."""
    frames={}; errors={}
    for sym in symbols:
        try: frames[sym]=_sys_frames(sym,years,need_1h=False)
        except Exception as ex: errors[sym]=f"{type(ex).__name__}: {str(ex)[:80]}"
    try: regime=_btc_regime_map()
    except Exception: regime=None
    base=dict(sys_params()); res={}
    cands=[]
    for mode in modes:
        for le in LONG_ENGINES: cands.append((f"LONG {le} [{mode}]",dict(mode=mode,long=True,short=False,long_engine=le)))
        for se in SHORT_ENGINES: cands.append((f"SHORT {se} [{mode}]",dict(mode=mode,long=False,short=True,short_engine=se)))
        cands.append((f"DUAL {base['long_engine']}+{base['short_engine']} [{mode}]",dict(mode=mode,long=True,short=True,long_engine=base["long_engine"],short_engine=base["short_engine"],regime="off")))
        cands.append((f"DUAL+REGIME(btc200) {base['long_engine']}+{base['short_engine']} [{mode}]",dict(mode=mode,long=True,short=True,long_engine=base["long_engine"],short_engine=base["short_engine"],regime="btc200")))
    for label,ov in cands:
        prm=_sys_clean({**base,**ov}); allt=[]
        for sym,(raw,source,_r1) in frames.items():
            try:
                trs,_a,_b=sys_replay(sym,raw,prm)
                for t_ in trs: t_["data_source"]=source
                allt+=trs
            except Exception as ex: errors[f"{sym}/{label}"]=f"{type(ex).__name__}: {str(ex)[:80]}"
        res[label]=cmp_stats(allt,regime)
    return res,errors,len(frames)

def bt_compare_text(res,errors,nsym,years):
    out=[f"📊 مقارنة المحركات — {nsym} عملة · {years:g} سنة · 2H · رسوم+انزلاق+تمويل مقدّر · حد {HARD_MAX_HOLD_HOURS}h",
         "الأرقام من الكود الحي نفسه (sys_flags/sys_levels/trade_step) — لا أرقام قديمة.",""]
    base_l=next((r for k,r in res.items() if k.startswith("LONG "+sys_params()["long_engine"])),None)
    base_s=next((r for k,r in res.items() if k.startswith("SHORT "+sys_params()["short_engine"])),None)
    for label,r in res.items():
        if not r.get("n"): out.append(f"• {label}: لا صفقات"); continue
        te,tr=r["test"],r["train"]
        base=base_l if label.startswith("LONG") else base_s if label.startswith("SHORT") else None
        flag=""
        if base is not None and r is not base:
            ok,why=cmp_candidate_ok(r,base); flag=f"\n   الحكم مقابل الحالي: {'✅' if ok else '⛔'} {why}"
        yrs=" ".join(f"{y}:{n}/{t:+g}R" for y,(n,t) in r["years"].items())
        reg=(f" | صاعد {r['reg_bull'][0]}ص/{r['reg_bull'][1]:+g}R · هابط {r['reg_bear'][0]}ص/{r['reg_bear'][1]:+g}R" if "reg_bull" in r else "")
        out.append(f"• {label}\n   صفقات {r['n']} (L{r['longs']}/S{r['shorts']}) · WR {r['wr']}% · PF {r['pf']} · متوسط {r['avg']:+g}R · مجموع {r['total']:+g}R · DD {r['dd']}R · Sharpe {r['sharpe']}\n"
                   f"   مدة متوسطة {r['hours']}h (أقصى {r['maxh']}h) · رسوم/انزلاق {r['fees']}R · تمويل {r['fund']}R\n"
                   f"   TRAIN {tr['n']}ص PF {tr['pf']} | TEST {te['n']}ص PF {te['pf']} متوسط {te['avg']:+g}R{reg}\n   سنوي: {yrs}{flag}")
    out.append("\nالقاعدة: لا يُستبدل المحرك المستقر إلا بتفوق خارج العينة (TEST ≥30 صفقة، PF ≥1.1، تفوق ≥15% في المتوسط). غير ذلك يبقى الحالي.")
    out.append("غير مختبر: تمويل تاريخي فعلي (التقدير ثابت)، تعارض الاتجاهين بين عملات مختلفة، الانزلاق في الأخبار.")
    if errors: out.append("⚠️ أخطاء: "+"; ".join(f"{k}: {v}" for k,v in list(errors.items())[:5]))
    return "\n".join(out)

@admin_only
async def cmd_btcmp(update,ctx):
    """/btcmp [TOP12|BTC,ETH] [years] [modes: dyn|dyn,swing] — compare every LONG/SHORT engine on identical real data (OOS + regimes)."""
    sel=(ctx.args[0].upper() if ctx.args else "TOP12")
    years=_parse_bt_span(ctx.args[1] if len(ctx.args)>1 else None,2.0)
    modes=tuple(m for m in (ctx.args[2].lower().split(",") if len(ctx.args)>2 else ["dyn"]) if m in ("dyn","swing","scalp"))or("dyn",)
    if sel.startswith("TOP"):
        try: n=min(max(int(sel[3:] or 12),3),30)
        except ValueError: n=12
        syms=list(await asyncio.to_thread(top_symbols,n))
    else: syms=[clean_symbol(x) for x in sel.replace(" ","").split(",") if x][:30]
    if _BT_BUSY[0]:
        await update.message.reply_text("⏳ يوجد اختبار آخر قيد التشغيل؛ انتظر."); return
    _BT_BUSY[0]=True
    wait=await update.message.reply_text(f"⏳ مقارنة المحركات · {len(syms)} عملة · {years:g} سنة (قد تستغرق دقائق)")
    try:
        res,errors,nsym=await asyncio.to_thread(bt_compare,syms,years,modes)
        text=bt_compare_text(res,errors,nsym,years)
        await wait.edit_text(text[:4000],link_preview_options=NO_PREVIEW)
        for i in range(4000,len(text),3900): await update.message.reply_text(text[i:i+3900],link_preview_options=NO_PREVIEW)
    except Exception as ex:
        log.exception("btcmp")
        try: await wait.edit_text(f"⚠️ {type(ex).__name__}: {str(ex)[:150]}")
        except Exception: pass
    finally: _BT_BUSY[0]=False


# ======================= تصدير بيانات البحث (/exportdata) =======================
# يقرأ بيانات عامة من Binance فقط (لا توكن ولا مفاتيح) ويرسل ملفات ZIP للأدمن.
EXP_PACE=0.35               # ثوانٍ بين الطلبات: نحمي حد الطلبات المشترك مع باقي البوت
EXP_4H_BARS=11000           # ~5 سنوات
EXP_1D_BARS=1900
EXP_1H_BARS=13000           # ~1.5 سنة
EXP_15M_BARS=17520          # ~6 أشهر فعلية لفريم الدخول
EXP_FUND_YEARS=5.0
EXP_ZIP_MAX=44*1024*1024    # حد تيليغرام للملف 50MB
_EXP_BUSY=[False]

def _exp_get(url,params,tries=5):
    """طلب مع إعادة محاولة. يرجع None إذا الرمز غير موجود/فشل. 418 = حظر IP فنوقف."""
    for k in range(tries):
        try:
            r=requests.get(url,params=params,timeout=15)
            if r.status_code==200: return r.json()
            if r.status_code==418: raise RuntimeError("418: Binance حظر الـIP مؤقتاً، أعد المحاولة بعد دقائق")
            if r.status_code==400: return None
            if r.status_code==429: time.sleep(min(int(r.headers.get("Retry-After","5") or 5),60)); continue
            time.sleep(1+k)
        except RuntimeError: raise
        except Exception: time.sleep(1+k)
    return None

_EXP_BINANCE_DOWN=[False]

def _exp_klines(sym,interval,bars,tf_ms):
    """يرجع (rows, complete). rows: قوائم كلاينز Binance الخام، بدون الشمعة غير المغلقة."""
    out,end,complete=[],None,True
    if _EXP_BINANCE_DOWN[0]: return [],False        # Binance unreachable from this server: go straight to the fallback venues
    while len(out)<bars:
        p={"symbol":f"{sym}USDT","interval":interval,"limit":1000}
        if end: p["endTime"]=end
        data=_exp_get(f"{BINANCE_FAPI_BASE}/fapi/v1/klines",p); time.sleep(EXP_PACE)
        if data is None:
            complete=False
            if not out: _EXP_BINANCE_DOWN[0]=True        # first request failed -> remember, do not waste minutes per symbol
            break                                         # فشل الطلب: بيانات ناقصة
        if not isinstance(data,list) or not data: break # [] = بداية التاريخ
        out=data+out; end=int(data[0][0])-1
        if len(data)<1000: break
    now=int(time.time()*1000)
    by_t={int(k[0]):k for k in out}
    rows=[by_t[t] for t in sorted(by_t) if t+tf_ms<=now]
    return rows[-bars:],complete

def _exp_funding(sym,years):
    cur=int((time.time()-years*365*86400)*1000); out=[]
    while True:
        data=_exp_get(f"{BINANCE_FAPI_BASE}/fapi/v1/fundingRate",{"symbol":f"{sym}USDT","startTime":cur,"limit":1000})
        time.sleep(EXP_PACE)
        if not isinstance(data,list) or not data: break
        out+=data; last=int(data[-1]["fundingTime"])
        if len(data)<1000 or last<cur: break
        cur=last+1
    return out

def exp_collect(syms,tmp,lite,progress=None):
    import csv
    _EXP_BINANCE_DOWN[0]=False
    meta=dict(version=BOT_VERSION,created_utc=dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
              lite=bool(lite),symbols={},failed=[])
    sets=[("4h","4h",14_400_000,EXP_4H_BARS if not lite else 6900),("1d","1d",86_400_000,EXP_1D_BARS)]
    if not lite:
        sets.extend([("1h","1h",3_600_000,EXP_1H_BARS),("15m","15m",900_000,EXP_15M_BARS)])
    for d_ in ("4h","1d","1h","15m","funding"): os.makedirs(os.path.join(tmp,d_),exist_ok=True)
    for i,sy in enumerate(syms,1):
        if progress and (i==1 or i%3==0): progress(i,len(syms),sy)
        info={}
        try:
            for name,interval,tfms,bars in sets:
                rows,ok=_exp_klines(sy,interval,bars,tfms)
                src="binance_usdm"
                if len(rows)<50:     # Binance blocked/empty from this server -> same futures fallback the backtest uses (OKX/Bybit/...)
                    try:
                        fb,src=v10_futures_history(sy,interval,bars,minimum_override=50)
                        now_ms=int(time.time()*1000)
                        rows=[[int(r[0]),r[1],r[2],r[3],r[4],r[5],"","","","",""] for r in sorted(fb,key=lambda z:z[0]) if int(r[0])+tfms<=now_ms][-bars:]
                        ok=True
                    except Exception as ex_fb:
                        raise ValueError(f"{name}: بيانات قليلة (Binance + بدائل: {str(ex_fb)[:60]})")
                if len(rows)<50: raise ValueError(f"{name}: بيانات قليلة")
                with open(os.path.join(tmp,name,f"{sy}.csv"),"w",newline="") as f:
                    w=csv.writer(f); w.writerow(["t","open","high","low","close","volume","quote_volume","trades","taker_buy_base","taker_buy_quote"])
                    for k in rows: w.writerow([k[0],k[1],k[2],k[3],k[4],k[5],k[7],k[8],k[9],k[10]])
                info[name]=dict(bars=len(rows),first=int(rows[0][0]),last=int(rows[-1][0]),complete=bool(ok),source=src)
            fr=_exp_funding(sy,EXP_FUND_YEARS)
            with open(os.path.join(tmp,"funding",f"{sy}.csv"),"w",newline="") as f:
                w=csv.writer(f); w.writerow(["fundingTime","fundingRate","markPrice"])
                for r in fr: w.writerow([r.get("fundingTime"),r.get("fundingRate"),r.get("markPrice","")])
            info["funding"]=dict(rows=len(fr))
            meta["symbols"][sy]=info
        except RuntimeError: raise
        except Exception as e:
            meta["failed"].append(dict(symbol=sy,error=str(e)[:120]))
    return meta

EXP_README="""Ryma research data (public Binance USDT-M futures data only)
- t / fundingTime: milliseconds since epoch, UTC. Candle t = OPEN time.
- Only CLOSED candles are included (the forming candle is dropped).
- klines columns: t,open,high,low,close,volume,quote_volume,trades,taker_buy_base,taker_buy_quote (last 4 are empty when the data came from a fallback venue; meta.json says which source per symbol)
- funding columns: fundingTime,fundingRate,markPrice (every 8h)
- 15m history is about six months; 1h about 1.5 years; 4h/daily/funding about five years.
- Symbols = top by current 24h volume (survivorship bias: coins that died are missing; new coins have short history).
- meta.json lists bars per symbol, and `complete=false` if a download was cut short.
"""

def exp_zip(tmp,meta):
    import zipfile
    meta_path=os.path.join(tmp,"meta.json")
    with open(meta_path,"w",encoding="utf-8") as f: json.dump(meta,f,ensure_ascii=False,indent=1)
    readme=os.path.join(tmp,"README.txt")
    with open(readme,"w",encoding="utf-8") as f: f.write(EXP_README)
    groups=[("ryma_4h",["4h"]),("ryma_1d_funding",["1d","funding"]),("ryma_1h",["1h"]),("ryma_15m",["15m"])]
    outs=[]
    for base,dirs in groups:
        files=[]
        for d_ in dirs:
            p=os.path.join(tmp,d_)
            if os.path.isdir(p): files+=[(os.path.join(p,x),f"{d_}/{x}") for x in sorted(os.listdir(p))]
        if not files: continue
        parts=[]
        def open_part(n):
            path=os.path.join(tmp,f"{base}_p{n}.zip")
            z=zipfile.ZipFile(path,"w",zipfile.ZIP_DEFLATED,compresslevel=6)
            z.write(meta_path,"meta.json"); z.write(readme,"README.txt"); parts.append(path); return z,path
        n=1; zf,path=open_part(n)
        for full,arc in files:
            zf.fp.flush()
            if os.path.getsize(path)>=EXP_ZIP_MAX:      # الجزء امتلأ: نبدأ جزءاً جديداً قبل الملف التالي
                zf.close(); n+=1; zf,path=open_part(n)
            zf.write(full,arc)
        zf.close()
        if len(parts)==1:
            final=os.path.join(tmp,f"{base}.zip"); os.replace(parts[0],final); outs.append(final)
        else: outs+=parts
    return outs

async def _safe_edit(msg,text):
    try: await msg.edit_text(text)
    except Exception as _ex: log.debug('ignored: %s',_ex)

@admin_only
async def cmd_exportdata(update,ctx):
    """/exportdata [lite] — يصدّر بيانات 50 عملة (4س/يومي/ساعة/تمويل) كملفات ZIP لغرض البحث."""
    if _EXP_BUSY[0]:
        await update.message.reply_text("⏳ تصدير آخر قيد التشغيل"); return
    import shutil, tempfile
    lite=any(a.lower()=="lite" for a in ctx.args)
    _EXP_BUSY[0]=True; tmp=None
    try:
        msg=await update.message.reply_text(
            "⏳ بدأ التصدير (%s). يأخذ حوالي %s، ويرسل الملفات في الآخر. لا تعيد الأمر."%(
                BOT_VERSION,"4–6 دقائق" if lite else "15–25 دقيقة"))
        syms=await asyncio.to_thread(top_symbols,50)
        syms=["BTC"]+[x for x in syms if x!="BTC"]; syms=syms[:50]
        tmp=tempfile.mkdtemp(prefix="ryma_exp_")
        loop=asyncio.get_running_loop()
        def progress(i,n,sy): asyncio.run_coroutine_threadsafe(_safe_edit(msg,f"⏳ {i}/{n} · {sy}"),loop)
        meta=await asyncio.to_thread(exp_collect,syms,tmp,lite,progress)
        if not meta["symbols"]:
            await msg.edit_text("❌ ما اتجمعت بيانات. الأخطاء: "+"; ".join(f"{x['symbol']}:{x['error']}" for x in meta["failed"][:5])); return
        files=await asyncio.to_thread(exp_zip,tmp,meta)
        await msg.edit_text(f"✅ تم الجمع: {len(meta['symbols'])} عملة، فشل {len(meta['failed'])}. جارٍ إرسال {len(files)} ملف...")
        for path in files:
            mb=os.path.getsize(path)/1048576
            with open(path,"rb") as fh:
                await ctx.bot.send_document(update.effective_chat.id,document=fh,filename=os.path.basename(path),
                    caption=f"{os.path.basename(path)} · {mb:.1f}MB · {BOT_VERSION}",protect_content=False,
                    read_timeout=600,write_timeout=600,connect_timeout=60)
        if meta["failed"]:
            await update.message.reply_text("⚠️ فشل: "+", ".join(f"{x['symbol']}" for x in meta["failed"])[:3500])
    finally:
        _EXP_BUSY[0]=False
        if tmp: shutil.rmtree(tmp,ignore_errors=True)


@admin_only
async def cmd_scan(update,ctx):
    wait=await update.message.reply_text("⏳ فحص...")
    syms=await asyncio.to_thread(top_symbols,60,True)
    res=await asyncio.to_thread(scan_sync,syms[:30])
    res=[r for r in res if r["rank"]>=0]; res.sort(key=lambda r:-r["rank"])
    if not res: await wait.edit_text("لا شيء"); return
    lines=["🎯 أفضل الإعدادات:",""]
    for r in res[:10]:
        s="🟢" if r["side"]==1 else "🔴"; dec="🟢 شراء" if r["side"]==1 else "🔴 بيع"
        pats=r.get("patterns",[]); pat_txt=""
        if pats:
            p=pats[0]; tf_lbl=f"[{p.get('tf','').upper()}]" if p.get('tf') else ""
            pat_txt=f" 🕯️{p['name']}{tf_lbl}"
        lines+=[f"{r['grade']} | #{r['sym']} {s}{pat_txt}",f"   🎯 القرار المتوقع: {dec}"]
    await wait.edit_text("\n".join(lines),link_preview_options=NO_PREVIEW)

@admin_only
async def cmd_short(update,ctx):
    wait=await update.message.reply_text("⏳...")
    res=await asyncio.to_thread(scan_sync,COINS)
    res=[r for r in res if r["side"]==-1 and r["rank"]>=0]
    if not res: await wait.edit_text("لا شورت"); return
    lines=["🔻 فرص شورت:"]+[f"{r['grade']} | #{r['sym']} | 🎯 بيع" for r in res[:15]]
    await wait.edit_text("\n".join(lines),link_preview_options=NO_PREVIEW)

@admin_only
async def cmd_delist(update,ctx):
    wait=await update.message.reply_text("⏳...")
    try:
        r=await asyncio.to_thread(requests.get,"https://www.binance.com/bapi/composite/v1/public/cms/article/list/query",
                       params=dict(type=1,catalogId=161,pageNo=1,pageSize=20),timeout=10)
        arts=r.json()["data"]["catalogs"][0]["articles"]
        skip={"BINANCE","WILL","DELIST","ON","AND","THE","FOR","USD","USDT","FROM","SPOT","TRADING",
            "PAIRS","PAIR","TOKEN","TOKENS","ANNOUNCEMENT","API","BNB","LISTING","MARGIN","FUTURES",
            "MONITORING","DELISTING"}
        now_ms=int(time.time()*1000); rows=[]
        for a in arts[:40]:
            title=a.get("title",""); release_ts=a.get("releaseDate",0)
            if release_ts and release_ts>now_ms:
                dt_str=dt.datetime.utcfromtimestamp(release_ts/1000).strftime("%Y-%m-%d")
                for w in re.findall(r'\b[A-Z0-9]{2,10}\b',title):
                    if w in skip or w.isdigit() or len(w)<2: continue
                    rows.append((w,dt_str))
        if not rows: await wait.edit_text("✅ لا توجد"); return
        seen=set(); lines=["⚠️ للحذف قريباً:",""]
        for c,d in rows:
            if c in seen: continue
            seen.add(c); lines.append(f"🔻 {c} — 📅 {d}")
        await wait.edit_text("\n".join(lines[:40]),link_preview_options=NO_PREVIEW)
    except Exception as e: await wait.edit_text(f"⚠️ {str(e)[:150]}")

@admin_only
async def cmd_price(update,ctx):
    if not ctx.args: await update.message.reply_text("مثال: /price BTC"); return
    sym=clean_symbol(ctx.args[0]); prices=await asyncio.to_thread(all_prices,sym)
    if not prices: await update.message.reply_text("لا بيانات"); return
    lo,hi=min(prices.values()),max(prices.values())
    lines=[f"💲 {sym}/USDT"]+[f"• {n}: {fmt(p)}" for n,p in sorted(prices.items(),key=lambda z:z[1])]
    lines.append(f"\n📊 الفرق: {100*(hi/lo-1):.2f}%")
    await update.message.reply_text("\n".join(lines),link_preview_options=NO_PREVIEW)


@admin_only
async def cmd_why(update,ctx):
    if not ctx.args: await update.message.reply_text("مثال: /why BTC"); return
    sym=clean_symbol(ctx.args[0])
    try:
        res=await asyncio.to_thread(get_analysis,sym,True); f=res.get("factor_scores") or {}; lv=res["lv"]
        side="شراء 🟢" if res["side"]==1 else "بيع 🔴"
        status="✅ فرصة مؤكدة" if res.get("opportunity") else "👀 رادار فقط (ليست فرصة)"
        lines=[f"🔎 {sym} · {res.get('setup')} · {res.get('source')}",
               f"الحالة: {status} | الاتجاه: {side} | درجة {res['grade']} | نقاط {res['score']}/10",
               *[f"{'✅' if v else '❌'} {n}" for n,v in ((res.get('sys_conds') or {}).get(res['side']) or [])],
               f"• ATR-rank {f.get('atr_rank')} | RVOL 2H {f.get('rvol_4h')}",
               f"• دخول {fmt(lv['entry'])} | وقف {fmt(lv['sl'])} ({lv['stop_pct']}%) | وقف متحرك {lv['trail_atr']:g}×ATR | رافعة {lv['lev']}x | خسارة رأس المال عند الوقف ≈ {lv['cap_risk_pct']}%"]
        for w in res.get("warnings",[])[:4]: lines.append(f"⚠️ {w}")
        pats=res.get("patterns",[])
        if pats: lines.append(f"🕯️ النماذج: {', '.join(p['name'] + '[' + p.get('tf','').upper() + ']' for p in pats[:3])}")
        await update.message.reply_text("\n".join(lines)[:4000])
    except Exception as e: await update.message.reply_text(f"⚠️ {str(e)[:150]}")

@admin_only
async def cmd_users(update,ctx):
    with store.lock: users=list(store.data["users"].values())
    users.sort(key=lambda u:-u.get("last_seen",0))
    lines=[f"👥 ({len(users)})",""]
    for u in users[:30]:
        n=(u.get("name") or "").strip(); un=(u.get("username") or "").strip()
        label=f"{n} (@{un})" if n and un else (n or (f"@{un}" if un else f"ID:{u['id']}"))
        st,_=user_status(int(u["id"]),u)
        icon={"admin":"👑","vip":"💎","trial":"🆓","warning":"⚠️","blocked":"⛔","grace":"🎁"}.get(st,"•")
        lines+=[f"{icon} {label}",f"    📊 {u.get('requests',0)} | نقاط: {u.get('points',0)} | آخر: {time_ago(u.get('last_seen'))}"]
    await update.message.reply_text("\n".join(lines)[:4000],link_preview_options=NO_PREVIEW)

@admin_only
async def cmd_testchannels(update,ctx):
    out=[]
    for name,chat in (("FREE",CHANNEL_ID),("VIP",VIP_CHANNEL_ID)):
        if not chat: out.append(f"❌ {name}"); continue
        try:
            await ctx.bot.send_message(chat,f"✅ اختبار - {BRAND}"); out.append(f"✅ {name}")
        except Exception as e: out.append(f"❌ {name}: {str(e)[:80]}")
    await update.message.reply_text("\n".join(out))

@admin_only
async def cmd_stats(update,ctx):
    since=(time.time()-7*DAY)*1000
    with store.lock: h=[x for x in store.data["history"] if (x.get("closed") or 0)>=since and not x.get("shadow") and x.get("setup")!="RADAR"]
    if not h: await update.message.reply_text("لا صفقات"); return
    R=np.array([x["R"] for x in h]); g,l=R[R>0].sum(),-R[R<=0].sum()
    pf=round(float(g/l),2) if l>0 else 999
    await update.message.reply_text(f"📈 آخر 7 أيام\n\nصفقات: {len(R)} | WR: {100*(R>0).mean():.1f}%\nPF: {pf} | {R.sum():+.1f}R")

@admin_only
async def cmd_history(update,ctx):
    with store.lock: h=[x for x in store.data["history"] if not x.get("shadow") and x.get("setup")!="RADAR"][-15:][::-1]
    if not h: await update.message.reply_text("لا يوجد"); return
    await update.message.reply_text("🗂 آخر 15:\n"+"\n".join(
        f"{'✅' if x['R']>0 else '❌'} #{x['coin']} {x['R']:+.2f}R | {x['result']}" for x in h))

@admin_only
async def cmd_dashboard(update,ctx):
    act=active_signals()
    with store.lock:
        nu=len(store.data["users"]); nv=sum(1 for k in store.data["vip"] if is_vip(int(k)))
    maint="🔧 صيانة" if is_maintenance() else "✅ يعمل"
    msg=(f"🎛 لوحة التحكم — {maint}\n\n👥 {nu} | 💎 VIP: {nv}\n"
         f"📊 نشطة: {len(act)}/{MAX_OPEN}\n💾 {store.remote_msg}\n"
         f"📡 Binance Futures: ✅\n"
         f"📢 FREE {'✅' if CHANNEL_ID else '—'} | VIP {'✅' if VIP_CHANNEL_ID else '—'}\n\n"
         f"🎯 نقاط: {VIP_THRESHOLD}=VIP{VIP_REWARD_DAYS}d | +{POINTS_REFERRAL}/إحالة\n"
         f"🕯️ النماذج: MTF ✅")
    await update.message.reply_text(msg)

@admin_only
async def cmd_addvip(update,ctx):
    try: uid,days=int(ctx.args[0]),int(ctx.args[1])
    except Exception: await update.message.reply_text("/addvip ID DAYS"); return
    exp=add_vip(uid,days); e=dt.datetime.utcfromtimestamp(exp).strftime("%Y-%m-%d")
    await update.message.reply_text(f"✅ VIP {uid} حتى {e}")

@admin_only
async def cmd_removevip(update,ctx):
    try: uid=int(ctx.args[0])
    except Exception: await update.message.reply_text("/removevip ID"); return
    await update.message.reply_text("✅" if remove_vip(uid) else "ليس VIP")

@admin_only
async def cmd_viplist(update,ctx):
    with store.lock: rows=sorted(store.data["vip"].items(),key=lambda kv:kv[1].get("expires",0))
    lines=[f"👑 VIP ({len(rows)})"]
    for uid,v in rows[:40]:
        left=(int(v.get("expires",0))-now_s())//DAY
        lines.append(f"{uid} - {'متبقي '+str(left)+' يوم' if left>=0 else 'منتهي'}")
    await update.message.reply_text("\n".join(lines))

class _FakeUpdate:
    def __init__(self,msg,user):
        self.message=msg; self.effective_user=user; self.callback_query=None


@vip_only
async def cmd_radar(update, ctx):
    """Radar view: confirmed SYS opportunities + setups still forming (3/4 conditions)."""
    wait = await update.message.reply_text("⚡ <b>الرادار</b>\n⏳ مسح السوق...", parse_mode=ParseMode.HTML)
    try:
        syms = await asyncio.to_thread(top_symbols, 80)
        hits = await asyncio.to_thread(radar_scan, syms)
        opps = [h for h in hits if h.get("opportunity") and _grade_ok(h.get("grade", "C"))]
        forming = [h for h in hits if _sys_forming(h)]
        if not opps and not forming:
            await wait.edit_text("⚡ لا توجد فرص مؤكدة ولا إعدادات قيد التكوّن حالياً."); return
        lines = [f"⚡ <b>الرادار</b> · {len(opps)} فرصة مؤكدة · {len(forming)} قيد التكوّن", "━━━━━━━━━━━━━━━━", ""]
        for h in opps[:10]:
            side_e = "🟢 LONG" if h["side"] == 1 else "🔴 SHORT"
            cl = coin_link(h["sym"], "binance_fut"); lv = h["lv"]
            lines.append(f"✅ {side_e} <a href='{cl}'>#{h['sym']}</a> · {fmt(h['price'])} · درجة {h['grade']}")
            lines.append(f"   ➡️ {fmt(lv['entry'])} | 🛑 {fmt(lv['sl'])} | 🔁 trail {lv['trail_atr']:g}×ATR | {lv['lev']}x")
            lines.append(f"   حجم 2H ×{h['vol_ratio']} | تحرك {h['move']:+.1f}% | 24س {h['ch24']:+.1f}%")
            lines.append("")
            key = f"{h['sym']}:{h['bar_t']}"
            if key not in _radar_seen:
                _radar_seen[key] = time.time()
                if not any(p.get("coin") == h["sym"] for p in active_signals(include_shadow=True) if _is_shadow(p)):
                    try: await asyncio.to_thread(track_signal, h, True)
                    except Exception: pass
        if forming:
            lines.append("👀 <b>قيد التكوّن (شرط ناقص في نظام 2H):</b>")
            for h in forming[:8]:
                lines.append(f"   {'🟢' if h['side'] == 1 else '🔴'} #{h['sym']} · نقاط {h['score']}/10 · ناقص: {', '.join(_sys_missing(h)) or '—'}")
            lines.append("")
        lines += [RISK_WARNING_AR, f"👤 {BRAND}"]
        await wait.edit_text("\n".join(lines)[:4000], parse_mode=ParseMode.HTML, link_preview_options=NO_PREVIEW)
    except Exception as e:
        log.exception("cmd_radar")
        try: await wait.edit_text(f"⚠️ {str(e)[:150]}")
        except Exception: pass

ADMIN_CMD_MAP={
    "/forcepost":cmd_forcepost,"/clearsignals":cmd_clearsignals,
    "/smartcleanup":cmd_smartcleanup,"/debug":cmd_debug,"/daily":cmd_daily,
    "/cross":cmd_cross,"/predict":cmd_predict,"/whales":cmd_whales,
    "/explosions":cmd_explosions,"/pump":cmd_pump,"/bottom":cmd_bottoms,
    "/shortsradar":cmd_shorts_radar,"/alpha":cmd_alpha,"/scan":cmd_scan,
    "/short":cmd_short,"/bt":cmd_bt,"/btv10":cmd_bt,"/btx":cmd_btx,"/btcmp":cmd_btcmp,"/perf":cmd_perf,"/btopt":cmd_btopt,"/v10set":cmd_v10set,"/v10show":cmd_v10show,"/bt50":cmd_bt50,"/users":cmd_users,
    "/viplist":cmd_viplist,"/stats":cmd_stats,"/history":cmd_history,
    "/dashboard":cmd_dashboard,"/testchannels":cmd_testchannels,"/delist":cmd_delist,
    "/golden":cmd_golden,"/share":cmd_share,
    "/alpha_v2":cmd_alpha_radar_v2,"/patterns":cmd_patterns,"/neon":cmd_neon,
    "/radar":cmd_radar,"/spot":cmd_spot,"/plan":cmd_plan,"/active":cmd_active}

ADMIN_ARGS_HINTS={
    "liquidity":"أرسل: /liquidity BTC","futures":"أرسل: /futures BTC",
    "price":"أرسل: /price BTC","why":"أرسل: /why BTC","post":"أرسل: /post BTC (أو /post BTC force)",
    "addvip":"أرسل: /addvip ID DAYS","removevip":"أرسل: /removevip ID",
    "share":"أرسل: /share BTC","patterns":"أرسل: /patterns BTC (أو /patterns بدون رمز للفحص التلقائي)",
    "addpoints":"أرسل: /addpoints ID 5 ترويج"}

async def cb_handler(update,ctx):
    q=update.callback_query
    try: await q.answer()
    except Exception as _ex: log.debug('ignored: %s', _ex)
    if q.data == "hype_radar":
        if q.from_user.id != ADMIN_ID:
            await q.message.reply_text("⛔ للأدمن فقط"); return
        wait = await q.message.reply_text("🔥 رادار الضجة... يجلب الترندات")
        try:
            results = await asyncio.to_thread(hype_radar, 10)
            if not results:
                await wait.edit_text("🔥 لا توجد ترندات حالياً"); return
            txt = build_hype_radar_text(results)
            txt += "\n\n" + RISK_WARNING_AR
            await wait.edit_text(txt[:4000], parse_mode=ParseMode.HTML, link_preview_options=NO_PREVIEW)
        except Exception as e:
            await wait.edit_text(f"⚠️ {str(e)[:150]}")
        return
    if q.data.startswith("neon:"):
        if q.from_user.id != ADMIN_ID: return
        sym = q.data.split(":")[1]
        wait = await q.message.reply_text(f"💳 جارٍ توليد بطاقة النيون لـ {sym}...")
        try:
            res = await asyncio.to_thread(get_analysis, sym, True)
            if res.get("wait"):
                await wait.edit_text("⏳ لا توجد صفقة مؤهلة (انتظار)."); return
            card = await asyncio.to_thread(render_trade_card, res, "admin")
            await q.message.reply_photo(photo=card)
            await wait.delete()
        except Exception as e:
            await wait.edit_text(f"⚠️ {str(e)[:150]}")
        return
    if q.data == "neon_card_manual":
        if q.from_user.id != ADMIN_ID: return
        await q.message.reply_text("💳 <b>بطاقة النيون</b>\n\nأرسل: <code>/neon BTC</code>", parse_mode=ParseMode.HTML)
        return
    if q.data == "patterns_chart_manual":
        if q.from_user.id != ADMIN_ID: return
        await q.message.reply_text("🖼️ <b>شارت النماذج</b>\n\nأرسل: <code>/patterns BTC</code>", parse_mode=ParseMode.HTML)
        return
    if q.data=="toggle_maintenance":
        if q.from_user.id!=ADMIN_ID:
            await q.message.reply_text("⛔ للأدمن فقط"); return
        new_state=set_maintenance(not is_maintenance())
        msg="🔧 <b>وضع الصيانة مفعّل</b>" if new_state else "✅ <b>وضع الصيانة معطّل</b>"
        await q.message.reply_text(msg,parse_mode=ParseMode.HTML); return
    if q.data=="toggle_multi_exchange":
        if q.from_user.id!=ADMIN_ID:
            await q.message.reply_text("⛔ للأدمن فقط"); return
        new_state=set_multi_exchange(not is_multi_exchange())
        if new_state: msg=("🌐 <b>تعدد المنصات: مفعّل</b>\n\n✅ سيبحث البوت في جميع المنصات\n✅ سيظهر اسم المنصة المصدر في كل توصية.")
        else: msg=("🛑 <b>تعدد المنصات: معطّل</b>\n\n✅ سيعتمد البوت على Binance فقط.")
        await q.message.reply_text(msg,parse_mode=ParseMode.HTML)
        try: await q.message.edit_reply_markup(reply_markup=keyboard_admin_menu())
        except Exception as _ex: log.debug('ignored: %s', _ex)
        return
    if q.data=="admin_menu":
        if q.from_user.id!=ADMIN_ID: return
        try: await q.message.reply_text(build_admin_menu_text(),reply_markup=keyboard_admin_menu(),parse_mode=ParseMode.HTML)
        except Exception as _ex: log.debug('ignored: %s', _ex)
        return
    if q.data=="my_portfolio":
        await cmd_portfolio(_FakeUpdate(q.message,q.from_user),ctx); return
    if q.data=="my_points":
        rec=store.data["users"].get(str(q.from_user.id),{}); pts=rec.get("points",0)
        bot_username=ctx.application.bot_data.get("username","")
        ref_link=f"https://t.me/{bot_username}?start=ref_{q.from_user.id}" if bot_username else "—"
        await q.message.reply_text(
            f"🎯 <b>نقاطك:</b> {pts}/{VIP_THRESHOLD}\n\n{points_visual(pts)}\n\n"
            f"📢 <b>نشر رابط القناة أو البوت = {POINTS_PROMO} نقاط</b>\n"
            f"👥 <b>دعوة مشترك جديد = {POINTS_REFERRAL} نقطة</b>\n\n"
            f"🔗 <b>رابط البوت (إحالتك):</b>\n<code>{ref_link}</code>\n\n"
            f"📢 <b>قناة التوصيات:</b>\n<code>{CHANNEL_LINK}</code>",
            parse_mode=ParseMode.HTML,link_preview_options=NO_PREVIEW)
        return
    if q.data=="my_ref":
        bot_username=ctx.application.bot_data.get("username","")
        if not bot_username:
            await q.message.reply_text("⚠️ جرب بعد دقيقة"); return
        ref_link=f"https://t.me/{bot_username}?start=ref_{q.from_user.id}"
        rec=store.data["users"].get(str(q.from_user.id),{}); pts=rec.get("points",0)
        await q.message.reply_text(
            f"🔗 <b>رابط الإحالة:</b>\n\n<code>{ref_link}</code>\n\n"
            f"💰 كل مشترك جديد = <b>{POINTS_REFERRAL} نقطة</b>\n\n"
            f"🎯 نقاطك: <b>{pts}/{VIP_THRESHOLD}</b>\n{points_visual(pts)}",
            parse_mode=ParseMode.HTML,link_preview_options=NO_PREVIEW)
        return
    if q.data=="close_menu":
        try: await q.message.delete()
        except Exception as _ex: log.debug('ignored: %s', _ex)
        return
    if q.data.startswith("calc_risk:"):
        sym=q.data.split(":")[1]; ctx.user_data['awaiting_risk']=sym
        await q.message.reply_text(
            f"🧮 <b>حاسبة إدارة المخاطر ({sym})</b>\n\nأرسل رأس مالك ونسبة المخاطرة (مفصولة بمسافة).\n"
            f"مثال: <code>1000 2</code>",parse_mode=ParseMode.HTML); return
    if q.data.startswith("add_port:"):
        sym=q.data.split(":")[1]; ctx.user_data['awaiting_port']=sym
        await q.message.reply_text(
            f"📊 <b>إضافة {sym} للمحفظة</b>\n\nكم المبلغ الذي استثمرته بالدولار؟ (مثال: <code>100</code>)",
            parse_mode=ParseMode.HTML); return
    if q.data.startswith("news:"):
        sym=q.data.split(":")[1]
        news=await asyncio.to_thread(get_crypto_news,sym)
        await q.message.reply_text(f"📰 <b>آخر أخبار {sym}:</b>\n\n{news}",parse_mode=ParseMode.HTML); return
    if q.data.startswith("share:"):
        sym=q.data.split(":")[1]
        try:
            res=await asyncio.to_thread(get_analysis,sym,True)
            if res.get("wait"):
                await q.message.reply_text("⏳ لا توجد صفقة مؤهلة حالياً."); return
            await q.message.reply_text("👇 اختر المنصة لنسخ المنشور:",reply_markup=keyboard_share_post(res))
        except Exception: pass
        return
    if q.data.startswith("pat:"):
        if q.from_user.id!=ADMIN_ID: return
        try:
            sym=q.data.split(":")[1]; res=await asyncio.to_thread(get_analysis,sym,True); pats=res.get("patterns",[])
            if not pats:
                await q.message.reply_text(f"🕯️ #{sym} — لا نماذج مؤكدة."); return
            lines=[f"🕯️ <b>نماذج #{sym} (MTF)</b>",""]
            for p in pats:
                emoji="🟢" if p["bias"]=="bullish" else ("🔴" if p["bias"]=="bearish" else "⚪")
                tf_lbl=f" [{p.get('tf','').upper()}]" if p.get('tf') else ""
                lines.append(f"{emoji} {p['name']}{tf_lbl} — {p['bias']}")
                if p.get("neckline"): lines.append(f"   📏 Neckline: {fmt(p['neckline'])}")
            await q.message.reply_text("\n".join(lines),parse_mode=ParseMode.HTML,link_preview_options=NO_PREVIEW)
        except Exception as _ex: log.debug('ignored: %s', _ex)
        return
    if q.data.startswith("refs:"):
        try:
            msg=("🌐 <b>منصات التداول المعتمدة</b>\n\n💡 <b>لماذا التسجيل عبر البوت؟</b>\n"
                "✅ رسوم تداول أقل\n✅ دعم فني من فريقنا\n✅ دعم استمرارية القناة المجانية\n\n👇 اختر منصتك للتسجيل:")
            await q.message.reply_text(msg,reply_markup=keyboard_refs("binance_fut"),parse_mode=ParseMode.HTML,link_preview_options=NO_PREVIEW)
        except Exception as _ex: log.debug('ignored: %s', _ex)
        return
    if q.data.startswith("adm_args:"):
        if q.from_user.id!=ADMIN_ID: return
        key=q.data.split(":",1)[1]
        await q.message.reply_text(f"✏️ {ADMIN_ARGS_HINTS.get(key,'الأمر مع الوسيط')}"); return
    if q.data.startswith("adm:"):
        if q.from_user.id!=ADMIN_ID: return
        cmd_name=q.data.split(":",1)[1]; fn=ADMIN_CMD_MAP.get(cmd_name)
        if not fn:
            await q.message.reply_text("⚠️ غير معروف"); return
        fake=_FakeUpdate(q.message,q.from_user)
        try: await fn(fake,ctx)
        except Exception as e:
            try: await q.message.reply_text(f"⚠️ {str(e)[:150]}")
            except Exception as _ex: log.debug('ignored: %s', _ex)
        return
    if q.data in ("vip","vip_page"):
        kb=InlineKeyboardMarkup([
            [_btn("💎 الانضمام لقناة VIP ✨",url=VIP_INVITE_LINK)],
            [_btn("🆓 قناة التوصيات المجانية",url=CHANNEL_LINK)],
            [_btn("🎁 تجربة يوم",callback_data="vip_trial")]])
        try: await q.message.reply_text(build_vip_page(),reply_markup=kb)
        except Exception as _ex: log.debug('ignored: %s', _ex)
        return
    if q.data=="vip_trial":
        u=q.from_user; uid=str(u.id)
        with store.lock:
            u_rec=store.data["users"].get(uid,{})
            if u_rec.get("trial_used"):
                await q.message.reply_text("⛔ استخدمت التجربة",
                    reply_markup=InlineKeyboardMarkup([[_btn("💎 اشترك",url=VIP_INVITE_LINK)]])); return
            u_rec["trial_used"]=True; store.data["users"][uid]=u_rec; store.save("users")
        add_vip(u.id,1)
        await q.message.reply_text("🎉 تجربة VIP 24 ساعة!",
            reply_markup=InlineKeyboardMarkup([[_btn("📋 البدء",callback_data="vip_menu")]])); return
    if q.data in ("vip_menu","vip_features"):
        u=q.from_user; rec=store.data["users"].get(str(u.id),{}); st,_=user_status(u.id,rec)
        if st not in ("admin","vip","trial","warning"):
            try: await ctx.bot.send_message(u.id,build_vip_page(),reply_markup=InlineKeyboardMarkup([[_btn("💎 الانضمام إلى VIP",url=VIP_INVITE_LINK)]]))
            except Exception: await q.answer("افتح البوت واضغط Start أولاً",show_alert=True)
            return
        try: await ctx.bot.send_message(u.id,build_vip_menu_text(),reply_markup=keyboard_vip_menu())
        except Exception: await q.answer("افتح البوت واضغط Start أولاً",show_alert=True)
        return
    if q.data=="free_vip_info":
        u=q.from_user
        try:
            await ctx.bot.send_message(u.id,build_vip_page(),reply_markup=InlineKeyboardMarkup([[_btn("💎 الانضمام إلى VIP",url=VIP_INVITE_LINK)],[_btn("📞 تواصل معنا",url=CONTACT_URL)]]))
        except Exception: await q.answer("افتح البوت واضغط Start أولاً",show_alert=True)
        return
    if q.data.startswith("vip_cmd_args:"):
        key=q.data.split(":",1)[1]
        u=q.from_user; rec=store.data["users"].get(str(u.id),{}); st,_=user_status(u.id,rec)
        if st not in ("admin","vip","trial","warning"):
            await q.message.reply_text("🔒 VIP فقط"); return
        hints={"liquidity":"💧 /liquidity BTC","futures":"📊 /futures BTC"}
        await q.message.reply_text(f"✏️ {hints.get(key,'الأمر مع الرمز')}"); return
    if q.data.startswith("vip_cmd:"):
        cmd=q.data.split(":",1)[1]
        u=q.from_user; rec=store.data["users"].get(str(u.id),{}); st,_=user_status(u.id,rec)
        if st not in ("admin","vip","trial","warning"):
            await q.message.reply_text("🔒 VIP فقط"); return
        try:
            fake=_FakeUpdate(q.message,q.from_user)
            handlers={"/predict":cmd_predict,"/whales":cmd_whales,"/explosions":cmd_explosions,
                "/pump":cmd_pump,"/bottom":cmd_bottoms,"/shortsradar":cmd_shorts_radar,
                "/alpha":cmd_alpha,"/active":cmd_active,"/golden":cmd_golden,"/daily":cmd_daily,
                "/alpha_v2":cmd_alpha_radar_v2,"/radar":cmd_radar,"/spot":cmd_spot}
            fn=handlers.get(cmd)
            if fn: await fn(fake,ctx)
        except Exception as e:
            try: await q.message.reply_text(f"⚠️ {str(e)[:150]}")
            except Exception as _ex: log.debug('ignored: %s', _ex)
        return
    if q.data.startswith("ind:"):
        if q.from_user.id!=ADMIN_ID: return
        try:
            sym=q.data.split(":")[1]; res=await asyncio.to_thread(get_analysis,sym)
            await q.message.reply_text(build_admin_extras(res))
        except Exception as e: await q.message.reply_text(f"⚠️ {str(e)[:200]}")
        return
    if q.data.startswith("liq:"):
        if q.from_user.id!=ADMIN_ID: return
        try:
            sym=q.data.split(":")[1]; liq=await asyncio.to_thread(liquidity_radar,sym)
            if not liq: await q.message.reply_text("لا بيانات"); return
            bias="🟢" if liq["ratio"]>0.55 else ("🔴" if liq["ratio"]<0.45 else "⚖️")
            await q.message.reply_text(f"💧 {sym}\n🟢 ${liq['bids']:,.0f}\n🔴 ${liq['asks']:,.0f}\n{liq['ratio']*100:.1f}% | {bias}")
        except Exception as _ex: log.debug('ignored: %s', _ex)
        return
    if q.data.startswith("whale:"):
        if q.from_user.id!=ADMIN_ID: return
        try:
            sym=q.data.split(":")[1]; w,largest,bv,sv=await asyncio.to_thread(whale_radar,sym)
            if w is None: await q.message.reply_text("لا بيانات"); return
            total=bv+sv; buy_pct=(bv/total*100) if total>0 else 0
            raw_direction="شراء" if buy_pct>55 else ("بيع" if buy_pct<45 else "مختلط")
            ai=await asyncio.to_thread(get_analysis,sym)
            ai_direction="🟢 شراء" if ai["side"]==1 else "🔴 بيع"
            await q.message.reply_text(f"🐋 {sym}\n📊 {w} صفقة كبيرة\n💰 ${largest:,.0f}\nتدفق السوق: {raw_direction} {buy_pct:.0f}%\n🤖 قرار AI: {ai_direction} · {ai['grade']}")
        except Exception as _ex: log.debug('ignored: %s', _ex)
        return
    if q.data.startswith("btcb:"):
        if q.from_user.id!=ADMIN_ID: return
        sym=q.data.split(":")[1]
        if _BT_BUSY[0]:
            await q.message.reply_text("⏳ يوجد اختبار آخر قيد التشغيل؛ انتظر."); return
        _BT_BUSY[0]=True
        try:
            per,a,b,errors=await asyncio.to_thread(backtest_many,[sym],2.0,1)
            text,_=bt_report(per,a,b,sym,errors)
            await q.message.reply_text(text[:4000])
        except Exception as ex:
            log.warning("btcb failed: %s",ex)
            try: await q.message.reply_text(f"⚠️ {str(ex)[:150]}")
            except Exception: pass
        finally:
            _BT_BUSY[0]=False
        return
    if q.data.startswith(("tv:","chart:")):
        parts=q.data.split(":"); sym=parts[1]; tf=parts[2] if len(parts)>2 and parts[2] in TV_IV else None
        if cb_throttled(q.from_user.id,4):
            await q.message.reply_text("⏳ انتظر قليلاً ثم أعد المحاولة"); return
        user=touch_user(q.from_user,"tvchart"); st,_=user_status(q.from_user.id,user)
        if st=="blocked":
            await q.message.reply_text(t("blocked",get_user_lang(q.from_user.id),contact=(CONTACT_LINK or CHANNEL_LINK))); return
        lang=get_user_lang(q.from_user.id)
        wait_m=await q.message.reply_text("📈 جارٍ رسم الشارت والنماذج..." if lang=="ar" else "📈 Drawing chart & patterns...")
        try:
            res=await asyncio.to_thread(get_analysis,sym)
            tf=tf or res["tf"]
            img,pats=await asyncio.to_thread(build_tv_for,sym,tf,res)
            await ctx.bot.send_photo(q.message.chat.id,photo=img,caption=tv_caption(sym,tf,pats,lang)[:1000],
                                     parse_mode=ParseMode.HTML,reply_markup=tv_keyboard(sym,tf,lang),
                                     protect_content=(st!="admin" and PROTECT))
        except PairNotFound: await q.message.reply_text(t("not_found",lang,sym=sym))
        except NoData: await q.message.reply_text(t("no_data",lang))
        except Exception:
            log.exception("tvchart"); await q.message.reply_text("⚠️ تعذر إنشاء الشارت الآن" if lang=="ar" else "⚠️ Couldn't build the chart now")
        finally:
            try: await wait_m.delete()
            except Exception as _ex: log.debug('ignored: %s', _ex)
        return
    if q.data.startswith("pchart:"):
        parts=q.data.split(":"); sym=parts[1]
        if q.from_user.id != ADMIN_ID:
            await q.message.reply_text("⛔ للأدمن فقط"); return
        if cb_throttled(q.from_user.id): await q.message.reply_text("⏳ انتظر قليلاً ثم أعد المحاولة"); return
        try:
            res=await asyncio.to_thread(get_analysis,sym)
            img=await asyncio.to_thread(render_pattern_chart,res,"admin")
            await ctx.bot.send_photo(q.message.chat.id,photo=img)
        except Exception:
            log.exception("pchart"); await q.message.reply_text("⚠️ تعذر إنشاء الشارت الآن")
        return
    if q.data.startswith("tf:"):
        parts=q.data.split(":"); sym,tf=parts[1],parts[2]
        if cb_throttled(q.from_user.id): await q.message.reply_text("⏳ انتظر قليلاً ثم أعد المحاولة"); return
        user=touch_user(q.from_user,"refresh"); st,_=user_status(q.from_user.id,user)
        tier="admin" if st=="admin" else ("vip" if st=="vip" else "free")
        lang=get_user_lang(q.from_user.id)
        _candle_cache.pop((sym,tf,450,215,False,None),None); _analysis_cache.pop(sym,None)
        try:
            res=await asyncio.to_thread(get_analysis,sym); source=res.get("source","binance_fut")
            kb=keyboard(sym,res["tf"],tier,source,lang)
            img=await asyncio.to_thread(render_chart,res,tier)
            await ctx.bot.send_photo(q.message.chat.id,photo=img,protect_content=(st!="admin" and PROTECT),reply_markup=kb)
            if tier=="admin" and not res.get("wait"): await send_admin_copy(q.message,res)
            cur_pts=store.data["users"].get(str(q.from_user.id),{}).get("points",0)
            bot_un=ctx.application.bot_data.get("username","")
            await send_points_flash(q.message,cur_pts,q.from_user.id,bot_un)
        except Exception as _ex: log.debug('ignored: %s', _ex)

def free_event_text(coin,tf,side,e,R,trade):
    k=e["kind"]
    if k in ("ENTRY","BE_MOVED"): return None
    return event_text(coin,tf,side,e,R,"vip",trade=trade)

def grade_winrate(grade):
    with store.lock: h=[x for x in store.data["history"] if x.get("grade")==grade and not x.get("shadow") and x.get("setup")!="RADAR"]
    if len(h)<20: return None,len(h)
    wins=sum(1 for x in h if (x.get("R") or 0)>0)
    return round(100*wins/len(h),1),len(h)

def admin_stats_line(res):
    wr,n=grade_winrate(res.get("grade"))
    if wr is None:
        return f"📊 [أدمن] درجة {res.get('grade')}: بيانات غير كافية ({n}/20 صفقة مغلقة)"
    return f"📊 [أدمن] درجة {res.get('grade')}: نجاح تاريخي {wr}% من {n} صفقة"

def eth_exchange_flows(hours=1,min_eth=ETH_MIN_TX):
    if not ETHERSCAN_KEY or not ETH_WATCH: return []
    out=[]; start_ts=time.time()-hours*3600
    for addr in ETH_WATCH[:10]:
        try:
            r=requests.get("https://api.etherscan.io/v2/api",
                params={"chainid":1,"module":"account","action":"txlist","address":addr,
                    "startblock":0,"endblock":99999999,"page":1,"offset":50,"sort":"desc","apikey":ETHERSCAN_KEY},timeout=10)
            data=r.json()
            if str(data.get("status"))!="1": continue
            for tx in data.get("result",[]):
                if int(tx.get("timeStamp",0))<start_ts: break
                eth=int(tx.get("value",0))/1e18
                if eth<min_eth: continue
                frm=(tx.get("from") or "").lower(); to=(tx.get("to") or "").lower()
                if to==addr: flow="إيداع في البورصة (ضغط بيع محتمل)"
                elif frm==addr: flow="سحب من البورصة (تجميع محتمل)"
                else: continue
                out.append(f"• ETH {eth:,.0f} — {flow}")
        except Exception: continue
        time.sleep(0.25)
    return out[:10]

def whale_alert_recent(min_usd=1_000_000,minutes=60):
    if not WHALE_ALERT_KEY: return []
    try:
        start=int(time.time())-minutes*60
        r=requests.get("https://api.whale-alert.io/v1/transactions",
            params={"api_key":WHALE_ALERT_KEY,"min_value":int(min_usd),"start":start},timeout=10)
        if r.status_code!=200: return []
        out=[]
        for tx in r.json().get("transactions",[]):
            sym=(tx.get("symbol") or "").upper(); usd=float(tx.get("amount_usd") or 0)
            frm=(tx.get("from") or {}).get("owner_type","unknown"); to=(tx.get("to") or {}).get("owner_type","unknown")
            if to=="exchange" and frm!="exchange": flow="إيداع في بورصة (ضغط بيع محتمل)"
            elif frm=="exchange" and to!="exchange": flow="سحب من بورصة (تجميع محتمل)"
            else: flow="تحويل بين محافظ"
            out.append(f"• {sym} ${usd:,.0f} — {flow}")
        return out
    except Exception: return []

async def on_error(update,ctx):
    err=ctx.error
    if err.__class__.__name__=="Conflict":
        log.error("⚠️ 409 Conflict: نسخة أخرى من البوت تعمل بنفس التوكن (Railway: أوقف النشر القديم/اجعل replicas=1، وأوقف أي نسخة محلية)")
        return
    log.error("err: %s",err,exc_info=err)

async def log_updates(update,ctx):
    q=update.callback_query
    if q: log.info("🔘 callback %s من %s",q.data,q.from_user.id)

async def cmd_version(update,ctx):
    if not update.message: return
    ai_state = "مفعّل" if RYMA_AI_ENABLED else "متوقف"
    ml_state = "مفعّل" if RYMA_ML_ENABLED and os.path.isfile(RYMA_ML_MODEL_PATH) else "غير مهيأ"
    await update.message.reply_text(
        f"💎 Ryma Crypto\nالإصدار: {BOT_VERSION}\nطبقة AI: {ai_state}\nنموذج ML: {ml_state}\nالتنفيذ الآلي: معطّل (تنبيهات فقط)"
    )


async def cmd_botinfo(update,ctx):
    if update.effective_user.id!=ADMIN_ID: return
    w=await ctx.bot.get_webhook_info()
    await update.message.reply_text(
        f"version: {BOT_VERSION}\nwebhook: {w.url or 'لا يوجد ✅'}\nallowed_updates: {w.allowed_updates or 'الافتراضي ✅'}\n"
        f"pending: {w.pending_update_count}\nlast_error: {w.last_error_message or '-'}")

async def on_text(update,ctx):
    if not update.message or not update.message.text: return
    text=update.message.text.strip(); uid=str(update.effective_user.id)
    if ctx.user_data is None: ctx.user_data={}
    if re.search(r'[؀-ۿ]',text): lang="ar"
    elif len(text.split())>=3: lang="en"
    else: lang=get_user_lang(update.effective_user.id)
    set_user_lang(update.effective_user.id,lang)
    st,ok=await gate(update)
    if not ok: return
    if 'awaiting_risk' in ctx.user_data:
        sym=ctx.user_data.pop('awaiting_risk')
        try:
            cap,risk_pct=map(float,text.split())
            res=await asyncio.to_thread(get_analysis,sym,True)
            if res.get("wait"):
                await update.message.reply_text("⏳ لا توجد صفقة حالياً لهذه العملة، فلا حساب مخاطر." if lang!="en" else "⏳ No active setup for this coin, so no risk calc."); return
            entry=res['lv']['entry']; sl=res['lv']['sl']
            risk_amount=cap*(risk_pct/100); price_diff=abs(entry-sl)
            position_size=risk_amount/price_diff; position_value=position_size*entry
            leverage=position_value/cap if cap>0 else 0
            if lang=="en":
                msg=(f"🧮 <b>Risk Management Result for {sym}:</b>\n\n💰 Capital: ${cap}\n"
                    f"🛑 Risk ({risk_pct}%): ${risk_amount:.2f}\n➡️ Position Size: {position_size:.4f}\n"
                    f"💵 Position Value: ${position_value:.2f}\n\n⚙️ <b>Suggested Leverage:</b> {leverage:.1f}x\n"
                    f"<i>(Always use Isolated margin)</i>")
            else:
                msg=(f"🧮 <b>نتيجة إدارة المخاطر لـ {sym}:</b>\n\n💰 رأس المال: ${cap}\n"
                    f"🛑 المخاطرة ({risk_pct}%): ${risk_amount:.2f}\n➡️ حجم العقد: {position_size:.4f}\n"
                    f"💵 قيمة الصفقة: ${position_value:.2f}\n\n⚙️ <b>الرافعة المقترحة:</b> {leverage:.1f}x\n"
                    f"<i>(استخدم دائماً العزل Isolated)</i>")
            await update.message.reply_text(msg,parse_mode=ParseMode.HTML)
        except Exception:
            await update.message.reply_text("⚠️ Invalid format (1000 2)" if lang=="en" else "⚠️ صيغة خاطئة (مثال: 1000 2)")
        return
    if 'awaiting_port' in ctx.user_data:
        sym=ctx.user_data.pop('awaiting_port')
        try:
            amount=float(text)
            res=await asyncio.to_thread(get_analysis,sym,True); entry=res['price']
            with store.lock:
                if uid not in store.data["portfolios"]: store.data["portfolios"][uid]=[]
                store.data["portfolios"][uid].append({"sym":sym,"entry":entry,"amount":amount})
                store.save("portfolios")
            await update.message.reply_text(
                f"✅ {sym} added to your portfolio (${amount}).\n/portfolio" if lang=="en"
                else f"✅ تمت إضافة {sym} إلى محفظتك (${amount}).\n/portfolio")
        except Exception:
            await update.message.reply_text("⚠️ Send a valid number (100)" if lang=="en" else "⚠️ أرسل رقماً صحيحاً (مثال: 100)")
        return
    sym=clean_symbol(text.split()[0])
    if not sym:
        await update.message.reply_text(t("invalid_symbol",lang)); return
    if sym in EXCLUDE_TICKERS:
        await update.message.reply_text(t("not_supported",lang)); return
    wait=await update.message.reply_text(t("analyzing",lang,sym=sym))
    try:
        res=await asyncio.to_thread(get_analysis,sym)
        tier="admin" if st=="admin" else ("vip" if st=="vip" else "free")
        
        kb=keyboard(sym,res["tf"],tier,"binance_fut",lang)
        text_caption = caption_core(res, tier, lang)
        img=await asyncio.to_thread(render_chart,res,tier)
        await update.message.reply_photo(photo=img, reply_markup=kb)
        await update.message.reply_text(text_caption, parse_mode=ParseMode.HTML, link_preview_options=NO_PREVIEW)
        
        if tier == "admin" and not res.get("wait"):
            await send_admin_copy(update.message, res)
            
        cur_pts=store.data["users"].get(uid,{}).get("points",0)
        bot_un=ctx.application.bot_data.get("username","")
        await send_points_flash(update.message,cur_pts,update.effective_user.id,bot_un)
    except PairNotFound: await update.message.reply_text(t("not_found",lang,sym=sym))
    except NoData: await update.message.reply_text(t("no_data",lang))
    except Exception:
        log.exception("handle"); await update.message.reply_text(t("error",lang))
    finally:
        try: await wait.delete()
        except Exception as _ex: log.debug('ignored: %s', _ex)

# ======================= أوامر عامة إضافية (من النسخة الخفيفة) =======================
def _http_json(url,timeout=15):
    r=requests.get(url,headers={"User-Agent":"Mozilla/5.0"},timeout=timeout); r.raise_for_status(); return r.json()

def _big(n):
    for u,d in (("T",1e12),("B",1e9),("M",1e6),("K",1e3)):
        if abs(n)>=d: return f"{n/d:.2f}{u}"
    return f"{n:.0f}"

async def cmd_fear(update,ctx):
    touch_user(update.effective_user,"/fear")
    try:
        d=(await asyncio.to_thread(_http_json,"https://api.alternative.me/fng/?limit=2"))["data"]
        await update.message.reply_text(f"😱 <b>مؤشر الخوف والطمع</b>\nالآن: <b>{d[0]['value']}</b> — {d[0]['value_classification']}\n"
                                        f"أمس: {d[1]['value']} — {d[1]['value_classification']}",parse_mode=ParseMode.HTML)
    except Exception: await update.message.reply_text("⚠️ تعذر جلب المؤشر حالياً")

async def cmd_market(update,ctx):
    touch_user(update.effective_user,"/market")
    try:
        g=(await asyncio.to_thread(_http_json,"https://api.coingecko.com/api/v3/global"))["data"]
        p=g["market_cap_percentage"]
        await update.message.reply_text(
            f"🌍 <b>السوق</b>\nالقيمة السوقية: ${_big(g['total_market_cap']['usd'])} "
            f"({g['market_cap_change_percentage_24h_usd']:+.2f}% / 24س)\n"
            f"هيمنة BTC: {p.get('btc',0):.1f}% | ETH: {p.get('eth',0):.1f}%\n"
            f"حجم 24س: ${_big(g['total_volume']['usd'])}",parse_mode=ParseMode.HTML)
    except Exception: await update.message.reply_text("⚠️ تعذر جلب بيانات السوق حالياً")

async def cmd_top(update,ctx):
    touch_user(update.effective_user,"/top")
    try:
        rows=await asyncio.to_thread(binance_futures_all_tickers)
        rows=[r for r in (rows or []) if r["volume"]>20e6]
        rows.sort(key=lambda r:-r["change"])
        f=lambda r:f"• {r['symbol']}: {r['change']:+.2f}% (${_big(r['volume'])})"
        await update.message.reply_text("🚀 <b>الأكثر ارتفاعاً</b>\n"+"\n".join(map(f,rows[:7]))+
                                        "\n\n📉 <b>الأكثر انخفاضاً</b>\n"+"\n".join(map(f,rows[-7:][::-1])),parse_mode=ParseMode.HTML)
    except Exception: await update.message.reply_text("⚠️ تعذر جلب البيانات حالياً")

async def cmd_tools(update,ctx):
    touch_user(update.effective_user,"/tools")
    await update.message.reply_text(
        "🧰 <b>أدوات مفيدة</b>\n• coinmarketcap.com — الأسعار\n• coingecko.com — بيانات اجتماعية\n"
        "• tradingview.com — الرسوم والتحليل\n• defillama.com — القيمة المقفلة DeFi\n"
        "• cryptoquant.com — تحليلات on-chain\n• token.unlocks.app — فتح الرموز\n"
        "• arkhamintelligence.com — تتبع المحافظ\n• dappradar.com — التطبيقات اللامركزية",
        parse_mode=ParseMode.HTML,link_preview_options=NO_PREVIEW)

async def cmd_riskcalc(update,ctx):
    touch_user(update.effective_user,"/risk")
    try:
        cap,rk,entry,sl=[float(x) for x in ctx.args[:4]]
        dist=abs(entry-sl); amt=cap*rk/100; size=amt/dist
        await update.message.reply_text(f"🧮 <b>حجم الصفقة</b>\nالمخاطرة: ${amt:.2f}\nالكمية: <code>{size:.6g}</code>\n"
                                        f"قيمة الصفقة: ${size*entry:,.2f}",parse_mode=ParseMode.HTML)
    except Exception:
        await update.message.reply_text("الاستخدام: <code>/risk رأس_المال نسبة_المخاطرة دخول وقف</code>\nمثال: /risk 1000 1 65000 63500",
                                        parse_mode=ParseMode.HTML)

PUBLIC_COMMANDS=[("start","ابدأ / Start"),("help","المساعدة / Help"),("myid","رقمي / My ID"),
                 ("vip","VIP"),("menu","قائمتي / Menu 📋"),("portfolio","محفظتي / Portfolio 📊"),
                 ("points","نقاطي / Points 🎯"),("myref","رابط الإحالة / Referral 🔗"),
                 ("fear","الخوف والطمع"),("market","حالة السوق"),("top","الأكثر ارتفاعاً"),("risk","حاسبة المخاطر"),("spot","فرص السبوت"),("plan","خطة DCA/Grid")]


def info_dca_plan(entry, capital=1000.0, slices=3, step_pct=4.0):
    """خطة DCA معلوماتية فقط — لا تنفّذ أوامر."""
    levels = []
    per = capital / max(1, slices)
    for i in range(slices):
        px = entry * (1 - (i * step_pct / 100.0))
        levels.append(dict(n=i+1, price=round(px, 8), amount=round(per, 2), qty=round(per/px, 6) if px>0 else 0))
    avg = sum(x["price"]*x["amount"] for x in levels) / capital if capital else entry
    return dict(levels=levels, avg_entry=round(avg, 8), capital=capital, note="معلومات فقط — لا تنفيذ تلقائي")


def info_grid_plan(mid, capital=1000.0, grids=6, spacing_pct=1.5):
    """خطة Grid معلوماتية فقط — مستويات للمراقبة اليدوية."""
    half = grids // 2
    levels = []
    per = capital / max(1, grids)
    for i in range(-half, half+1):
        if i == 0 and grids % 2 == 0:
            continue
        px = mid * (1 + i * spacing_pct / 100.0)
        side = "شراء" if i < 0 else ("بيع" if i > 0 else "محور")
        levels.append(dict(side=side, price=round(px, 8), amount=round(per, 2)))
    return dict(levels=levels[:grids], mid=mid, capital=capital, note="معلومات فقط — لا تنفيذ تلقائي")


def get_crypto_news(symbol):
    try:
        url=f"https://min-api.cryptocompare.com/data/v2/news/?lang=EN&categories={symbol}"
        r=requests.get(url,timeout=5); data=r.json()
        if data.get('Data'): return data['Data'][0]['title']
    except Exception as _ex: log.debug('ignored: %s', _ex)
    return "لا توجد أخبار هامة حالياً."

# ============ رادار الفرص المبكرة (وضع الظل) ============
_radar_seen = {}



def _spot_universe_rows():
    """Spot watch-list universe = merged Futures tickers across Binance and every fallback venue."""
    return all_futures_ticker_rows() or []

def spot_opportunities(limit=12):
    """Spot watch-list with two honest, separately labelled kinds:
    - 'trend': SYS LONG setup with 2H close above EMA200 (same filter as L_vol_break) — needs the real signal.
    - 'crash': heavy drawdown (30d <= -30%), RSI <= 40 and near the 60d low — a bottoming WATCH, not a buy call.
    Neither kind is posted automatically; both are read-only watch items."""
    out=[]
    rows=_spot_universe_rows()
    candidates=[]
    for x in rows:
        try:
            sym=str(x["symbol"]).upper(); price=float(x["price"]); vol=float(x["volume"])
            if sym in STABLES or sym in EXCLUDE_TICKERS or sym in DAILY_EXCLUDE or price<=0 or vol<MIN_SIGNAL_VOL_USDT: continue
            candidates.append((vol,sym,float(x.get("change",0) or 0)))
        except Exception: continue
    candidates.sort(reverse=True)
    seen=set()
    for _,sym,ch24 in candidates[:max(60,limit*6)]:
        try:
            daily=add_indicators(get_candles(sym,"1d",100,ttl=600,min_bars=40),100)
            close=daily["close"]; price=float(close.iloc[-1])
            if len(close)<30 or price<=0: continue
            rsi=round(float(daily["rsi"].iloc[-1]),1) if pd.notna(daily["rsi"].iloc[-1]) else 50.0
            low60=float(daily["low"].tail(60).min())
            ch30=round((price/float(close.iloc[-30])-1)*100,1)
            ch7=round((price/float(close.iloc[-7])-1)*100,1)
            dist_low=round((price/low60-1)*100,1) if low60>0 else 0.0
            base=dict(sym=sym,price=price,ch24=round(ch24,1),ch7=ch7,ch30=ch30,rsi=rsi,dist_low=dist_low,
                      side=1,horizon="1–2 شهر",low60=low60,reasons=[])
            stopped=price>float(daily["low"].iloc[-4:-1].min())
            if ch30<=-30 and rsi<=40 and dist_low<=35 and stopped and sym not in seen:
                seen.add(sym)
                out.append(dict(base,kind="crash",score=round(-ch30,1),grade="C",
                  note="هبوط حاد وRSI منخفض قرب القاع — مراقبة ارتداد فقط، ليس إشارة شراء",
                  reasons=[f"هبوط 30ي {ch30:+.0f}%",f"RSI {rsi}"],
                  plan=dict(buy1=price,buy2=max(price*0.9,low60),buy3=low60*0.98,invalid=low60*0.95,tp1=price*1.15,tp2=price*1.3,atr=None)))
                continue
            r=get_analysis(sym)
            f=(r or {}).get("factor_scores") or {}
            lc=((r or {}).get("sys_conds") or {}).get(1) or []
            if not r or r["side"]!=1 or not lc or not lc[0][1] or int(f.get("conds_met",0))<2: continue
            lv=r["lv"]
            if sym in seen: continue
            seen.add(sym)
            out.append(dict(base,price=float(r["price"]),kind="trend",score=r["score"],grade=r["grade"],
              note="قراءة نظام LONG (2H فوق EMA200) — للمراقبة فقط، لا تنفيذ تلقائي",
              reasons=list(r.get("reasons",[])),
              plan=dict(buy1=float(r["price"]),buy2=max(float(r["price"])-1.2*lv["atr"],low60),buy3=max(float(r["price"])-2.2*lv["atr"],low60*0.98),
                invalid=lv["sl"],tp1=lv["tps"][2]["px"],tp2=lv["tps"][3]["px"],atr=lv["atr"])))
            if len(out)>=limit*2: break
        except Exception as ex: log.debug("spot radar %s: %s",sym,ex)
    out.sort(key=lambda x:(1 if x.get("kind")=="trend" else 0,{"A":3,"B":2,"C":1}.get(x["grade"],0),x["score"]),reverse=True)
    return out[:limit]

def build_spot_text(rows, lang="ar"):
    if not rows:
        return "🌱 لا توجد فرص سبوت مؤهلة حالياً." if lang != "en" else "🌱 No qualifying spot setups now."
    lines = [
        "🌱 <b>فرص السبوت (أفق 1–2 شهر)</b>",
        "📋 تنبيه ومعلومات فقط — البوت لا ينفّذ أي صفقة.",
        "تجميع حذر محتمل بعد هبوط، مع خطة مستويات للمراقبة.",
        "━━━━━━━━━━━━━━━━",
        ""
    ]
    for r in rows[:10]:
        plan = r.get("plan") or {}
        lines.append(f"• <b>#{r['sym']}</b> · ${r['price']:.6g} · نقاط {r['score']}")
        lines.append(f"  30ي {r['ch30']:+.1f}% | 7ي {r['ch7']:+.1f}% | RSI {r['rsi']} | قرب القاع {r.get('dist_low', '—')}%")
        if r.get("reasons"):
            lines.append(f"  ✓ {' · '.join(r['reasons'][:4])}")
        if plan:
            lines.append(f"  📥 تجميع مقترح: {plan.get('buy1')} / {plan.get('buy2')} / {plan.get('buy3')}")
            lines.append(f"  🎯 أهداف مراقبة: {plan.get('tp1')} → {plan.get('tp2')}")
            lines.append(f"  🛑 إبطال الفكرة: {plan.get('invalid')}")
        lines.append(f"  <i>{r.get('note','')}</i>")
        lines.append("")
    lines += [
        "⚠️ ليست نصيحة مالية ولا أمر شراء.",
        "البوت للتنبيه والتحليل فقط — التنفيذ قرارك اليدوي.",
        RISK_WARNING_AR
    ]
    return chr(10).join(lines)


def radar_scan(symbols):
    """Early-opportunity radar ranked by the canonical AI signal engine."""
    out=[]
    for sym in symbols:
        try:
            r=get_analysis(sym)
            if not r or not r.get("lv"): continue
            d=r.get("df")
            move=float(d["close"].pct_change(2).iloc[-1]*100) if d is not None and len(d)>2 else 0.0
            v=d["volume"] if d is not None and "volume" in d else None
            vol_ratio=float(v.iloc[-1]/v.tail(21).iloc[:-1].mean()) if v is not None and len(v)>20 and v.tail(21).iloc[:-1].mean()>0 else 0.0
            try: _p,ch24,_c7=ticker_change(sym)
            except Exception: ch24=0.0
            hit=dict(r)
            hit.update(move=round(move,2),vol_ratio=round(vol_ratio,2),ch24=round(float(ch24 or 0),2),
                       engine_aligned=True,ai_radar=True)
            out.append(hit)
        except Exception as ex: log.debug("AI radar %s: %s",sym,ex)
    out.sort(key=lambda x:({"A+":4,"A":3,"B":2,"C":1}.get(x.get("grade"),0),float(x.get("score",0))),reverse=True)
    return out


async def shadow_loop(app):
    """Internal paper tracking of CONFIRMED SYS opportunities. Never published; reported by /shadow only."""
    await asyncio.sleep(120)
    while True:
        try:
            cutoff = time.time() - 48 * 3600
            for k in [k for k, t in _radar_seen.items() if t < cutoff]: _radar_seen.pop(k, None)
            syms = await asyncio.to_thread(top_symbols, 80)
            hits = await asyncio.to_thread(radar_scan, syms)
            new = []
            for hit in hits:
                if not hit.get("opportunity") or not _grade_ok(hit.get("grade", "C")): continue
                key = f"{hit['sym']}:{hit['bar_t']}"
                if key in _radar_seen: continue
                _radar_seen[key] = time.time()
                shadows = [p for p in active_signals(include_shadow=True) if _is_shadow(p)]
                if any(p.get("coin") == hit["sym"] for p in shadows) or len(shadows) >= SHADOW_MAX_OPEN: continue
                await asyncio.to_thread(track_signal, hit, True)
                new.append(hit)
            if new and ADMIN_ID:
                lines = [f"🧪 <b>الظل</b> · {len(new)} فرصة SYS مؤكدة (تتبع داخلي)", "━━━━━━━━━━━━━━━━"]
                for h in new:
                    lines.append(f"{'🟢 LONG' if h['side'] == 1 else '🔴 SHORT'} <b>#{h['sym']}</b> | {fmt(h['price'])} | {h['grade']}")
                try: await app.bot.send_message(ADMIN_ID, "\n".join(lines), parse_mode=ParseMode.HTML, link_preview_options=NO_PREVIEW)
                except Exception as _ex: log.debug("shadow notify: %s", _ex)
        except asyncio.CancelledError: raise
        except Exception: log.exception("shadow_loop")
        await asyncio.sleep(CYCLE_RADAR)



async def cmd_shadow(update, ctx):
    if not update.effective_user or update.effective_user.id != ADMIN_ID: return
    with store.lock:
        hist = [x for x in store.data["history"] if x.get("setup") == "RADAR"]
        act = [p for p in store.data["signals"] if p.get("setup") == "RADAR" and p.get("state") in ("pending", "open")]
    rs = [x["R"] for x in hist if x.get("R") is not None]
    wins = sum(1 for r in rs if r > 0)
    gross = sum(r for r in rs if r > 0); loss = -sum(r for r in rs if r <= 0)
    pf = round(gross / loss, 2) if loss > 0 else "—"
    await update.message.reply_text(
        f"🧪 وضع الظل — الرادار\nمغلقة: {len(rs)} | رابحة: {wins}\nمجموع R بعد الرسوم: {sum(rs):+.2f} | PF: {pf}\nمفتوحة الآن: {len(act)}\n"
        f"ملاحظة: هذه نتائج داخلية فقط، لم تُنشر لأحد.")

_trendspider_queue = None
_trendspider_seen = {}

def _trendspider_timestamp(value):
    if isinstance(value, (int, float)):
        stamp=float(value)
        if stamp > 10_000_000_000: stamp /= 1000.0
        return int(stamp)
    if isinstance(value, str) and value.strip():
        raw=value.strip()
        try:
            stamp=float(raw)
            if stamp > 10_000_000_000: stamp /= 1000.0
            return int(stamp)
        except ValueError:
            try:
                parsed=dt.datetime.fromisoformat(raw.replace("Z","+00:00"))
                if parsed.tzinfo is None: parsed=parsed.replace(tzinfo=dt.timezone.utc)
                return int(parsed.timestamp())
            except Exception:
                return None
    return None

def _trendspider_normalize(payload):
    raw=(payload.get("symbol") or payload.get("ticker") or payload.get("instrument") or "")
    raw=str(raw).strip().upper()
    if ":" in raw: raw=raw.rsplit(":",1)[-1]
    raw=raw.replace(".P","").replace("_PERP","").replace("-PERP","")
    sym=clean_symbol(raw)
    action=str(payload.get("action") or payload.get("side") or payload.get("signal") or "").strip().upper()
    side=1 if action in ("BUY","LONG","BULL","BULLISH") else (-1 if action in ("SELL","SHORT","BEAR","BEARISH") else 0)
    stamp=_trendspider_timestamp(payload.get("timestamp") or payload.get("time") or payload.get("timenow"))
    event_id=str(payload.get("id") or payload.get("alert_id") or payload.get("event_id") or "")
    if not event_id:
        event_id=hashlib.sha256(json.dumps(payload,sort_keys=True,ensure_ascii=False,default=str).encode()).hexdigest()
    if not sym or not side or not stamp:
        raise ValueError("required fields: symbol, action (buy/sell), timestamp")
    safe_payload={k:v for k,v in payload.items() if str(k).lower() not in ("secret","token")}
    return {"id":event_id,"symbol":sym,"side":side,"timestamp":stamp,"raw":safe_payload,
            "strategy":str(payload.get("strategy") or payload.get("name") or payload.get("alert") or "")[:40]}

async def _trendspider_webhook(request):
    if _aiohttp_web is None:
        raise RuntimeError("aiohttp is not installed")
    if not TRENDSPIDER_SECRET:
        return _aiohttp_web.json_response({"ok":False,"error":"webhook disabled"},status=503)
    try:
        payload=await request.json()
        if not isinstance(payload,dict): raise ValueError("JSON object required")
    except Exception as ex:
        return _aiohttp_web.json_response({"ok":False,"error":f"invalid JSON: {str(ex)[:120]}"},status=400)
    supplied=request.headers.get("X-Ryma-Secret","")
    auth=request.headers.get("Authorization","")
    if auth.lower().startswith("bearer "):
        supplied=auth[7:].strip()
    if not supplied:
        supplied=str(payload.get("secret") or payload.get("token") or "")
    if not hmac.compare_digest(str(supplied).encode("utf-8","replace"),TRENDSPIDER_SECRET.encode("utf-8")):
        return _aiohttp_web.json_response({"ok":False,"error":"unauthorized"},status=401)
    try:
        alert=_trendspider_normalize(payload)
    except Exception as ex:
        return _aiohttp_web.json_response({"ok":False,"error":str(ex)[:160]},status=400)
    now=int(time.time())
    if abs(now-alert["timestamp"])>TRENDSPIDER_MAX_SKEW_SEC:
        return _aiohttp_web.json_response({"ok":False,"error":"stale/future alert timestamp"},status=400)
    # Keep a bounded replay cache; event IDs are consumed before enqueueing.
    for key,seen_at in list(_trendspider_seen.items()):
        if now-seen_at>86400: _trendspider_seen.pop(key,None)
    if alert["id"] in _trendspider_seen:
        return _aiohttp_web.json_response({"ok":True,"duplicate":True},status=200)
    if _trendspider_queue is None or _trendspider_queue.full():
        return _aiohttp_web.json_response({"ok":False,"error":"queue unavailable/full"},status=503)
    _trendspider_seen[alert["id"]]=now
    if len(_trendspider_seen)>5000:
        oldest=sorted(_trendspider_seen.items(),key=lambda x:x[1])[:1000]
        for key,_ in oldest: _trendspider_seen.pop(key,None)
    await _trendspider_queue.put(alert)
    return _aiohttp_web.json_response({"ok":True,"queued":True,"symbol":alert["symbol"]},status=202)

async def _trendspider_health(request):
    return _aiohttp_web.json_response({"ok":True,"service":"ryma-trendspider-bridge"})

async def _trendspider_worker(app):
    while True:
        alert=await _trendspider_queue.get()
        try:
            res=await asyncio.to_thread(_trendspider_signal,alert)
            if res is None: continue
            if not _can_post(res):
                log.info("TrendSpider duplicate/active/cooldown skipped for %s",res["sym"]); continue
            if not _daily_has_room(route_tier(res)):
                log.info("TrendSpider alert skipped (daily channel limit reached) for %s",res["sym"]); continue
            tier,sent,ok,_r=await dispatch_signal(app.bot,res,admin_copy=True)
            if ok: log.info("TrendSpider alert published for %s (tier=%s grade=%s confirm=%s)",res["sym"],tier,res["grade"],res["ts_confirm"])
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("TrendSpider webhook processing failed")
        finally:
            _trendspider_queue.task_done()

# ---------------- Coin watch: BEAT / POWER / LAB / PIPPIN / AKE (news + automatic token unlocks) ----------------
# Information only: every message carries a "not a recommendation" line. No price forecasts are generated.
COIN_WATCH=[c.strip().upper() for c in _e("COIN_WATCH","BEAT,POWER,LAB,PIPPIN,AKE").split(",") if c.strip()]
TOKENOMIST_API_KEY=_e("TOKENOMIST_API_KEY","")   # free/paid key from tokenomist.ai; without it unlock reminders stay off
COIN_NEWS_FEEDS=["https://www.coindesk.com/arc/outboundfeeds/rss/","https://cointelegraph.com/rss"]
COIN_WATCH_PATTERNS={
    "BEAT":[r"\bBEAT\b"],                       # uppercase only: avoids the English word "beat"
    "POWER":[r"\bPOWER LAB\b", r"\$POWER\b"],
    "LAB":[r"\$LAB\b"],
    "PIPPIN":[r"(?i)\bpippin\b"],
    "AKE":[r"\bAKE\b", r"(?i)\bakedo\b"],
}

def _coin_mentions(text):
    out=[]
    for sym in COIN_WATCH:
        for pat in COIN_WATCH_PATTERNS.get(sym,[]):
            if re.search(pat,text): out.append(sym); break
    return out

def _fetch_coin_news():
    import xml.etree.ElementTree as ET
    items=[]
    for url in COIN_NEWS_FEEDS:
        try:
            r=requests.get(url,timeout=12,headers={"User-Agent":"Mozilla/5.0"})
            if r.status_code!=200: continue
            for it in ET.fromstring(r.content).iter("item"):
                title=(it.findtext("title") or "").strip()
                link=(it.findtext("link") or "").strip()
                desc=re.sub(r"<[^>]+>","",it.findtext("description") or "")[:300]
                if link: items.append((title,link,desc))
        except Exception as ex: log.debug("coin news %s: %s",url,str(ex)[:120])
    return items

def _fetch_token_unlocks():
    """Automatic unlock calendar from Tokenomist (one request per hour covers all tokens; filtered to COIN_WATCH here)."""
    if not TOKENOMIST_API_KEY: return None
    today=dt.date.today(); until=today+dt.timedelta(days=60)
    r=requests.get("https://api.tokenomist.ai/v1/unlock/events/upcoming",
                   headers={"x-api-key":TOKENOMIST_API_KEY},
                   params={"minUnlockDate":today.isoformat(),"maxUnlockDate":until.isoformat()},timeout=15)
    if r.status_code!=200:
        log.warning("Tokenomist unlocks HTTP %s: %s",r.status_code,r.text[:150]); return None
    out=[]
    for it in (r.json().get("data") or []):
        sym=str(it.get("tokenSymbol","")).upper()
        if sym not in COIN_WATCH: continue
        ev=it.get("upcomingEvent") or {}
        date_s=str(ev.get("unlockDate") or "")[:10]
        amt=((ev.get("cliffUnlocks") or {}).get("totalCliffAmount"))
        pct=it.get("releasedPercentage")
        if date_s: out.append((sym,date_s,amt,pct))
    return out

async def _post_both_channels(bot,text):
    for chat in (VIP_CHANNEL_ID,CHANNEL_ID):
        if not chat: continue
        try: await bot.send_message(chat,text,parse_mode=ParseMode.HTML,protect_content=PROTECT,link_preview_options=NO_PREVIEW)
        except Exception as ex: log.warning("coin watch post: %s",str(ex)[:120])

async def _coin_watch_cycle(bot):
    import html as _html
    with store.lock:
        seen=store.data["settings"].setdefault("coin_watch_seen",{})
        first_run=not seen
    # 1) news: on the very first run only mark existing items as seen, so old headlines are not posted
    for title,link,desc in await asyncio.to_thread(_fetch_coin_news):
        if link in seen: continue
        seen[link]=time.time()
        if first_run: continue
        syms=_coin_mentions(f"{title} {desc}")
        if not syms: continue
        await _post_both_channels(bot,(f"📰 <b>خبر — {' / '.join(syms)}</b>\n{_html.escape(title)}\n{_html.escape(link)}\n\n"
                                       "⚠️ معلومة للمتابعة فقط، وليست توصية شراء أو بيع."))
    # 2) automatic unlock reminders at 7 days and 1 day before the unlock
    unlocks=await asyncio.to_thread(_fetch_token_unlocks)
    today=dt.date.today()
    for sym,date_s,amt,pct in (unlocks or []):
        try: ud=dt.date.fromisoformat(date_s)
        except ValueError: continue
        left=(ud-today).days
        for threshold in (7,1):
            key=f"unlock:{sym}:{date_s}:{threshold}"
            if key in seen or not (0<left<=threshold): continue
            seen[key]=time.time()
            await _post_both_channels(bot,(f"📅 <b>تذكير فك قفل — {sym}</b>\n"
                f"التاريخ: {date_s} (بعد {left} يوم)\n"
                + (f"الكمية المفكوكة: {amt}\n" if amt else "")
                + (f"نسبة المفكوك حالياً: {pct}%\n" if pct is not None else "")
                + "\n⚠️ معلومة للمتابعة فقط، وليست توصية شراء أو بيع."))
    with store.lock:
        if len(seen)>1500:
            keep=sorted(seen.items(),key=lambda kv:kv[1] if isinstance(kv[1],(int,float)) else 0,reverse=True)[:1000]
            store.data["settings"]["coin_watch_seen"]=dict(keep)
        store.save("settings")

async def coin_watch_loop(app):
    await asyncio.sleep(300)
    while True:
        try: await _coin_watch_cycle(app.bot)
        except Exception as ex: log.warning("coin_watch: %s",str(ex)[:160])
        await asyncio.sleep(3600)   # hourly, as requested

async def post_init(app):
    global _trendspider_queue
    try: await app.bot.delete_webhook(drop_pending_updates=False)
    except Exception as _ex: log.debug('ignored: %s', _ex)
    try: await app.bot.set_my_commands([BotCommand(c,d) for c,d in PUBLIC_COMMANDS])
    except Exception as _ex: log.debug('ignored: %s', _ex)
    try:
        me=await app.bot.get_me(); app.bot_data["username"]=me.username
        log.info(f"bot username: @{me.username}")
    except Exception as e: log.warning(f"get_me: {e}")
    try:
        n=await asyncio.to_thread(smart_cleanup_trades)
        log.info(f"startup: smart_cleanup نظّفت {n} صفقة")
    except Exception as e: log.warning(f"startup cleanup: {e}")
    app.bot_data["tasks"]=[]
    if TRENDSPIDER_ENABLED:
        if not TRENDSPIDER_SECRET:
            log.error("TrendSpider enabled but TRENDSPIDER_SECRET is missing; receiver remains disabled")
        elif _aiohttp_web is None:
            log.error("TrendSpider enabled but aiohttp is unavailable; install aiohttp")
        else:
            runner=None
            try:
                _trendspider_queue=asyncio.Queue(maxsize=TRENDSPIDER_QUEUE_MAX)
                http_app=_aiohttp_web.Application(client_max_size=16*1024)
                http_app.router.add_post("/trendspider",_trendspider_webhook)
                http_app.router.add_get("/health",_trendspider_health)
                runner=_aiohttp_web.AppRunner(http_app,access_log=None)
                await runner.setup()
                site=_aiohttp_web.TCPSite(runner,"0.0.0.0",TRENDSPIDER_PORT)
                await site.start()
                app.bot_data["trendspider_runner"]=runner
                app.bot_data["tasks"].append(asyncio.create_task(_trendspider_worker(app)))
                log.info("TrendSpider receiver listening on port %s",TRENDSPIDER_PORT)
            except Exception:
                log.exception("TrendSpider receiver failed to start; Telegram bot will continue")
                if runner:
                    try: await runner.cleanup()
                    except Exception: pass
                _trendspider_queue=None
    app.bot_data["tasks"] += [
        asyncio.create_task(autopost_loop(app)),asyncio.create_task(tracker_loop(app)),
        asyncio.create_task(free_mirror_loop(app)),
        asyncio.create_task(predict_loop(app)),asyncio.create_task(market_summary_loop(app)),
        *([asyncio.create_task(short_free_loop(app))] if SHORT_FREE_LOOP else []),asyncio.create_task(alpha_summary_loop(app)),
        asyncio.create_task(bottoms_auto_loop(app)),
        asyncio.create_task(coin_watch_loop(app)),
        asyncio.create_task(golden_loop(app)),asyncio.create_task(promo_loop(app)),
        asyncio.create_task(whale_hunter_loop(app)),
        asyncio.create_task(weekly_report_loop(app)),asyncio.create_task(trial_notice_loop(app)),
        asyncio.create_task(morning_brief_loop(app)),
        asyncio.create_task(shadow_loop(app))]
    log.info("version %s",BOT_VERSION)
    log.info("Ryma SYS Long/Short | max_open=%d | golden=%ds | engine=%s/%s | multi=%s | points=%d→VIP%d | ATR stop + trailing",
             MAX_OPEN,CYCLE_GOLDEN,RYMA_AI_PROVIDER,RYMA_AI_MODEL,is_multi_exchange(),
             VIP_THRESHOLD,VIP_REWARD_DAYS)

async def post_shutdown(app):
    for t in app.bot_data.get("tasks",[]): t.cancel()
    runner=app.bot_data.get("trendspider_runner")
    if runner:
        try: await runner.cleanup()
        except Exception: log.exception("TrendSpider HTTP shutdown")
    try: store.flush()
    except Exception as _ex: log.debug('ignored: %s', _ex)

def main():
    if not BOT_TOKEN: raise SystemExit("BOT_TOKEN not set")
    store.start_flusher()
    app=(ApplicationBuilder().token(BOT_TOKEN).post_init(post_init).post_shutdown(post_shutdown).build())
    handlers=[
        ("version",cmd_version),("start",cmd_start),("help",cmd_help),("myid",cmd_myid),("vip",cmd_vip),
        ("menu",cmd_menu),("daily",cmd_daily),("cross",cmd_cross),("predict",cmd_predict),
        ("forcepost",cmd_forcepost),("clearsignals",cmd_clearsignals),("diag",cmd_diag),("source",cmd_source),
        ("smartcleanup",cmd_smartcleanup),("debug",cmd_debug),("health",cmd_health),("regime",cmd_regime),("smartmoney",cmd_smartmoney),("active",cmd_active),
        ("post",cmd_post),("bt",cmd_bt),("bt2h",cmd_bt2h),("bt2hbatch",cmd_bt2hbatch),("mood",cmd_mood),("capbt",cmd_capbt),("backtest",cmd_bt),("btv10",cmd_bt),("btx",cmd_btx),("btcmp",cmd_btcmp),("perf",cmd_perf),("btopt",cmd_btopt),("v10set",cmd_v10set),("v10show",cmd_v10show),("bt50",cmd_bt50),
        ("scan",cmd_scan),("short",cmd_short),("delist",cmd_delist),("price",cmd_price),
        ("users",cmd_users),("testchannels",cmd_testchannels),("stats",cmd_stats),
        ("history",cmd_history),("dashboard",cmd_dashboard),
        ("addvip",cmd_addvip),("removevip",cmd_removevip),("viplist",cmd_viplist),
        ("whales",cmd_whales),("liquidity",cmd_liquidity),("futures",cmd_futures),
        ("explosions",cmd_explosions),("pump",cmd_pump),
        ("bottom",cmd_bottoms),("bottoms",cmd_bottoms),
        ("shortsradar",cmd_shorts_radar),("alpha",cmd_alpha),("why",cmd_why),
        ("golden",cmd_golden),("share",cmd_share),
        ("portfolio",cmd_portfolio),("alpha_v2",cmd_alpha_radar_v2),
        ("pinfreeinfo",cmd_pinfreeinfo),("pinvipinfo",cmd_pinvipinfo),("clearfree",cmd_clearfree),
        ("patterns",cmd_patterns),("neon",cmd_neon),
        ("points",cmd_points),("myref",cmd_myref),("addpoints",cmd_addpoints),("radar",cmd_radar),("spot",cmd_spot),("plan",cmd_plan),
        ("btdiag",cmd_btdiag),("exportdata",cmd_exportdata),("fear",cmd_fear),("market",cmd_market),("top",cmd_top),("tools",cmd_tools),("risk",cmd_riskcalc)]
    for name,fn in handlers: app.add_handler(CommandHandler(name,fn))
    app.add_handler(TypeHandler(Update,log_updates),group=-1)
    app.add_handler(CommandHandler("shadow", cmd_shadow))
    app.add_handler(CommandHandler("botinfo",cmd_botinfo))
    app.add_handler(CallbackQueryHandler(cb_handler))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND & filters.ChatType.PRIVATE,on_text))
    app.add_error_handler(on_error)
    # allowed_updates صريحة: تيليغرام يتذكر آخر قيمة، وأي نسخة قديمة طلبت message فقط تُسقط callback_query (الأزرار)
    app.run_polling(allowed_updates=Update.ALL_TYPES,drop_pending_updates=True)

if __name__ == "__main__":
    main()
