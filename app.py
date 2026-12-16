"""
Bank Nifty Trade Assistant v4
Run:  streamlit run banknifty_assistant_v4.py
Install: pip install streamlit yfinance pandas numpy plotly streamlit-autorefresh

New in v4: Opening Range Breakout mode, max 1 trade/day, long history on 60m (up to 700 days)
with correct 1H-trend filter, go-live checklist. Defaults to 60m / max days so tests have
enough trades to mean something.
Educational tool, not financial advice. Backtests are estimates, not guarantees.
"""
import html
import numpy as np
import pandas as pd
import yfinance as yf
import streamlit as st
import plotly.graph_objects as go
from plotly.subplots import make_subplots

try:
    from streamlit_autorefresh import st_autorefresh
except ImportError:
    st_autorefresh = None

IST = "Asia/Kolkata"
MINS = {"5m": 5, "15m": 15, "60m": 60}
MAX_DAYS = {"5m": 59, "15m": 59, "60m": 700}

st.set_page_config(page_title="Bank Nifty Trade Assistant", page_icon="🎯",
                   layout="wide", initial_sidebar_state="expanded")

st.markdown("""
<style>
div[data-testid="stMetric"]{background:#1E222D;padding:12px;border-radius:10px;border:1px solid #363C4E}
div[data-testid="stMetricLabel"] *{color:#9AA0B4 !important;font-weight:600;font-size:0.85rem !important}
div[data-testid="stMetricValue"] *{color:#FFF !important;font-weight:bold;font-size:1.25rem !important}
.card-ce{background:#0E3A2F;border:2px solid #00FF00;padding:16px;border-radius:12px;color:#fff;margin-bottom:14px}
.card-pe{background:#3A0E14;border:2px solid #FF3B30;padding:16px;border-radius:12px;color:#fff;margin-bottom:14px}
.tbl-wrap{width:100%;overflow-x:auto;margin-top:8px}
.tbl{width:100%;border-collapse:collapse;font-family:monospace;font-size:13px;background:#1E222D;color:#E0E0E0}
.tbl th{background:#2B2E3A;color:#00E5FF;text-align:left;padding:10px}
.tbl td{padding:8px 10px;border-bottom:1px solid #2B2E3A;white-space:nowrap}
.pos{color:#00FF00 !important;font-weight:bold}.neg{color:#FF3B30 !important;font-weight:bold}
</style>
""", unsafe_allow_html=True)


# ------------------------------------------------------------------ data
def _clean(d: pd.DataFrame) -> pd.DataFrame:
    if isinstance(d.columns, pd.MultiIndex):
        d.columns = d.columns.get_level_values(0)
    d = d.loc[:, ~d.columns.duplicated()]
    idx = d.index
    d.index = idx.tz_localize("UTC").tz_convert(IST) if idx.tz is None else idx.tz_convert(IST)
    return d.dropna(subset=["Open", "High", "Low", "Close"])


@st.cache_data(ttl=30, show_spinner=False)
def fetch(ticker: str, days: int, interval: str) -> pd.DataFrame:
    try:
        end = pd.Timestamp.now(tz=IST)
        start = end - pd.Timedelta(days=days)
        d = yf.download(tickers=ticker, start=start.strftime("%Y-%m-%d"),
                        end=(end + pd.Timedelta(days=1)).strftime("%Y-%m-%d"),
                        interval=interval, progress=False, timeout=30)
        return _clean(d) if not d.empty else pd.DataFrame()
    except Exception:
        return pd.DataFrame()


def macro_series(ticker: str, index: pd.DatetimeIndex, days: int) -> pd.Series:
    """1H trend (+1/-1) from COMPLETED hourly candles only -> no look-ahead."""
    h = fetch(ticker, min(days + 30, 700), "60m")
    if h.empty:
        return pd.Series(0, index=index)
    ema = h["Close"].ewm(span=50, adjust=False).mean()
    trend = pd.Series(np.where(h["Close"] > ema, 1, -1), index=h.index).shift(1)
    return trend.reindex(index, method="ffill").fillna(0)


