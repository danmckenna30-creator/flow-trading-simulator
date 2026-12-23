# Macro Finance Terminal

A macro dashboard for UK and US markets, with a market-making simulator that prices client trades.

**[Open the live app](https://macro-finance-terminal.streamlit.app/)** (it sleeps when nobody is using it, so give it a minute to wake up)

![The overview page](docs/overview.png)

## What it does

| Page | What you get |
| --- | --- |
| Overview | A plain-English read of the day, 15 markets with how unusual each move is, headlines and an AI summary |
| Rates | Gilt and Treasury curves, 20 years of history, and what swaps price for SONIA |
| Risk | A risk score that shows its working, VIX, and cross-asset correlations |
| Commodities, Equities | Performance, volatility, sector rotation and market breadth |
| Flow simulator | Quote clients, manage the position, and see where the P&L came from |
| Trade ideas | Log a call with a target and stop. It is scored against real daily highs and lows |

## The market-making engine

Clients ask for a price. You quote a distance from mid, and the chance they deal falls as you widen: `P = exp(-k × quote)`.
If they deal, you hold the risk until another client or a hedge takes you out.

It has three ways to quote:

- **No skew:** the same quote whatever you hold.
- **Desk skew:** a straight-line lean against your position.
- **Avellaneda-Stoikov (2008):** a lean that grows with risk aversion, holding time and volatility squared.

The built-in test runs all three through the same 1,000 simulated days. In Brent, at the default settings, Avellaneda-Stoikov
earns about the same as the desk skew with roughly half the variation in P&L, because it leans harder in volatile markets.

![The flow simulator](docs/flow.png)

P&L is split into spread, informed clients, price moves, hedging and overnight gaps. The tests check that these always add
up to cash plus positions, and that the quoting formula matches the figure in the original paper.

**Limits.** Simulated prices are random with constant volatility. Spreads and volumes are round illustrative numbers. The
simulator teaches risk management. It is not evidence that a strategy makes money.

## Data

| Data | Source | Delay |
| --- | --- | --- |
| Prices | Yahoo Finance, with FRED filling gaps | Delayed, varies by market |
| Gilt yields, SONIA forwards | Bank of England | A few days |
| Treasury yields | Federal Reserve, through FRED | One business day |
| Headlines | GNews | Up to 12 hours |

If a feed fails, the app shows older data with its real date, or says it is missing. It never fills in a made-up number.

## Run it yourself

```bash
pip install -r requirements.txt
streamlit run dashboard.py
```

Prices, yields and the simulator work straight away. For the rest, add keys to `.streamlit/secrets.toml`:

```toml
OPENAI_API_KEY = "..."      # AI commentary
GNEWS_API_KEY = "..."       # headlines

[users]                     # sign-in, which saves ideas and opens the practice pages
yourname = "a-password"

[gcp_service_account]       # Google Sheets storage. Share a sheet called MacroNewsData with this account
# paste the service account JSON fields here
```

To run the tests: `pip install -r requirements-dev.txt`, then `python -m pytest`.

Built by Dan McKenna. For learning, not investment advice.
