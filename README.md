# Macro Finance Terminal

A macro dashboard for UK and US markets, with a gilt and swap market-making simulator built on real Bank of England yields.

**[Open the live app](https://macro-finance-terminal.streamlit.app/)** (it sleeps when nobody is using it, so give it a minute to wake up)

![The overview page](docs/overview.png)

## What it does

| Page | What you get |
| --- | --- |
| Overview | 15 markets with how unusual each move is, the big economic releases coming up, SONIA pricing, a dropdown of rates and credit measures, the latest market podcasts, and a private AI morning brief when signed in |
| Any market | Tap a row on the overview or Commodities page. A chart from one day to all history, where the price sits in its year, how much it moves, what it moves with, each year's change, what drives it, and speculators' positions for most commodities |
| Every graph | Hold or hover to read it, pinch to zoom, double tap to go back |
| Rates | Gilt and Treasury curves, 20 years of history, and what swaps price for SONIA |
| Trading account | Fake money that runs with the real markets, in commodities, equities and bonds. Every night the rule checks about 1,200 companies for big movers, shows whether analysts back them up, and you can search for any of them. Tap any market to open its own page. Set it up, lock it in, and pick trades next to a rule that takes them all, or back your own ideas and see them scored separately |
| Futures | Each trade follows one real contract and rolls to the next month on a set day. Between Yahoo's hourly updates, an estimate from a matching fund, always labelled as one |
| Phone alerts | One message in the morning if a trade's momentum has gone, a trade has closed or there's a new signal. Turned on from the Account page |
| Risk | A risk score that shows its working, VIX, and cross-asset correlations |
| Compare | Up to five markets or yields on one chart, and how closely they move day to day |
| Economic releases | 14 big US, UK and euro area releases with real dates from the official calendars. Each has its past results, how markets moved on the day, and how to read a surprise |
| Yield pages | Every gilt and Treasury maturity, slopes and spreads, opened by tapping them |
| Commodities, Equities | Performance, volatility, sector rotation and market breadth |
| Flow simulator | Price gilt and swap trades against rival dealers, hedge the risk, and see where the P&L came from |
| Flow lab | Run thousands of client trades under different rules: when to hedge, what with, how many dealers, how to quote |
| Algo lab | Type a trading idea in plain words and see how it would have done and where it falls short. The best version of each finished idea runs live on practice money |
| Every test page | Has a box at the bottom to type a change, see it next to the original, and run it from today |
| Crowd game | The computer finds shares small investors are piling into, you call it, and both get scored. 300 past cases to practise on, and live ones every week |
| You vs the rule | A momentum rule says buy or sell on a moving chart, you take it or skip it, and both get scored. Past signals to practise on |
| Concepts | 16 short quant lessons: a plain explanation, sliders to play with, today's numbers, and a button to use it in the app |
| Test | Questions on the lessons, timed maths, interview questions marked by AI, and real market days to explain. It remembers what you get wrong and brings it back |
| Finished experiments | The ideas that are done, what each one asked, why it failed and what it taught us. Each opens its full test |
| · Trend algo | A noise filter on 10-year gilt yields, tested on data it had not seen. It failed, and the page shows why |
| · Levels | Where trend funds would switch sides in 10-year gilts, checked against 20 years of reported positions. The map works. Trading on it did not |
| · Auctions | Do US 10-year yields rise into an auction and fall after it? Yes in the US since 2005, but not in gilts, so probably luck. Tracked live from January 2027 |
| · Momentum | Scores each commodity's last month: was there a good reason, or are people chasing? Betting against the chasing didn't work |
| · Crowd | When small investors pile into a share with no news, can you ride it and get off in time? 2,549 rides say no, once you pay costs |
| Trade ideas | Log a call with a target and stop. It is scored against real daily highs and lows. Commodity ideas follow one real contract and roll to the next with their levels |

## The rates desk

Clients trade gilts and SONIA swaps. Each one asks you and several other dealers, and the best price wins. Risk is in DV01, the
pounds you make or lose when a yield moves 1bp.

**Pricing.** Avellaneda-Stoikov (2008), extended from one asset to the whole curve. Your price leans against `Σq`, where `q` is your
DV01 at each maturity and `Σ` is how yields have moved together. If you are long 30-year gilts, you also pay less for 10-years. The
margin comes from the auction: more dealers means a thinner one.

**Winner's curse.** Nobody knows mid exactly, and the dealer who is most wrong in the client's favour tends to win. The simulator
measures what that costs, and the quote allows for it.

**Hedging.** Use the same bond, another maturity, a swap or the long gilt future, sized to match the DV01 or to leave the least risk.
The P&L splits out what an imperfect hedge misses.

![The flow simulator](docs/flow.png)

What the lab finds at the default settings, over 500 simulated weeks:

- Hedging after every trade costs more than clients pay. Waiting until the hedge needed is £50k per bp earns more, for more risk,
  because later clients often trade the other way.
- Avellaneda-Stoikov has a little over half the risk of a fixed margin and earns more. A lean on net DV01 alone barely helps, because
  futures already keep net DV01 small and it cannot see curve risk.
- Against one other dealer you keep about 90% of what you charge. Against seven, about 70%. The winner's curse takes the rest.

![The flow lab](docs/lab.png)

The tests check that P&L always equals cash plus positions, that the pricing formula matches the original paper, that the win chance
matches a simulated auction, and that the lab agrees with the simulator you play by hand.

**Limits.** Yields, volatilities and correlations are real. Spreads, volumes, client sizes and rival dealers are round illustrative
numbers, and the future is modelled as the 10-year gilt plus a small assumed wobble. Volatility is constant. Convexity, carry and
funding are left out. It teaches risk management and is not evidence that a strategy makes money.

## Data

| Data | Source | Delay |
| --- | --- | --- |
| Prices | Yahoo Finance, with FRED filling gaps | Delayed, varies by market |
| Gilt yields, SONIA swaps and forwards | Bank of England | A few days |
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
ANTHROPIC_API_KEY = "..."   # Claude, for the morning brief and practice marking

[users]                     # sign-in, which saves your work and opens the tests. Guests can skip it
yourname = "a-password"

[gcp_service_account]       # Google Sheets storage. Share a sheet called MacroNewsData with this account
# paste the service account JSON fields here
```

To run the tests: `pip install -r requirements-dev.txt`, then `python -m pytest`.

Built by Dan McKenna. For learning, not investment advice.