# ------------------------------------------------------------------ indicators
def wilder(s: pd.Series, n: int) -> pd.Series:
    return s.ewm(alpha=1 / n, adjust=False).mean()


def add_indicators(df: pd.DataFrame) -> pd.DataFrame:
    h, l, c = df["High"], df["Low"], df["Close"]
    df["Baseline"] = ((h + l + c) / 3).rolling(20).mean()
    df["EMA_9"] = c.ewm(span=9, adjust=False).mean()
    df["EMA_21"] = c.ewm(span=21, adjust=False).mean()

    delta = c.diff()
    rs = wilder(delta.clip(lower=0), 14) / wilder(-delta.clip(upper=0), 14)
    df["RSI"] = (100 - 100 / (1 + rs)).replace([np.inf, -np.inf], np.nan).fillna(50)

    tr = pd.concat([h - l, (h - c.shift()).abs(), (l - c.shift()).abs()], axis=1).max(axis=1)
    atr = wilder(tr, 14)
    up, dn = h.diff(), -l.diff()
    pdm = pd.Series(np.where((up > dn) & (up > 0), up, 0.0), index=df.index)
    mdm = pd.Series(np.where((dn > up) & (dn > 0), dn, 0.0), index=df.index)
    pdi, mdi = 100 * wilder(pdm, 14) / atr, 100 * wilder(mdm, 14) / atr
    dx = 100 * (pdi - mdi).abs() / (pdi + mdi)
    df["ATR"] = atr
    df["ADX"] = wilder(dx.fillna(0), 14)
    return df


def add_signals(df, mode, adx_min, cooldown, use_macro, window, orb_min=15, one_per_day=True):
    c, o, h, l = df["Close"], df["Open"], df["High"], df["Low"]
    e9, e21, base, rsi = df["EMA_9"], df["EMA_21"], df["Baseline"], df["RSI"]
    dates = df.index.date

    if mode == "Opening Range Breakout":
        mod = pd.Series(df.index.hour * 60 + df.index.minute, index=df.index)
        in_or = mod < 555 + orb_min  # session opens 09:15
        key = pd.Series(dates, index=df.index)
        orh = h.where(in_or).groupby(key).transform("max")
        orl = l.where(in_or).groupby(key).transform("min")
        after = ~in_or
        ce = after & (c > orh) & (c.shift() <= orh) & (c > e21)
        pe = after & (c < orl) & (c.shift() >= orl) & (c < e21)
    elif mode == "Pullback (recommended)":
        ce = (e9 > e21) & (c > base) & (l <= e21) & (c > e9) & (c > o) & rsi.between(50, 70)
        pe = (e9 < e21) & (c < base) & (h >= e21) & (c < e9) & (c < o) & rsi.between(30, 50)
    else:  # EMA crossover
        ce = (e9 > e21) & (e9.shift() <= e21.shift()) & (c > base) & (rsi > 50)
        pe = (e9 < e21) & (e9.shift() >= e21.shift()) & (c < base) & (rsi < 50)

    m = pd.Series(df.index.hour * 60 + df.index.minute, index=df.index)
    ok = (df["ADX"] >= adx_min) & (m >= window[0]) & (m <= window[1])
    if use_macro:
        ce &= df["Macro"] >= 0
        pe &= df["Macro"] <= 0

    sig = np.where(ce & ok, "BUY_CE", np.where(pe & ok, "BUY_PE", "HOLD")).astype(object)
    last, seen = -10**9, set()
    for i in range(len(sig)):  # cooldown + optional max 1 trade/day
        if sig[i] != "HOLD":
            if i - last < cooldown or (one_per_day and dates[i] in seen):
                sig[i] = "HOLD"
            else:
                last = i
                seen.add(dates[i])
    df["Signal"] = sig
    return df


