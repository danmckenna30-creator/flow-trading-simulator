# Algo lab notes

One algo at a time. Each gets its own file here and its own page in the app.

## 1. Trend filter (building now)

**Question:** does filtering out the noise make money in 10-year gilts, after costs, on data it has never seen?

| Step | What it does | State |
| --- | --- | --- |
| 1 | Turn yields into profit | Done |
| 2 | Run the filter: buy or sell | Done |
| 3 | Trade smaller when it is noisy | |
| 4 | Trade a day late and pay costs | |
| 5 | Test on data it has not seen | |

Decided before seeing any results:

- Look-back of 100 days, chosen on 24 December 2026 from how often it flips and not from profit.
- It can buy or sell.
- Build on data to February 2018. Tune on March 2018 to June 2022. Everything after stays locked until the end, and is
  opened once.

Decided for steps 3 and 4 on 24 December 2026, before running them:

- Noise is the standard deviation of daily yield moves over the last 60 days. The app already uses 60 days for a normal move.
- Three ways to handle it, all with the same filter, delay and costs:
  1. Trade normally: always one unit.
  2. Smaller when noisy: 5bp divided by the noise, up to two units. 5bp is the usual daily noise.
  3. Sit out when noisy: one unit, but nothing while the noise is in the worst quarter of all days seen so far.
- Decide on one day's close, trade at the next day's close. The Bank of England publishes one yield a day.
- Every trade costs 0.3bp, about what the flow simulator charges for 20 million pounds of 10-year gilts.
- Compare on return for each unit of risk, not on profit alone, and next to buying and holding.

To test later, once, as an alternative to the 100-day filter: a fading average, where old days lose weight gradually like an RC
low-pass filter. The 100-day filter forgets a big day all at once. On 14 November 2016 it flipped to selling mainly because the
Brexit vote dropped out of the window.

Found so far, on 2005 to February 2018 only:

- After the 100-day filter, what is left is 1.00 times the size coin tosses would leave (coin tosses land between 0.84 and 1.16).
  So there is no sign that 10-year gilts trended more than chance. Expect little from the algo, and don't change the look-back to
  chase a better score.
- Profit check: price moves match a real gilt fund (IGLT) at 2.60% a year against 2.55%, 2008 to February 2018.

## 2. Levels calculator (next, and separate)

Dan's idea: estimate where big rule-following funds have to trade, and test whether anything unusual happens there compared with
random levels. Public information only.

Ideas to test: the yield where trend funds using common look-backs would switch sides, and gilt auction dates.

## Later

- Momentum calculator: how much of a move is explained by Treasuries and rate expectations, and how much is people chasing.
- A model with more inputs, added one at a time and kept only if they help on unseen data.
