<div align="center">

# Bank Nifty Trade Assistant

**A Streamlit dashboard that turns live Bank Nifty candles into rule-based CE/PE signals, backtests them with realistic intraday rules, and checks whether a setting holds up on data it has never seen.**

![Python](https://img.shields.io/badge/Python-3.9+-3776AB?logo=python&logoColor=white)
![Streamlit](https://img.shields.io/badge/Streamlit-FF4B4B?logo=streamlit&logoColor=white)
![Pandas](https://img.shields.io/badge/Pandas-150458?logo=pandas&logoColor=white)
![NumPy](https://img.shields.io/badge/NumPy-013243?logo=numpy&logoColor=white)
![Plotly](https://img.shields.io/badge/Plotly-3F4F75?logo=plotly&logoColor=white)

</div>

> **Educational tool, not financial advice.** Signals and backtests are estimates and do not guarantee future results. Options trading carries a high risk of loss.

---

## What it does

The app pulls Bank Nifty (`^NSEBANK`) data from Yahoo Finance, calculates indicators from scratch, and generates **BUY_CE** (call) and **BUY_PE** (put) signals on **closed candles only**. It then simulates every signal with ATR-based stops and targets, reports the statistics that matter (expectancy, profit factor, drawdown), and includes a parameter sweep that separates settings that genuinely work from lucky ones.

## Features

- **Three entry strategies:** Opening Range Breakout, Pullback, and EMA Crossover.
- **Live order ticket:** when the last closed candle fires, shows the ATM contract, entry, ATR-based stop and target.
- **Interactive chart:** candlesticks with Baseline, EMA 9 and EMA 21, buy/sell markers, and ADX and RSI panels (Plotly).
- **Realistic backtester:** entry at the next candle's open, stop checked before target in the same candle, optional breakeven and trailing stop, and all trades squared off by session end.
- **Honest statistics:** win rate, profit factor, expectancy in R, total P&L, max drawdown and an equity curve.
- **Go-live checklist:** four pass/fail checks (trade count, expectancy, profit factor, out-of-sample result) before a setting deserves even paper trading.
- **Parameter sweep with out-of-sample testing:** ranks settings on the first 70% of the data and re-tests them on the unseen last 30%, flagging only the ones positive in both.
- **No look-ahead bias:** the still-forming candle is dropped, and the 1-hour trend filter uses completed hourly candles only.
- **Auto-refresh** every 30 seconds with a manual refresh button.

## Strategies

| Mode | Call (CE) | Put (PE) |
|---|---|---|
| **Opening Range Breakout** (default) | Close breaks above the opening-range high (range length 15, 30, 45 or 60 min from 09:15) and is above EMA 21 | Close breaks below the opening-range low and is below EMA 21 |
| **Pullback** | EMA 9 above EMA 21, price above Baseline, candle dips to EMA 21 then closes bullish above EMA 9, RSI 50–70 | Mirror image, RSI 30–50 |
| **EMA Crossover** | EMA 9 crosses above EMA 21, price above Baseline, RSI above 50 | EMA 9 crosses below EMA 21, price below Baseline, RSI below 50 |

**Filters applied on top:** minimum ADX, 1-hour trend filter (close vs EMA 50 on hourly candles), trade window in IST, cooldown between signals, and an optional maximum of one trade per day.

**Indicators (all coded by hand):** EMA 9 and 21, Baseline (20-period average of the typical price), RSI 14, ATR 14 and ADX 14 using Wilder smoothing.

## How it works

```mermaid
flowchart LR
    A[Yahoo Finance<br/>yfinance] --> B[Clean + IST timezone<br/>drop forming candle]
    B --> C[Indicators<br/>EMA, RSI, ATR, ADX]
    C --> D[Signals<br/>strategy + filters]
    D --> E[Simulator<br/>ATR stop, R:R, trail]
    E --> F[Stats + checklist]
    D --> G[Live order ticket]
    E --> H[Sweep: 70% in-sample<br/>30% out-of-sample]
```

## Quick start

```bash
git clone https://github.com/Hurbada-Karan/TRADE-ANALYSIS.git
cd TRADE-ANALYSIS

python -m venv env
source env/bin/activate            # Windows: env\Scripts\activate

pip install streamlit yfinance pandas numpy plotly streamlit-autorefresh

streamlit run app.py
```

The dashboard opens at **http://localhost:8501**.

**Windows shortcut:** create the virtual environment as `env` (as above), install the packages once, then double-click `tr.bat`. It activates the environment and starts the dashboard.

## Using the dashboard

The sidebar controls everything:

| Setting | Default | Notes |
|---|---|---|
| Candle interval | 60m | 5m and 15m allow up to 59 days of history, 60m up to 700 days |
| Entry logic | Opening Range Breakout | Or Pullback, EMA Crossover |
| Min ADX | 22 | Trend-strength filter |
| 1H trend filter | On | Only trades in the direction of the hourly trend |
| Trade window (IST) | 09:30 to 13:30 | |
| Stop | ATR × 1.25 | |
| Reward : Risk | 1.5 | |
| Capital per trade | ₹5,000 | |
| ATM premium estimate | 0.6% of spot | Used to estimate option returns |
| Cost per trade | 3 premium points | Slippage and fees |

The three tabs:

1. **Chart:** price, indicators and signal markers.
2. **Backtest & Trades:** statistics, equity curve, the go-live checklist and a full trade table.
3. **Parameter Sweep:** test combinations of ADX, cooldown, ATR stop and reward:risk, and see which hold up out of sample.

## Project structure

```
app.py         Main dashboard: data, indicators, signals, simulator, sweep, UI
run_algo.py    Simple console script: prints EMA 9/21 crossover signals for the last 5 days
tr.bat         Windows launcher for the dashboard
```

## Limitations

- Yahoo Finance data can be delayed or incomplete, so treat the live price as approximate.
- Option P&L is **estimated** from the index move (delta 0.5, no theta, fixed premium percentage). Real fills, spreads and expiry effects will differ.
- Backtests on a few weeks of data can be a lucky streak. The app warns when there are fewer than 30 trades and flags negative expectancy.
- This is a research and learning tool. It does not place orders.

## Author

**Karan Hurbada**, AI engineer from Ahmedabad.
[GitHub](https://github.com/Hurbada-Karan) · [LinkedIn](https://www.linkedin.com/in/karan-hurbada-23a238235/)