# ------------------------------------------------------------------ simulator
def simulate(df, mins, capital, sl_mult, rr, prem_pct, cost_pts, be_r=0.0, trail_r=0.0, delta=0.5):
    """Entry next-candle open. SL checked before target. Optional breakeven / trailing stop.
    be_r: move stop to entry once price moved +be_r * risk (0 = off).
    trail_r: trail stop trail_r * risk behind best price (0 = off; starts after be_r if set)."""
    n = len(df)
    o, h, l, c = (df[k].values for k in ("Open", "High", "Low", "Close"))
    atr = df["ATR"].values
    day_end = pd.Series(np.arange(n), index=df.index).groupby(df.index.date).transform("max").values
    rows = []
    for i in np.flatnonzero(df["Signal"].values != "HOLD"):
        if i + 1 >= n or day_end[i] <= i:
            continue
        side = df["Signal"].iat[i]
        long = side == "BUY_CE"
        entry, risk = o[i + 1], atr[i] * sl_mult
        sl0 = entry - risk if long else entry + risk
        sl = sl0
        tp = entry + risk * rr if long else entry - risk * rr
        best, moved = entry, False

        outcome, exit_px, closed = None, c[day_end[i]], True
        for j in range(i + 1, day_end[i] + 1):
            hit_sl = l[j] <= sl if long else h[j] >= sl
            hit_tp = h[j] >= tp if long else l[j] <= tp
            if hit_sl:  # conservative: stop first
                outcome = "TRAIL/BE EXIT 🔒" if moved else "STOP LOSS ❌"
                exit_px = sl
                break
            if hit_tp:
                outcome, exit_px = "TARGET HIT 🎯", tp
                break
            best = max(best, h[j]) if long else min(best, l[j])
            fav = (best - entry) if long else (entry - best)
            if be_r > 0 and fav >= be_r * risk:
                new = entry
                if (long and new > sl) or (not long and new < sl):
                    sl, moved = new, True
            if trail_r > 0 and (be_r == 0 or fav >= be_r * risk):
                new = best - trail_r * risk if long else best + trail_r * risk
                if (long and new > sl) or (not long and new < sl):
                    sl, moved = new, True
        if outcome is None:
            end_min = df.index[day_end[i]].hour * 60 + df.index[day_end[i]].minute
            if end_min >= 915 or end_min + mins >= 930:
                outcome = "EOD EXIT"
            else:
                outcome, exit_px, closed = "OPEN", c[-1], False

        pts = (exit_px - entry) * (1 if long else -1)
        premium = entry * prem_pct / 100
        ret = max((pts * delta - cost_pts) / premium * 100, -100)
        rows.append(dict(time=df.index[i + 1], side=side, entry=entry, sl=sl0, tp=tp,
                         exit=exit_px, outcome=outcome, pts=pts, r=pts / risk,
                         ret=ret, pnl=capital * ret / 100, closed=closed))
    return pd.DataFrame(rows)


def quick(t: pd.DataFrame) -> dict:
    if t is None or t.empty:
        return dict(n=0, exp=np.nan, pf=np.nan, win=np.nan, pnl=0.0)
    g, ls = t.loc[t["pnl"] > 0, "pnl"].sum(), -t.loc[t["pnl"] <= 0, "pnl"].sum()
    return dict(n=len(t), exp=t["r"].mean(), pf=(g / ls) if ls > 0 else 99.0,
                win=(t["pnl"] > 0).mean() * 100, pnl=t["pnl"].sum())


def stats(t: pd.DataFrame) -> dict:
    t = t[t["closed"]]
    if t.empty:
        return {}
    q = quick(t)
    cum = t["pnl"].cumsum()
    return dict(n=q["n"], win=q["win"], pf=q["pf"], exp=q["exp"], total=q["pnl"],
                dd=(cum - cum.cummax()).min())


