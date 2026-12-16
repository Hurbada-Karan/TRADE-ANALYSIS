import sys
import pandas as pd
import numpy as np
import yfinance as yf

print("==================================================", flush=True)
print("     ALGO TRADING SCRIPT STARTED SUCCESSFULLY     ", flush=True)
print("==================================================", flush=True)

ticker_symbol = "^NSEBANK"
index_name = "BANKNIFTY"

print(f"[1/4] Fetching market data for {index_name}...", flush=True)

try:
    # Download 5-day market data at 15-minute intervals
    data = yf.download(
        tickers=ticker_symbol, 
        period="5d", 
        interval="15m", 
        progress=False, 
        timeout=10
    )
    
    if isinstance(data.columns, pd.MultiIndex):
        data.columns = data.columns.get_level_values(0)

    print(f"[2/4] Downloaded {len(data)} rows of market data.", flush=True)

    if data.empty:
        print("[-] Warning: No data downloaded.", flush=True)
        sys.exit(0)

    # 1. Price Baseline (Intraday Typical Price Moving Baseline)
    data["Typical_Price"] = (data["High"] + data["Low"] + data["Close"]) / 3
    data["Baseline"] = data["Typical_Price"].rolling(window=20).mean()

    # 2. Moving Averages (Fast & Slow EMA)
    data["EMA_9"] = data["Close"].ewm(span=9, adjust=False).mean()
    data["EMA_21"] = data["Close"].ewm(span=21, adjust=False).mean()

    # Initialize Signal Columns
    data["Signal"] = "HOLD"
    data["Entry_Price"] = np.nan
    data["Stop_Loss"] = np.nan
    data["Target_Price"] = np.nan

    sl_points = 60.0       # Bank Nifty Stop Loss (points)
    target_points = 120.0  # Bank Nifty Target (points)

    # 3. Strategy Crossover Logic
    print("[3/4] Evaluating trading signals...", flush=True)
    for i in range(1, len(data)):
        close = data["Close"].iloc[i]
        baseline = data["Baseline"].iloc[i]
        ema9 = data["EMA_9"].iloc[i]
        ema21 = data["EMA_21"].iloc[i]
        prev_ema9 = data["EMA_9"].iloc[i - 1]
        prev_ema21 = data["EMA_21"].iloc[i - 1]

        # BUY CALL (CE): Price > Baseline and EMA 9 crosses above EMA 21
        if close > baseline and ema9 > ema21 and prev_ema9 <= prev_ema21:
            data.loc[data.index[i], "Signal"] = "BUY_CE"
            data.loc[data.index[i], "Entry_Price"] = round(close, 2)
            data.loc[data.index[i], "Stop_Loss"] = round(close - sl_points, 2)
            data.loc[data.index[i], "Target_Price"] = round(close + target_points, 2)

        # BUY PUT (PE): Price < Baseline and EMA 9 crosses below EMA 21
        elif close < baseline and ema9 < ema21 and prev_ema9 >= prev_ema21:
            data.loc[data.index[i], "Signal"] = "BUY_PE"
            data.loc[data.index[i], "Entry_Price"] = round(close, 2)
            data.loc[data.index[i], "Stop_Loss"] = round(close + sl_points, 2)
            data.loc[data.index[i], "Target_Price"] = round(close - target_points, 2)

    # Print Output
    print("\n--- LATEST MARKET CANDLES ---", flush=True)
    print(data[["Close", "Baseline", "EMA_9", "EMA_21"]].tail(5))

    signals = data[data["Signal"] != "HOLD"]
    if not signals.empty:
        print("\n--- GENERATED TRADING SIGNALS ---", flush=True)
        print(signals[["Close", "Signal", "Entry_Price", "Stop_Loss", "Target_Price"]].tail(10))
    else:
        print("\nNo BUY_CE or BUY_PE signal crossover occurred in this dataset.", flush=True)

except Exception as e:
    print(f"\n[ERROR] Script exception: {e}", flush=True)
import sys
import pandas as pd
import numpy as np
import yfinance as yf
import streamlit as st
import plotly.graph_objects as go
from plotly.subplots import make_subplots

