# Macro Finance Terminal: rules for working on this repo

Dan is learning as he builds. He knows markets and is not a strong coder. Explain changes in plain English, and plan
before editing.

## Layout
- `dashboard.py` sets up the page list. Nothing else. It calls `fresh_pages.py` and `fresh_code.py` first, so a push
  replaces the pages and code Streamlit keeps in memory.
- `terminal/` holds the logic. `feeds.py`, `signals.py`, `flow.py`, `flow_lab.py` and `ideas.py` are plain Python and must never
  import Streamlit, so algos and tests can use them. `flow.py` is the rates desk you play. `flow_lab.py` runs it many times.
- `terminal/live.py` caches the feeds for pages. `ui.py` is the shared look. `ai.py` calls the AI for everything except the morning brief. Both use Claude if there's an `ANTHROPIC_API_KEY`, otherwise OpenAI.
- `morning.py` searches the news and writes the brief, at most twice a day, and `morning_box.py` shows it. It's only for people who are signed in: never show it, or anything from it, to a guest.
  `podcasts.py` reads three podcast feeds. Nothing from a podcast goes to the AI.
- `terminal/browser/` is the code that runs in the browser. `chart.js` draws every graph and handles touch, and only `ui.chart` uses it. `rows.js` makes table rows open a market.
- `releases.py` has the big economic releases: dates, past results and how markets moved. The dates are in `data/release_dates.csv`, kept by `scripts/update_releases.py` each Monday. The BLS
  refuses programs, so its dates were typed in from its website and need checking each December.
- Learning: `lessons.py` has the 16 lessons and `quant.py` their sums. They're written once and tested, never written by AI. `learning.py` decides levels, what's due and what's next.
  `drills.py` makes the timed maths and `bigdays.py` finds real market days. `learn_box.py` and `test_box.py` show them. AI only marks written answers.
- `gauges.py` is the short list in the front page dropdown, and `front_box.py` shows it and SONIA. Only add a series that's free to republish.
- `views/market.py` is one market's own page. `detail.py` does its maths and `data/markets.json` has its words. `views/rate.py` is the same for a yield or spread, and `rates.py` does its
  maths, in basis points. `config.MARKET_PAGES` and `rates.RATES` list everything that has a page.
- Anything with a page should be tappable: use `ui.tap_table`, `ui.tap_bars` or `ui.tags`. They send the HTML straight to the browser, so escape everything in it.
- `compare.py` puts different lines on one chart: prices as % change, yields at their level on a second scale. `compare_box.py` draws it, on the Compare page and under each page's chart.
- `terminal/account.py` is the welcome screen, sign-in and "Remember me". `dashboard.py` shows it before anything else.
- `algo_lab/alerts.py` decides what's worth a phone message, and `scripts/send_alerts.py` sends it each morning through `terminal/notify.py`. Its log can be
  public, so it never prints anything about an account. It never writes to the trading account.
- `views/` has one short file per page. Pages show results. They don't do the maths.
- An algo that's done goes in `algo_lab/finished.py`, which lists it on Finished experiments and takes its page out of the menu.
- `data/` holds stored yield history and written content.
- `algo_lab/` holds the algos, in plain Python. One file and one page each, so they stay separate (`trend.py` and
  `views/trend.py`). `NOTES.md` there says what is being built, what was decided before seeing results, and what is next.
  `periods.py` keeps the final test data locked. `ask.py` reads ideas typed into the lab. `adapt.py` and `adapt_run.py` handle
  changes typed at the bottom of a test page, through `terminal/adapt_box.py`. `simple.py` is the momentum rule and its test, and `weights.py` and `steady.py` are versions that failed. `limit.py` passed on prices to 2014, then it and the rule failed the final test on 2015 to 2026, so those years are used up. `early.py` got in earlier and waited for calm, and failed too. `movers.py` is the rule on about 1,200 companies,
  saved each weekday night by `scripts/update_movers.py`. `analysts.py` labels those signals and keeps score. `stage.py` has the volatility warning, steady or jumpy, and where a move has got to.
  `speed.py` measures how fast companies price in news and `health.py` is the alarm on the rule. None of those three may ever open, close or size a trade.
  `contracts.py` says which real futures month a trade is in and when it rolls. `estimate.py` guesses a future's price between Yahoo's hourly
  updates. Always label it an estimate, and never use it for an order, a profit or an exit.

## Rules
- Run `python -m pytest` before saying anything is finished. Every fix or feature comes with a test.
- Never invent market data. If a feed fails, use older data with its real date, or say it is missing.
- Correlations use returns, never price levels. Compare two series only on days both were published.
- Every random process takes a seed. P&L must always equal cash plus positions.
- Strategy signals use data up to today's close, and trades fill at the next open. Never tune on the final test period.
- Escape anything from outside (headlines, user text) before putting it in HTML.
- Keys live in `.streamlit/secrets.toml` or the environment. Never print or commit them. Broker keys never go in this repo.
- Use `ui.page`, `ui.section`, `ui.table`, `ui.strip` and `ui.chart` so pages match. No AI boxes on market pages. Sentence case, no emoji, plain words.
- `main` deploys to the live app straight away. Work on a branch.