def run_sweep(df, mins, mode, use_macro, window, be_r, trail_r, prem_pct, cost_pts,
              capital, split, adx_l, cd_l, sl_l, rr_l, progress=None,
              orb_min=15, one_per_day=True):
    rows, total, done = [], len(adx_l) * len(cd_l), 0
    for adx in adx_l:
        for cd in cd_l:
            d = add_signals(df.copy(), mode, adx, cd, use_macro, window, orb_min, one_per_day)
            done += 1
            if progress:
                progress.progress(done / total)
            if (d["Signal"] == "HOLD").all():
                continue
            for sl in sl_l:
                for rr_ in rr_l:
                    t = simulate(d, mins, capital, sl, rr_, prem_pct, cost_pts, be_r, trail_r)
                    if t.empty:
                        continue
                    t = t[t["closed"]]
                    a, b = quick(t[t["time"] < split]), quick(t[t["time"] >= split])
                    rows.append({"ADX": adx, "Cooldown": cd, "ATR×": sl, "R:R": rr_,
                                 "IS trades": a["n"], "IS exp (R)": a["exp"], "IS PF": a["pf"],
                                 "OOS trades": b["n"], "OOS exp (R)": b["exp"],
                                 "OOS PF": b["pf"], "OOS P&L ₹": b["pnl"]})
    return pd.DataFrame(rows)


def cls(v):
    return "pos" if v > 0 else "neg" if v < 0 else ""


def render_table(t: pd.DataFrame):
    if t.empty:
        st.info("No trades in this window.")
        return
    head = ["Entry Time", "Signal", "Entry", "SL", "Target", "Exit", "Outcome",
            "Points", "R", "Return %", "P&L (₹)"]
    out = ['<div class="tbl-wrap"><table class="tbl"><thead><tr>']
    out += [f"<th>{x}</th>" for x in head] + ["</tr></thead><tbody>"]
    for r in t.iloc[::-1].itertuples():
        cells = [
            (r.time.strftime("%d-%b %H:%M"), ""),
            (r.side, "pos" if r.side == "BUY_CE" else "neg"),
            (f"{r.entry:,.1f}", ""), (f"{r.sl:,.1f}", ""), (f"{r.tp:,.1f}", ""),
            (f"{r.exit:,.1f}", ""), (r.outcome, cls(r.pts)),
            (f"{r.pts:+.1f}", cls(r.pts)), (f"{r.r:+.2f}", cls(r.r)),
            (f"{r.ret:+.1f}%", cls(r.ret)), (f"₹{r.pnl:+,.0f}", cls(r.pnl)),
        ]
        out.append("<tr>" + "".join(
            f'<td class="{k}">{html.escape(str(v))}</td>' for v, k in cells) + "</tr>")
    out.append("</tbody></table></div>")
    st.markdown("".join(out), unsafe_allow_html=True)


# ------------------------------------------------------------------ sidebar
st.sidebar.title("⚙️ Settings")
symbol = st.sidebar.text_input("Index Symbol", "^NSEBANK")
interval = st.sidebar.selectbox("Candle Interval", list(MINS), index=2)
days = st.sidebar.slider("Backtest days", 5, MAX_DAYS[interval], MAX_DAYS[interval])
mode = st.sidebar.selectbox("Entry logic", ["Opening Range Breakout", "Pullback (recommended)",
                                            "EMA Crossover"])
orb_min = st.sidebar.selectbox("Opening range length (min, ORB only)", [15, 30, 45, 60], index=0)
one_per_day = st.sidebar.checkbox("Max 1 trade per day", True)

st.sidebar.subheader("Filters")
adx_min = st.sidebar.slider("Min ADX", 10, 40, 22)
use_macro = st.sidebar.checkbox("Use 1H trend filter", True)
cooldown = st.sidebar.slider("Cooldown (candles between signals)", 1, 20, 4)
t_from, t_to = st.sidebar.select_slider(
    "Trade window (IST)", options=[f"{m // 60:02d}:{m % 60:02d}" for m in range(555, 931, 15)],
    value=("09:30", "13:30"))
window = tuple(int(x[:2]) * 60 + int(x[3:]) for x in (t_from, t_to))