# Page Configuration
st.set_page_config(
    page_title="Bank Nifty Algo Trading Dashboard",
    page_icon="📈",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Custom Styling
st.markdown("""
    <style>
    .main { padding: 1rem 2rem; }
    .stMetric { background-color: #1E222D; padding: 12px; border-radius: 8px; }
    </style>
""", unsafe_allow_allowed_html=True)


@st.cache_data(ttl=60)
def load_market_data(ticker="^NSEBANK", period="5d", interval="15m"):
    """Fetches and processes market data with caching."""
    data = yf.download(
        tickers=ticker, 
        period=period, 
        interval=interval, 
        progress=False, 
        timeout=10
    )
    
    if data.empty:
        return pd.DataFrame()
        
    if isinstance(data.columns, pd.MultiIndex):
        data.columns = data.columns.get_level_values(0)

    # 1. Price Baseline (Intraday Typical Price Moving Baseline)
    data["Typical_Price"] = (data["High"] + data["Low"] + data["Close"]) / 3
    data["Baseline"] = data["Typical_Price"].rolling(window=20).mean()

    # 2. Moving Averages (Fast & Slow EMA)
    data["EMA_9"] = data["Close"].ewm(span=9, adjust=False).mean()
    data["EMA_21"] = data["Close"].ewm(span=21, adjust=False).mean()

    # 3. Strategy Signals
    data["Signal"] = "HOLD"
    data["Entry_Price"] = np.nan
    data["Stop_Loss"] = np.nan
    data["Target_Price"] = np.nan

    sl_points = 60.0       # Bank Nifty Stop Loss (points)
    target_points = 120.0  # Bank Nifty Target (points)

    for i in range(1, len(data)):
        close = data["Close"].iloc[i]
        baseline = data["Baseline"].iloc[i]
        ema9 = data["EMA_9"].iloc[i]
        ema21 = data["EMA_21"].iloc[i]
        prev_ema9 = data["EMA_9"].iloc[i - 1]
        prev_ema21 = data["EMA_21"].iloc[i - 1]

        # BUY CALL (CE): Price > Baseline and EMA 9 crosses above EMA 21
        if close > baseline and ema9 > ema21 and prev_ema9 <= prev_ema21:
            data.loc[data.index[i], "Signal"] = "BUY_CE"
            data.loc[data.index[i], "Entry_Price"] = round(close, 2)
            data.loc[data.index[i], "Stop_Loss"] = round(close - sl_points, 2)
            data.loc[data.index[i], "Target_Price"] = round(close + target_points, 2)

        # BUY PUT (PE): Price < Baseline and EMA 9 crosses below EMA 21
        elif close < baseline and ema9 < ema21 and prev_ema9 >= prev_ema21:
            data.loc[data.index[i], "Signal"] = "BUY_PE"
            data.loc[data.index[i], "Entry_Price"] = round(close, 2)
            data.loc[data.index[i], "Stop_Loss"] = round(close + sl_points, 2)
            data.loc[data.index[i], "Target_Price"] = round(close - target_points, 2)

    return data


# --- SIDEBAR CONTROLS ---
st.sidebar.title("⚙️ Strategy Parameters")
symbol = st.sidebar.text_input("Index Symbol", value="^NSEBANK")
timeframe = st.sidebar.selectbox("Interval", ["5m", "15m", "60m"], index=1)
period_range = st.sidebar.selectbox("Data Range", ["1d", "5d", "1mo"], index=1)

if st.sidebar.button("🔄 Refresh Data"):
    st.cache_data.clear()
    st.rerun()

# --- MAIN DASHBOARD HEADER ---
st.title("📊 Bank Nifty Algorithmic Trading Terminal")
st.caption("Strategy: Baseline Filtered EMA Crossover (9 EMA / 21 EMA / 20 Baseline)")

# Load Data
with st.spinner("Fetching real-time market data..."):
    df = load_market_data(ticker=symbol, period=period_range, interval=timeframe)

if df.empty:
    st.error("Failed to retrieve market data. Please check symbol or connectivity.")
    st.stop()

# --- TOP METRICS ROW ---
latest_row = df.iloc[-1]
prev_row = df.iloc[-2]
price_change = latest_row["Close"] - prev_row["Close"]
pct_change = (price_change / prev_row["Close"]) * 100

col1, col2, col3, col4 = st.columns(4)
col1.metric("BANK NIFTY LTP", f"₹{latest_row['Close']:,.2f}", f"{price_change:+.2f} ({pct_change:+.2f}%)")
col2.metric("20 Baseline", f"₹{latest_row['Baseline']:,.2f}")
col3.metric("9 EMA", f"₹{latest_row['EMA_9']:,.2f}")
col4.metric("21 EMA", f"₹{latest_row['EMA_21']:,.2f}")

st.divider()

# --- INTERACTIVE CANDLESTICK CHART ---
st.subheader("📈 Technical Chart & Signal Markers")

fig = make_subplots(rows=1, cols=1, shared_xaxes=True)

# Candlestick chart
fig.add_trace(go.Candlestick(
    x=df.index,
    open=df['Open'],
    high=df['High'],
    low=df['Low'],
    close=df['Close'],
    name="Price"
))

# Indicator Overlays
fig.add_trace(go.Scatter(x=df.index, y=df['Baseline'], mode='lines', name='Baseline (20)', line=dict(color='orange', width=1.5)))
fig.add_trace(go.Scatter(x=df.index, y=df['EMA_9'], mode='lines', name='EMA 9', line=dict(color='cyan', width=1.5)))
fig.add_trace(go.Scatter(x=df.index, y=df['EMA_21'], mode='lines', name='EMA 21', line=dict(color='magenta', width=1.5)))

# Add Signal Markers on Chart
buy_ce_df = df[df["Signal"] == "BUY_CE"]
buy_pe_df = df[df["Signal"] == "BUY_PE"]

if not buy_ce_df.empty:
    fig.add_trace(go.Scatter(
        x=buy_ce_df.index,
        y=buy_ce_df['Low'] * 0.999,
        mode='markers',
        name='BUY CE Signal',
        marker=dict(symbol='triangle-up', size=14, color='green')
    ))

if not buy_pe_df.empty:
    fig.add_trace(go.Scatter(
        x=buy_pe_df.index,
        y=buy_pe_df['High'] * 1.001,
        mode='markers',
        name='BUY PE Signal',
        marker=dict(symbol='triangle-down', size=14, color='red')
    ))

fig.update_layout(
    template="plotly_dark",
    xaxis_rangeslider_visible=False,
    height=550,
    margin=dict(l=10, r=10, t=30, b=10)
)

st.plotly_chart(fig, use_container_width=True)

# --- SIGNALS & MARKET DATA TABS ---
tab1, tab2 = st.tabs(["🎯 Strategy Signals", "📑 Recent Market Candles"])

with tab1:
    signals_df = df[df["Signal"] != "HOLD"]
    if not signals_df.empty:
        display_signals = signals_df[["Close", "Signal", "Entry_Price", "Stop_Loss", "Target_Price"]].copy()
        display_signals.index = display_signals.index.strftime('%Y-%m-%d %H:%M')
        
        st.dataframe(
            display_signals.style.map(
                lambda val: 'color: #00FF00; font-weight: bold;' if val == 'BUY_CE' else ('color: #FF4B4B; font-weight: bold;' if val == 'BUY_PE' else ''),
                subset=['Signal']
            ),
            use_container_width=True
        )
    else:
        st.info("No BUY_CE or BUY_PE signal crossover occurred in this dataset window.")

with tab2:
    recent_df = df[["Close", "Baseline", "EMA_9", "EMA_21", "Signal"]].tail(10).copy()
    recent_df.index = recent_df.index.strftime('%Y-%m-%d %H:%M')
    st.dataframe(recent_df, use_container_width=True)
print("==================================================", flush=True)
print("             EXECUTION COMPLETE                  ", flush=True)
print("==================================================", flush=True)