st.sidebar.subheader("Risk & Simulator")
sl_mult = st.sidebar.slider("Stop = ATR ×", 0.5, 4.0, 1.25, 0.05)
rr = st.sidebar.slider("Reward : Risk", 0.5, 4.0, 1.5, 0.25)
be_r = st.sidebar.slider("Move stop to breakeven at +R (0 = off)", 0.0, 2.0, 0.0, 0.25)
trail_r = st.sidebar.slider("Trail stop distance in R (0 = off)", 0.0, 2.0, 0.0, 0.25)
capital = st.sidebar.number_input("Capital per trade (₹)", value=5000, step=1000)
prem_pct = st.sidebar.number_input("ATM premium % of spot (estimate)", value=0.6, step=0.1)
cost_pts = st.sidebar.number_input("Cost per trade (premium pts: slippage+fees)", value=3.0, step=0.5)

if st.sidebar.button("🔄 Refresh"):
    st.cache_data.clear()
    st.rerun()

if st_autorefresh:
    cnt = st_autorefresh(interval=30000, key="auto_refresh")
    st.sidebar.caption(f"Auto-refresh 30s · cycle #{cnt}")

# ------------------------------------------------------------------ pipeline
raw = fetch(symbol, days, interval)
if raw.empty:
    st.error("Market feed offline or invalid symbol.")
    st.stop()

live_price = float(raw["Close"].iloc[-1])
now = pd.Timestamp.now(tz=IST)
end = raw.index + pd.Timedelta(minutes=MINS[interval])
sess_close = raw.index.normalize() + pd.Timedelta(hours=15, minutes=30)
end = end.where(end <= sess_close, sess_close)
df = raw[end <= now].copy()  # drop still-forming candle -> no repainting
if len(df) < 60:
    st.warning("Not enough closed candles yet.")
    st.stop()

df = add_indicators(df)
df["Macro"] = macro_series(symbol, df.index, days)
df = add_signals(df, mode, adx_min, cooldown, use_macro, window, orb_min, one_per_day)
trades = simulate(df, MINS[interval], capital, sl_mult, rr, prem_pct, cost_pts, be_r, trail_r)

last = df.iloc[-1]
atm = int(round(live_price / 100) * 100)
macro_txt = {1: "BULLISH", -1: "BEARISH", 0: "NEUTRAL"}[int(last["Macro"])]

# ------------------------------------------------------------------ header
st.title("🎯 Bank Nifty Trade Assistant")
st.caption("Closed-candle signals · ATR risk · intraday-only simulation · educational use only")
c1, c2, c3, c4, c5 = st.columns(5)
c1.metric("Spot (live)", f"₹{live_price:,.0f}")
c2.metric("ATM Strike", f"{atm}")
c3.metric("ADX", f"{last['ADX']:.1f}")
c4.metric("1H Trend", macro_txt)
c5.metric("ATR", f"{last['ATR']:.1f} pts")
st.divider()

# ------------------------------------------------------------------ live ticket
st.subheader("⚡ Live Order Ticket")
sig = last["Signal"]
if sig != "HOLD":
    long = sig == "BUY_CE"
    risk = last["ATR"] * sl_mult
    sl_p = live_price - risk if long else live_price + risk
    tp_p = live_price + risk * rr if long else live_price - risk * rr
    st.markdown(f'<div class="card-{"ce" if long else "pe"}"><h3>'
                f'{"🚀 BUY CALL (CE)" if long else "🔻 BUY PUT (PE)"} — signal on last closed candle'
                f'</h3><p>Entry ≈ next candle open. Passed ADX, RSI, trend and time filters.</p></div>',
                unsafe_allow_html=True)
    k1, k2, k3, k4 = st.columns(4)
    for col, lab, val in ((k1, "Contract", f"BANKNIFTY {atm} {'CE' if long else 'PE'}"),
                          (k2, "Spot Entry (approx)", f"₹{live_price:,.2f}"),
                          (k3, f"Spot Stop ({risk:.0f} pts)", f"₹{sl_p:,.2f}"),
                          (k4, f"Spot Target ({risk * rr:.0f} pts)", f"₹{tp_p:,.2f}")):
        col.write(f"**{lab}:**")
        col.code(val, language="text")
else:
    prev = df[df["Signal"] != "HOLD"]
    extra = f" Last signal: {prev['Signal'].iloc[-1]} at {prev.index[-1]:%d-%b %H:%M}." if len(prev) else ""
    st.info(f"⌛ No active signal. RSI {last['RSI']:.1f} | ADX {last['ADX']:.1f}.{extra}")
st.divider()

# ------------------------------------------------------------------ tabs
tab1, tab2, tab3 = st.tabs(["📈 Chart", "📊 Backtest & Trades", "🧪 Parameter Sweep"])

with tab1:
    show = df.tail(300)
    fig = make_subplots(rows=3, cols=1, shared_xaxes=True, row_heights=[0.6, 0.2, 0.2],
                        vertical_spacing=0.03)
    fig.add_trace(go.Candlestick(x=show.index, open=show["Open"], high=show["High"],
                                 low=show["Low"], close=show["Close"], name="Bank Nifty"), 1, 1)
    for col, color in (("Baseline", "#FF9900"), ("EMA_9", "#00E5FF"), ("EMA_21", "#E040FB")):
        fig.add_trace(go.Scatter(x=show.index, y=show[col], name=col,
                                 line=dict(color=color, width=1.3)), 1, 1)
    ce_s, pe_s = show[show["Signal"] == "BUY_CE"], show[show["Signal"] == "BUY_PE"]
    fig.add_trace(go.Scatter(x=ce_s.index, y=ce_s["Low"] * 0.999, mode="markers", name="BUY_CE",
                             marker=dict(symbol="triangle-up", size=12, color="#00FF00")), 1, 1)
    fig.add_trace(go.Scatter(x=pe_s.index, y=pe_s["High"] * 1.001, mode="markers", name="BUY_PE",
                             marker=dict(symbol="triangle-down", size=12, color="#FF3B30")), 1, 1)
    fig.add_trace(go.Scatter(x=show.index, y=show["ADX"], name="ADX",
                             line=dict(color="#FFFF00", width=1.3)), 2, 1)
    fig.add_hline(y=adx_min, line_dash="dash", line_color="red", row=2, col=1)
    fig.add_trace(go.Scatter(x=show.index, y=show["RSI"], name="RSI",
                             line=dict(color="#7CFC00", width=1.3)), 3, 1)
    for y in (30, 50, 70):
        fig.add_hline(y=y, line_dash="dot", line_color="gray", row=3, col=1)
    fig.update_xaxes(rangebreaks=[dict(bounds=["sat", "mon"]),
                                  dict(bounds=[15.5, 9.25], pattern="hour")])
    fig.update_layout(xaxis_rangeslider_visible=False, height=700,
                      margin=dict(l=10, r=10, t=20, b=10), legend=dict(orientation="h"))
    st.plotly_chart(fig, use_container_width=True)

with tab2:
    s = stats(trades) if not trades.empty else {}
    if s:
        m1, m2, m3, m4, m5, m6 = st.columns(6)
        m1.metric("Closed trades", s["n"])
        m2.metric("Win rate", f"{s['win']:.1f}%")
        m3.metric("Profit factor", f"{s['pf']:.2f}")
        m4.metric("Expectancy", f"{s['exp']:+.2f} R")
        m5.metric("Total P&L", f"₹{s['total']:+,.0f}")
        m6.metric("Max drawdown", f"₹{s['dd']:,.0f}")
        if s["n"] < 30:
            st.warning("Fewer than 30 trades: results are statistically weak. Increase backtest days.")
        elif s["exp"] <= 0:
            st.error("Negative expectancy with these settings: do NOT trade this live.")
        st.line_chart(trades[trades["closed"]]["pnl"].cumsum().reset_index(drop=True), height=180)
        ct = trades[trades["closed"]]
        sp = df.index[int(len(df) * 0.7)]
        oos = quick(ct[ct["time"] >= sp])
        checks = [
            (s["n"] >= 100, "100+ closed trades"),
            (s["exp"] > 0.10, "expectancy above +0.10 R"),
            (s["pf"] > 1.2, "profit factor above 1.2"),
            (oos["n"] >= 20 and oos["exp"] > 0 and oos["pf"] > 1,
             "positive on the unseen last 30% (20+ trades)"),
        ]
        st.markdown("**Go-live checklist** (all four must pass before even paper trading seriously)")
        for ok_, label in checks:
            st.write(("✅ " if ok_ else "❌ ") + label)
    render_table(trades)
    st.caption("Entries at next candle open · stop checked before target in the same candle · "
               "all trades squared off by session end · option P&L is an estimate "
               "(delta 0.5, no theta) — real fills will differ.")

with tab3:
    st.markdown("Tests many settings on the **first 70%** of the data (in-sample, IS) and then checks "
                "them on the **last 30%** (out-of-sample, OOS) that the ranking never saw. "
                "Trust only settings that are positive on **both**.")
    sc1, sc2, sc3, sc4 = st.columns(4)
    adx_l = sc1.multiselect("ADX values", [15, 18, 20, 22, 25, 28, 30, 35], [18, 22, 25, 30])
    cd_l = sc2.multiselect("Cooldowns", [2, 3, 4, 6, 8, 10], [3, 6])
    sl_l = sc3.multiselect("ATR× stops", [0.75, 1.0, 1.25, 1.5, 2.0, 2.5], [1.0, 1.5, 2.0])
    rr_l = sc4.multiselect("Reward : Risk", [0.75, 1.0, 1.5, 2.0, 3.0], [1.0, 1.5, 2.0])
    min_is = st.slider("Minimum in-sample trades to count a result", 5, 40, 10)
    split = df.index[int(len(df) * 0.7)]
    st.caption(f"In-sample: up to {split:%d-%b %H:%M} · Out-of-sample: after. "
               f"Uses the current entry logic, trade window, trend filter, breakeven/trail and cost settings.")

    if st.button("▶ Run sweep"):
        if not (adx_l and cd_l and sl_l and rr_l):
            st.warning("Pick at least one value in each list.")
        else:
            bar = st.progress(0.0)
            st.session_state["sweep"] = run_sweep(
                df, MINS[interval], mode, use_macro, window, be_r, trail_r, prem_pct, cost_pts,
                capital, split, adx_l, cd_l, sl_l, rr_l, bar, orb_min, one_per_day)
            bar.empty()

    res = st.session_state.get("sweep")
    if res is not None:
        if res.empty:
            st.info("No combination produced trades. Loosen the filters (lower ADX, longer window).")
        else:
            res = res[res["IS trades"] >= min_is].copy()
            res["Robust"] = ((res["IS exp (R)"] > 0) & (res["OOS exp (R)"] > 0)
                             & (res["OOS trades"] >= 5) & (res["OOS PF"] > 1))
            res = res.sort_values(["Robust", "IS exp (R)"], ascending=False).reset_index(drop=True)
            if res.empty:
                st.info("Nothing meets the minimum in-sample trades. Lower the minimum or add days.")
            else:
                nrob = int(res["Robust"].sum())
                if nrob:
                    st.success(f"{nrob} setting(s) positive in BOTH periods. Still paper trade first; "
                               "a few weeks of data can be a lucky streak.")
                else:
                    st.error("No setting is positive in both periods. That is a valid result: "
                             "the strategy has no reliable edge here. Don't force it.")
                st.dataframe(res.style.format({
                    "IS exp (R)": "{:+.2f}", "IS PF": "{:.2f}", "OOS exp (R)": "{:+.2f}",
                    "OOS PF": "{:.2f}", "OOS P&L ₹": "{:+,.0f}"}), use_container_width=True, height=420)