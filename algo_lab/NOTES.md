# Algo lab notes

One algo at a time. Each gets its own file here and its own page in the app.

## 1. Trend filter (finished: failed)

**Question:** does filtering out the noise make money in 10-year gilts, after costs, on data it has never seen?

| Step | What it does | State |
| --- | --- | --- |
| 1 | Turn yields into profit | Done |
| 2 | Run the filter: buy or sell | Done |
| 3 | Handle noisy times: normal, smaller or sit out | Done |
| 4 | Trade a day late and pay costs | Done |
| 5 | Test on data it has not seen | Done. Failed |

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

First run of steps 3 and 4, 24 December 2026, build data only (March 2006 to February 2018), after costs:

| Version | A year | Risk a year | Return per unit of risk |
| --- | --- | --- | --- |
| Trade normally | 1.5% | 7.1% | 0.21 |
| Smaller when noisy | 1.3% | 7.1% | 0.19 |
| Sit out when noisy | 0.7% | 5.5% | 0.13 |
| Buy and hold | 4.8% | 7.1% | 0.68 |

- Luck alone could move any of these by about 4% a year, so none of the three is clearly better than zero, or than each other.
- All three lost to buying and holding. Yields fell for most of this period, which suited holding.
- Delay check, trading normally: 1.35% a year trading instantly at the deciding close, 1.49% at the next close. An opening
  price would fall between the two, so not having one barely matters for a filter this slow.
- Handling noise cannot rescue a filter with no trend to find.

Rules for step 5, written on 24 December 2026 before running either exam:

- Mock exam, March 2018 to June 2022: run all three versions with nothing changed. Keep the one with the best return per unit of
  risk, even if they are close, and drop the others.
- Final exam, July 2022 onwards: run that one, once. It passes only if it beats buying and holding on return per unit of risk and
  its yearly return is bigger than luck could explain (two standard errors). Otherwise it fails.
- We already know yields rose a lot after 2021, which suits a trend algo. One big move is not proof, so say so with the result.

Mock exam, run once on 24 December 2026 (March 2018 to June 2022), after costs:

| Version | A year | Risk a year | Return per unit of risk |
| --- | --- | --- | --- |
| Trade normally | -3.2% | 6.8% | -0.47 |
| Smaller when noisy | -6.2% | 8.2% | -0.76 |
| Sit out when noisy | -4.8% | 5.8% | -0.83 |
| Buy and hold | -0.2% | 6.8% | -0.03 |

- All three lost. "Trade normally" was best, so it is the only one that can sit the final.
- Worst moment: March 2020. It traded into selling at 0.83% on the 19th and back into buying at 0.39% on the 23rd.
- "Smaller when noisy" lost most because these years were calm, so it held more than one unit on average (1.28).

Final exam, run once on 24 December 2026 (July 2022 to November 2026), "Trade normally" only, after costs:

| | A year | Risk a year | Return per unit of risk |
| --- | --- | --- | --- |
| Trend algo | 1.7% | 8.5% | 0.20 |
| Buy and hold | -4.6% | 8.5% | -0.54 |

- **Failed.** It beat buying and holding, but 1.7% a year is well inside what luck could explain (about 8%).
- August and September 2022, around the mini-budget, made 18%. The rest of the final exam lost about 11%.
- The project is closed. Don't go back and adjust it: all the data has now been seen. The fading average was never tested.
- For later algos, gilt data to November 2026 is no longer unseen. Data after that is, and so are markets not looked at yet.

## 2. Levels calculator (finished: the map works, the trade doesn't)

**Question:** do big rule-following funds have to trade at levels we can work out, and could you make money by getting there just
before them? Public information only.

| Step | What it does | State |
| --- | --- | --- |
| 1 | Map the levels, and check the map against what funds really held | Done |
| 2 | Add up how much trend money is forced to switch each day | Done |
| 3 | Test whether the price keeps going, compared with fake levels | Done. Failed |
| 4 | Only if it does: trade it, with costs, and sit the exams | Not reached |

Decided for step 1 on 24 December 2026, before running it:

- Five types of trend fund, looking back 20, 50, 100, 200 and 250 days. Each is long if the price is above where it was then, and
  short if below.
- What funds really held: the CFTC's weekly "managed money" positions, longs minus shorts, as a share of all open contracts.
- Seven markets: gold, silver, copper, WTI crude, natural gas, corn and wheat. Prices are front-month futures from Yahoo.
- Each market is put on the same scale first. Then find the mix of the five types, none below zero, that best matches real positions
  up to the end of 2018. The same mix is used for every market.
- Check that mix from 2019 onwards. It is only useful if it beats a placebo: the same mix, but with each market's signals taken from
  the wrong years.
- Nothing here looks at profit.
- Assumption: funds trade gilts much as they trade these markets. Nobody publishes positions in gilts, so this can't be checked.
- Gilts have been seen up to November 2026. The final exam, if it gets that far, is on US Treasuries.

Changed on 24 December 2026, before testing anything: steps 2 to 4 use the seven commodities and not gilts, because real fund
positions can be seen there. Clusters are dropped. Adding up the money that switches each day does the same job with no extra setting.

Rules for steps 2 and 3, written before running them:

- Forced trading each day is the sum of each type's share when it switches, + for buying and - for selling. The mix is the one from
  step 1.
- Three ways to count it: every switch the same, weighted by money, and only days when at least 30% of the money switches.
  Weighted by money is the main one.
- Measure the move from that day's close to the close 5 trading days later, in the direction funds have to trade, divided by the
  market's normal daily move over the 60 days before. The day of the switch never counts.
- Compare with 500 sets of fake levels: the same levels moved up or down by 2 to 8 normal days' moves.
- Build on data to the end of 2014. Mock exam on 2015 to 2019. 2020 onwards stays locked.
- To go on to step 4, the main one has to beat 95% of the fakes on the build years and again in the mock.
- Count every test run, and say how many there were next to any result.
- Known weakness: Yahoo's front-month prices jump when the contract rolls. The fake levels suffer the same jumps.

Results of step 3, 24 December 2026. Two runs, three ways each. "Beats" is the share of 500 fake sets the real levels beat:

| Way | Build, 2000 to 2014 | Mock, 2015 to 2019 |
| --- | --- | --- |
| All levels the same | beats 100% | beats 41% |
| Weighted by money (main) | beats 99.8% | beats 69% |
| Big switches only | beats 98.6% | beats 99.6% |

- **The main test failed the mock,** so by the rules it does not go on to step 4.
- "Big switches only" beat the fakes both times, but it was not the main test. Picking it now because it won would be choosing after
  seeing the answer. It needs a fresh test on markets nobody has looked at.
- It is also small: an average move of 0.03% in the build years and 0.26% in the mock over five days, before costs. Prices went the
  funds' way 51% and 53% of the time.
- A tougher check, resampling whole months, puts the chance of a true effect of zero or less at about 9% for the build years and 1%
  for the mock. The fakes make it look more certain than that.
- 2020 onwards has not been opened.

The one fair test of "Big switches only", written on 24 December 2026 before running it:

- Seven markets nobody has looked at here: sugar, coffee, cotton, cocoa, soybeans, platinum and live cattle.
- Cocoa was dropped before the run, because Yahoo has no price history for it. That leaves six.
- One way, one run, every year to the end of 2019. Same mix, same 30%, same 5 days, same kind of fake levels. Nothing changed.
- It passes only if both are true: it beats 95% of the fakes, and resampling whole months gives less than a 5% chance that the true
  effect is zero or less. The second is there because the fakes made the last results look too certain.
- If it passes, step 4 works out how to trade it after costs. If it fails, the trading idea is closed and the map stays.
- Alongside, and not part of the pass mark: does the map match what funds held in these markets too?

Result of the fresh test, run once on 24 December 2026 (six markets, to the end of 2019, 1,063 big switches): **failed.**

- Beat 63% of the fakes. It needed 95%.
- Resampling months gives a 33% chance of no real effect. It needed under 5%.
- The average move was 0.005% over five days, which is nothing.
- So the good result on the first seven markets was most likely luck. Without this test we would have believed it.
- The map still matches real holdings in these six markets: 0.65, against 0.13 for the best placebo.
- The trading idea is closed. Three runs in all. How prices behaved from 2020 onwards was never tested, so that stays unseen.

Found in step 1, 24 December 2026:

- Share of trend money by look-back: 20 days 12%, 50 days 23%, 100 days 20%, 200 days 13%, 250 days 32%.
- Match with real positions: 0.61 on 2006 to 2018, and 0.65 since 2019 with the mix unchanged. The best of 1,000 placebos was 0.13.
- An equal split scores 0.64 since 2019, so the exact shares are rough. What matters is having all five.
- A level can jump from one day to the next, because each fund compares with a single old day. Real funds probably use smoother
  rules, so treat levels as zones and not exact points.

## 3. Auctions (tests finished: failed on gilts. Tracking live anyway)

**Question:** do bonds get cheaper before a government auction and bounce after, by enough to beat costs? Banks have to bid, so they
may sell similar bonds first to make room. Traders call it the auction concession.

| Step | What it does | State |
| --- | --- | --- |
| 1 | Draw the average yield for five days either side of an auction | Done |
| 2 | Compare it with fake auction dates | Done. Passed |
| 3a | Is it the auction, or just that week of the month? | Done. Can't tell |
| 3b | Trade the rise, with costs | Done. Failed |
| 4 | Fair test on gilt auctions, once | Done. Failed |
| 5 | Track it live, whatever the tests say | Running. First trade 5 to 12 January 2027 |

Rules for steps 1 and 2, written on 24 December 2026 before looking at any yields around auctions:

- Every ordinary US 10-year auction from 2005 to October 2026, new bonds and top-ups. Inflation-linked bonds are left out.
- Yields are the US Treasury's daily 10-year yield, taken in mid-afternoon in New York. The auction closes at 1pm, so the auction day's
  yield already includes the first couple of hours after it.
- Three numbers, in bp: the rise from five trading days before to the auction day, the fall from the auction day to five days after,
  and the two added up. **The total is the main one.** A steady trend in yields cancels out of it.
- Fake dates: 1,000 sets. Each auction is swapped for a random trading day in the same quarter that is more than five trading days from
  any 10-year auction.
- It passes only if both are true: the total beats 95% of the fakes, and resampling the auctions gives less than a 5% chance that the
  true total is zero or less.
- If it passes, go on to step 3. If it fails, stop there and leave gilt auctions unopened.
- For information, not for passing: each half on its own, and the years before 2010 against 2010 onwards. A 2025 paper says the fall
  after auctions has gone since 2010 in longer bonds.
- Known weaknesses: a New York Fed paper finds much of the move happens within hours, and we only have one yield a day. Some fake
  dates land near auctions of other bonds, which could hide part of a real effect.
- Not opened: gilt auctions, and US auctions before 2005.
- Changed before the run: bonds are sorted by how long they have left and not by what they were first sold as, and test auctions under
  $1bn are dropped. That took out four that were not really 10-year auctions and leaves 246.

Result of steps 1 and 2, run once on 24 December 2026 (246 auctions, February 2005 to October 2026): **passed.**

| | Average | Give or take | Beats | Before 2010 | Since 2010 |
| --- | --- | --- | --- | --- | --- |
| Rise before | 2.3bp | 1.5bp | 99.9% | 2.0bp | 2.3bp |
| Fall after | 0.5bp | 1.7bp | 72% | 4.8bp | -0.5bp |
| Total (main) | 2.7bp | 2.2bp | 99.8% | 6.8bp | 1.8bp |

- Chance of no real effect: 0.9% on all years, 3% before 2010 and 5% since 2010.
- The fall after auctions is gone since 2010, as the 2025 paper says. The rise before them is still there.
- The total was a gain in 60% of auctions. One auction swings by about 18bp, so any single trade is mostly luck.
- Picking only the rise because it looks best would be choosing after seeing the answer. It has to prove itself on gilt auctions.
- Biggest open worry: these auctions nearly always fall in the same week of the month, just after the US jobs report, and the fake dates
  don't. The rise could belong to that week. Check this in step 3 before trusting it.
- Runs so far: one, with one main number.

Rules for the next steps, written on 24 December 2026 before running any of them. The trade is now the rise only: sell at the close
five trading days before the auction, buy back at the close on auction day.

Step 3a, same week of the month:

- 1980 to 2008, when the US only sold 10-years in some months. These yields before 2005 have not been looked at.
- Months with an auction use the auction day. Months without one use a stand-in: the same trading day of the month as the nearest
  auction. Drop stand-ins within five trading days of a real auction.
- Measure the rise over the five days, divided by a normal day's move over the 60 days before it starts, because yields moved far more
  in the 1980s.
- The main number is the average rise in months with an auction minus the average in months without. Resample both groups.
- **It's the auction** if there is less than a 5% chance that the gap is zero or less. **It's just the week** if the gap fails that but
  months without an auction rise too, with less than a 5% chance of nothing. Otherwise **can't tell**.
- With about 140 months against 200, a gap as big as the one since 2005 would only show up clearly about half the time. So "can't
  tell" is a likely answer and is not the same as "no".

Step 3b, costs, on the 246 auctions already seen, so this is about costs and is not new evidence:

- Pay 0.3bp to sell and 0.3bp to buy back. While short, pay the bond's interest and earn the overnight rate (fed funds).
- It passes if the average profit after all that has less than a 5% chance of being zero or less, and beats 95% of the same trade on
  fake dates.

Step 4, gilts, once:

- Ordinary gilt auctions since 2005 of at least 1bn pounds, where the gilt has 8 to 12 years left, by calendar year. True auction dates,
  not the day the gilts were delivered. The list of gilts issued gives the delivery day, so it can't be used as it is.
- The rise only, on the Bank of England's 10-year yield. Same fake dates as before. Resample whole months, because some auctions are
  close together.
- It passes if it beats 95% of fakes and has less than a 5% chance of nothing.

Added to step 4 on 24 December 2026, after seeing the auction dates and before looking at any yields around them:

- 231 auctions from 2006 to November 2026, from the DMO's list that Dan downloaded.
- From April to September 2020 there were so many that 20 of them have no fake day in the same quarter. They are left out of the
  comparison with fakes, on both sides, and kept in when resampling months. Both parts still have to pass.
- For information only: the same trade after costs, borrowing at SONIA.
- Known weaknesses: gilt auctions finish in the morning and the Bank's yield is from the end of the day, so some of any rise may
  already have gone. The Bank of England was also buying or selling gilts for many of these years. Gilts often follow US yields.

Step 5, live:

- It runs whatever steps 3 and 4 say. Dan's idea.
- The rule is frozen on 24 December 2026: every ordinary US 10-year auction after that date, short $10m, five trading days, same costs.
  Nothing is changed, skipped or added.
- The page works out each trade from published yields and the Treasury's own calendar, so there is nothing to write down by hand.
- First look back after the April 2027 auction. By then there will only be four trades, which can't prove or kill the idea.

Results of steps 3a and 3b, each run once on 24 December 2026:

- **3a: can't tell.** 1980 to 2008, 140 months with an auction and 209 without. The rise was +0.2bp with and -1.0bp without. A 26% chance
  that the gap is nothing.
- More worrying: with an auction, the rise in those years was close to zero. Yields were far jumpier, so 2bp could be hiding (give or
  take 3.5bp), but it is a point against the idea.
- **3b: failed.** Per trade: yields made 2.2bp, interest cost 0.5bp, getting in and out cost 0.6bp, and 1.1bp was left. That is about
  $10,000 on $10m, winning 56% of the time. It beat 99.9% of fake dates, but there is an 8% chance of no real profit. It needed 5%.
- At 1.1bp a trade against swings of 12bp, it would take about 460 auctions, or 39 years, to be fairly sure. Live tracking for a few
  months is for learning how the trade behaves, and can't settle it.
- Without Dan's decision to track it anyway, the rules would have stopped it here.
- Runs so far: three.

Result of step 4, run once on 24 December 2026 (231 gilt auctions, March 2006 to November 2026): **failed.**

- Yields fell 0.3bp on average into the auction, give or take 1.6bp. It beat 37% of fakes, and there is a 62% chance of no real rise.
- After costs the trade would have lost 1.4bp each time.
- A rise as big as the US one (2.3bp) is outside that range, so this isn't only a lack of data.
- Gilt auctions are spread across the month and US ones aren't. So the US rise was probably luck or that week of the month. It could
  also be that a gilt rise comes and goes within the day, which one yield a day can't show.
- **Not quite like for like.** The Bank's yield is a smooth curve through many gilts. The US one is built from the newest bonds, which are
  the ones being sold. So a dip in only the gilt being auctioned would be mostly hidden here.
- Looked at afterwards, to explain the result and not to change it: Bank of England buying doesn't explain it (+1.1bp while buying and
  -0.8bp when not, both give or take 2bp). Gilt yields fell 0.6bp on auction day itself, give or take 0.7bp, which hints at a small bounce
  after the morning sale. Every US 10-year auction since 2010 had a 30-year within three days. Only 29% of these gilt auctions had
  another ordinary one that close.
- An unpublished project on GitHub (nithinpremkumar1999/gilt-auction-concession) compares the exact gilt being sold with the curve and
  finds about 0.4bp before and 0.4bp back after. That is too small for our test to see and smaller than our 0.6bp of costs.
- As a trade, it is closed. Four runs in all. The live tracker carries on unchanged, with no money on it.
- To update the list, download report D2.1A from the DMO by hand and run scripts/read_gilt_auctions.py.

## 4. Momentum calculator (finished: the build years failed)

**Question:** can we tell a price move with a good reason behind it from people chasing, and does the chasing fall back? Dan's idea.

What counts as a good reason, from Dan on 24 December 2026: it came with news, and big players moved first. He wants to look at
commodities, over about a month, and bet against the chasing.

| Step | What it does | State |
| --- | --- | --- |
| 1 | Score every monthly move from 0 (good reason) to 100 (chasing) | Done |
| 2 | Build years, to 2014: does betting against the chasing make money? | Done. Failed |
| 3 | Mock exam, 2015 to 2019, only if step 2 passes | Not opened |
| 4 | Final exam, 2020 onwards, once, only if step 3 passes | Not opened |

What the research says (* means checked at the source):

- For: speculators buy after rises and prices then slip. The markets they bought most lagged those they sold most by 0.65% over 20 days
  (Kang, Rouwenhorst and Tang, 26 commodities, 1994 to 2012)*. About half of that came before the report was public.
- For: following a crowded trend made about 0% over 13 weeks, and an uncrowded one 2.5% (same authors, 1993 to 2019)*.
- Against: those crowded trends went to about zero and not below, so "stay out" may beat "bet against". Small traders predicted nothing*.
- Against: simple reversal bets made nothing in 29 commodities (Zhang and Urquhart, 2020). One paper finds short moves carry on.
- Nobody we found has tested commodity moves with and without news over about a month. So this part is new, and unproven.

Rules, written before building or running anything:

- Thirteen markets: the seven and the six from the levels project. Decide on the last trading day of each month.
- The move is the last 21 trading days. A normal month is the daily noise over the 60 days before that, scaled up to 21 days.
- Three parts, all measured in the direction of the move:
  1. **No news.** How much of the move came on days without news. News days are Fed decisions (that day and the next, because metals
     close before the Fed speaks), US inflation, US jobs, weekly oil stocks for WTI and weekly gas stocks for natural gas. Any day that
     moves more than two standard deviations also counts, because we can't get dates for wars, weather or OPEC. The deviation is measured
     over days 60 to 11 before, as in Mazouz and Wang (2014). There are no crop report dates, so big crop days only count as jumps.
  2. **Nobody first.** Whether big funds did not buy in the four weeks before the move began, beyond what trend-following would explain.
     Trend-following is the five look-backs from the levels project with equal shares, so nothing is fitted to the future.
  3. **Crowded.** Funds' net position, as a share of all open contracts, minus its average over the previous 52 weeks.
- Funds are the "non-commercial" group in the CFTC's older report, which both main papers use and which goes back before 2000.
  Positions are only used six days after the Tuesday they describe, because they come out on the Friday evening.
- Each part becomes a rank from 0 to 100 against the same market's earlier months only, with at least 24 of them. The score is the plain
  average of the three. No weights to tune.
- A big move is at least half a normal month. Chasing is a score of 60 or more. Good reason is 40 or less.
- **Main test:** bet against every big chasing move. Get in at the next day's close, hold until the same point next month, and pay 0.05%
  each way. Measure profit in normal months, so quiet and wild markets count the same.
- It passes if both are true: less than a 5% chance that the average profit is zero or less, resampling whole calendar months, and it
  beats 95% of 1,000 fakes. A fake bets against the same number of big moves in the same markets, picked at random.
- For information: following and staying out of the chasing moves, and following the good-reason moves.
- If the build years fail, stop. The mock years and the final years stay closed.
- Known weaknesses: Yahoo's prices jump when one futures contract rolls into the next. That adds noise, and flatters or hurts some bets.
  Unscheduled news on an ordinary-sized day gets counted as chasing.

Result of step 2, run once on 24 December 2026 (978 big moves from December 2001 to November 2014, 261 of them chasing): **failed.**

- Betting against chasing lost 0.07 of a normal month per bet, give or take 0.15. That is -0.5% a month after costs, winning 49%.
- It beat 34% of random bets and needed 95%. An 81% chance of no real profit, and it needed under 5%.
- Everything else was near zero too: following the chasing +0.04, following the good-reason moves -0.06. So the score didn't sort moves
  into good and bad at all.
- Seen before the profits: the top score was wheat in July 2012, which was the US drought. Slow-building news with no fixed date looks
  like chasing to this score. That is its main fault.
- One run. 2015 onwards is unopened for this idea, so a properly different version could still get a fair test there.
- Ideas for a new version, not started: real headlines, or first copying the published result by ranking markets against each other.

## 5. Riding the crowd in shares (finished: close, but failed)

**Question:** when a share climbs with no news and a crowd piling in, can you ride it, get off before it falls, and then bet against it?
Dan's idea, moved from commodities because shares have more small investors and company news can be checked.

| Step | What it does | State |
| --- | --- | --- |
| 1 | Collect company lists, prices, news filings and off-exchange trading | Done |
| 2 | Check the signal on counts only: how many rides, and in which companies | Done. 2,398 rides, nothing changed |
| 3 | Early years: compare the ways of getting off | Done. Failed |
| 4 | Middle years, with only the best one | Not opened |
| 5 | Final years, once | Not opened |

Plan, written on 24 December 2026 before looking at any returns. The sizes in the signal can still change in step 2, using counts only:

- US companies in the S&P 500 (big) and the S&P 400 and 600 (smaller), using the list as it stood each July. That avoids picking
  today's survivors.
- Climbs only, because small investors mostly buy what grabs them and can only sell what they own.
- A ride starts when all three are true. **Big climb:** up over 21 trading days by at least a normal month more than its sector.
  **No news:** less than half of that came around a company filing, counted from four trading days before to one day after, because
  companies have four business days to file. **Crowd:** Wikipedia lookups over five days are at least double their usual, which is the
  middle value of the eight weeks before, as in Da, Engelberg and Gao (2011).
- Get in at the next day's close. Every ride ends within 63 trading days.
- Ways of getting off:
  1. The crowd leaves: five-day lookups fall to half their peak.
  2. The price slips: 10% below its highest close, as in Han, Zhou and Zhu.
  3. Time's up: ten trading days, about how long the Google effect lasted.
  4. Slices: a third at each of those.
  5. In and out, Dan's version: sell after a 20% gain, get back in once it is up another sixth, and repeat, with the 10% slip rule too.
- To compare with: never getting off early, betting against it straight away, and betting against it only after getting off.
- Riding and betting against from the same day are mirror images, so only the timing can make both work.
- The best way of getting off in the early years, by average profit for the risk, is the only one that goes on. Say how many were tried.
- Built-in check: papers find this is stronger in smaller companies. If it only works in big ones, be suspicious.
- Rough split: early years to the end of 2019, middle years 2020 to 2022, final years 2023 onwards.

Changed later on 24 December 2026, still before looking at any returns:

- **Off-exchange trading replaces Wikipedia.** Dan asked if there was something better, and there is. FINRA publishes how much of every
  share traded away from the exchanges each day, back to 2010, and that is where most small investors' orders go in the US. Dark pools
  and banks trade there too, so it is a good sign of small investors and not a perfect one.
- **Crowd** now means off-exchange trading over the last five days is at least double its middle value over the eight weeks before, and
  has grown by more than trading on the exchanges. The second half stops a day that is busy for everyone from counting.
- "The crowd leaves" now means that measure falls to half its peak since getting in.
- Smaller companies are the S&P 400 only, which are mid-sized. The S&P 600 lists were too patchy. That weakens the built-in check.
- The early years now start in 2010 and still end in 2019. Middle years 2020 to 2022, final years 2023 onwards, both locked.
- News is 8-K, 10-Q and 10-K filings. Companies we can't match to filings are left out, because we can't say they had no news.
- Every profit is compared with the average share in the same sector over the same days. A sign seen at one close is acted on at the next.
- Costs each way: 0.1% for big companies and 0.2% for smaller ones. Borrowing to bet against costs 0.5% and 2% a year. That is too low for
  the most crowded shares, which can cost far more to borrow, so results for betting against are on the kind side.
- A share can't start a new ride for 84 trading days after its last one.
- **How the early years are judged.** Five ways of getting off are compared: crowd leaves, price slips, two weeks, slices, in and out. The
  one with the best average for its swing is picked. It passes only if it beats 95% of random picks from all big climbs of the same year
  and company size, and has less than a 5% chance of nothing, resampling whole quarters.
- With five tries, one could look good by luck, so a pass only earns a go at the middle years with that one way. If it fails, stop.
- For information: never getting off early, betting against straight away, and betting against after each way of getting off.

First run of the early years, and a mistake found in it, 24 December 2026:

- The first run had every way of riding losing money, but so did random climbs, which was a warning sign. The sector average included
  companies before they joined the index. Those went up 23% a year against 16% for members, because rising a lot is how you get in. So
  every ride was being compared with future winners.
- Fixed by only averaging companies in the index at the time, with a test. Nothing else changed. The rerun is run two.

Result, run two on 24 December 2026 (2,350 rides, October 2010 to August 2019): **failed.**

| Choice | Average | Bad ride (1 in 20) | Beats random climbs |
| --- | --- | --- | --- |
| Crowd leaves | -0.46% | -6% | 16% |
| Price slips 10% | -0.53% | -13% | 8% |
| Two weeks | -0.41% | -7% | 23% |
| Slices | -0.47% | -8% | 10% |
| In and out (picked, best for its swing) | -0.42% | -13% | 19% |
| Never get off early | -0.64% | -17% | 7% |
| Bet against straight away | -0.27% | -10% | 57% |

- Costs average about 0.3% a trade, so before costs everything is close to zero, riding and betting against alike.
- In and out had a 94% chance of no real profit. It needed under 5%.
- Getting off early cuts the bad rides, but because you're in for less time and not because the timing is good.
- Smaller companies did worse for riders than big ones, -0.92% against -0.42% if you never get off. That is the direction the papers
  predict, but too small to pay for betting against.
- Fairness check: 3,857 rides on random days made -0.07%, give or take 0.35%, against costs of about 0.3%.
- About 3 in 10 members of the old lists are missing, mostly bought or bust. Both would matter most for the wildest shares.
- Why the papers found more: they look at far smaller shares, the single most-bought ones each day, or data that isn't free.
- Two runs, five ways of getting off. 2020 onwards is unopened for this idea.

Second mistake, found on 24 December 2026 after run two: the "no news" check counted filings made up to four days after the signal, which
nobody could have known. It now only uses filings made by that day, with a test. Run three repeats run two with that fixed.

Getting in earlier, Dan's idea, with rules written before running it:

- 30 signals: wait for 1, 3, 5, 10 or 21 days of climbing, of any size or at least a normal move, with a crowd of 1.5, 2 or 3 times
  usual. For waits under five days the crowd is measured over the same few days. With five ways of getting off, that is 150 versions.
- Early years only. The best is the one whose average is largest next to how far luck could move it.
- It has to beat the best of 150 versions on random days, in 95% of 500 pretend worlds, matched by quarter and company size. It also has
  to make money after costs.
- If it passes, that one version gets one go at 2020 to 2022. If not, stop, and those years stay sealed.

Results of both, 24 December 2026:

- Run three, with the news check fixed (2,549 rides): still failed. In and out is still the best of the five at -0.37%, beating 29% of
  random climbs. The mistake had made little difference.
- Getting in earlier: **failed, but close.** The best of 150 was to wait 21 days for a crowd of 3 times usual, after a climb of any size,
  then in and out. It made +0.17% a ride after costs over 1,564 rides. It beat the best of 150 random versions in 92.6% of worlds, and
  needed 95%. Only 3 of the 150 made money.
- Being early doesn't help by itself. Waiting 1 day misses 1.4% of the climb and 21 days misses 4.0%, but both end up near -0.3%.
- 2020 onwards is still sealed for this idea.

Known problems:

- **Missing companies.** Of 60 picked at random from each 2016 list, Yahoo has July 2016 prices for 44 big and 42 smaller ones. For 2022
  it is 53 and 47. Some only changed ticker and can be found. The rest were bought or went bust, and leaving them out can skew things.
- The S&P 600 lists start in 2019 and are patchy until 2024, so they need cleaning or leaving out.

## 6. The algo lab page

Dan's idea, 24 December 2026: one page where the best version of each idea runs live, and any setting can be changed to see the backtest.

- `lab.py` turns settings into trades for each idea and judges them all the same way. `running.py` is the live books, frozen on 24
  December 2026. Neither may use sealed years.
- Six checks: makes money before costs, after costs, beats 95% of random versions, more than luck, not one lucky year, still working in
  the last third.
- The luck check gets harder with every version tried, and starts from the number tried before the lab existed. That is what makes it
  safe to play with. Something that passes all six earns one go at its sealed years, by hand and written down here first.
- Scanned every setting once, 24 December 2026, before anyone played with it: 516 versions. The tries counts start from there.
- **Seven versions cleared all six checks on a first try, all of them auctions.** Five buy after 2-year or 5-year auctions and two sell
  before 30-year ones. Only the 5-year ones still clear once all 516 tries are counted. The strongest is to buy at the close on
  auction day and hold five trading days. It made 3.2bp a trade after costs over 261 auctions, with a 0.001% chance of luck. After 516
  tries it needs to be under 0.01%, so it still clears. It has faded, though: 7bp a trade in 2005 to 2009, 2.9, 1.6 and 2.7 in the next
  three stretches of five years, and -0.3 since 2025. 2026 was its worst year.
- This isn't proof yet. 5-year auctions are always near the end of the month, when index funds have to buy longer bonds, so it may be
  about month end and not the auction. The yield also switches to the new bond around then, which could make a small fake move.
- Its fair tests are still sealed: US 5-year auctions before 2005, and gilts at month end. Write the rules before opening either.
- Crowd is kept up to date by the daily job in section 7.

**Typing an idea (`ask.py`), 24 December 2026.** Dan's idea: the finished ideas are already solved, so type a new one instead of changing boxes.

- `read()` turns the words into a rule and says it back before any result. Anything it can't follow is named, never guessed. The app's AI can
  have a go when it's stuck, but it only fills in the same form, and that's checked the same way.
- Price triggers are seen at the close and traded at the next close. Calendar ones are known ahead, so they trade at that day's close. One
  trade at a time. Emergency Fed meetings don't count for "before a Fed meeting", because nobody knew.
- Everything runs up to the end of 2019 and gets the same six checks. Every different idea typed counts as a try.
- 2020 onwards opens only for an idea that passes all six, and only once. To pass: makes money, beats 95% of random picks, under a 5%
  chance of luck. Auction ideas can't have that go, because auctions after 2019 have already been looked at.
- UK bonds at month end are refused, because that's the sealed test above.

## 7. Crowd game: the computer finds it, Dan decides

Dan's idea, 24 December 2026: spotting hype takes human judgement, so mix the two.

- The computer finds early crowds: five days of climbing by at least a normal move, no news, and a crowd three times usual. Dan rides,
  skips or bets against each one, says how sure he is and why, and can't change it.
- **Practice:** 300 of the 1,112 past crowds from 2010 to 2019, picked at random, with the name and date hidden so hindsight can't help.
  2020 onwards is not used. A practice call gets in at the next close and is scored 21 trading days later, against similar shares.
- **Live:** scripts/update_crowd.py runs every weekday on GitHub and adds new crowds to data/crowd_live.json. It never changes one it has
  written down. There are three trading days to make a call.
- **Judging:** 57% of the practice crowds went on to lag, so always betting against gets 57% right with no skill. Dan's calls are
  compared with the same calls dealt out at random, and need to beat 95% of those. Don't read much into it before about 100 calls.
- Three scores for every crowd shown: Dan, the computer riding all of them, and both, which rides only the ones Dan would ride.
- The same job runs the best Crowd version from section 5 live in the algo lab.

## 8. Changing a finished test

Dan's idea, 24 December 2026: at the bottom of every test, ask "why don't we change it like this", see with graphs why it would or
wouldn't work, and test it going forward.

- `adapt.py` reads the words into a changed version of the test and shows what's different. Anything it can't follow, or any number or
  market it didn't use, stops it. `adapt_run.py` runs it next to the original. `terminal/adapt_box.py` is the box.
- With nothing changed, all five give exactly the trades the original tests did. There's a test for that.
- Conditions on prices are read the evening before getting in. Random versions have to meet the same conditions, so the check is about the
  idea and not the condition. Emergency Fed meetings can't be avoided, because nobody knew. A stop is seen at a close and acted on at the next.
- The gap from the original is judged quarter by quarter, side by side, because the two versions share most of their trades.
- "Does it need that exact number?" shows the settings either side. Each one shown counts as a try, because Dan has seen it.
- A trend on a new market stops at the end of 2019 and also has to beat just holding, for its risk. 100 days on the S&P 500, only buying,
  clears the bar at 0.50% a month, but holding made 0.59% before dividends. So the trend gives a smoother ride, not more money.
- No sealed year opens from this box. Something that clears the bar still needs its fair test written down here first.
- "Run it from today" saves the version and the date to Dan's account. Only trades that start after that day count. It works for ideas typed
  in the lab too. The daily job logs every share's crowds under all 30 settings in `crowd_days.jsonl`, so changed crowd versions can be
  followed. Gilt auctions can't be, because there's no live list.
- Seven more ways of getting off a crowd were added to the stored rides for this. They weren't part of the crowd test.

## 9. Simple momentum, and you vs the rule

Dan's idea, 25 December 2026, from a momentum video: buy once a rise is big enough, sell once a fall is, but with a person who can
say no. `simple.py` is the rule, `scripts/run_simple.py` the test, `views/simple.py` the page.

Rules, written before running anything:

- **Momentum** is the price now against 252 trading days ago (a year). That length comes from Moskowitz, Ooi and Pedersen (2012) and
  not from our results.
- **The line** is half a normal year's move, worked out from the last 252 daily moves. So it means the same in gas as in gold.
- Buy at or above the line, sell at or below minus the line. In between, keep what you have. Seen at one close, traded at the next.
- Every trade is sized when it starts so that a normal month's move is worth 1,000 pounds, using the last 60 days. Costs are 0.05% each way.
- The same 13 commodities as section 4. Build years to the end of 2014, mock 2015 to 2019, final 2020 onwards.
- **To pass the build years:** make money after costs, beat 95% of 1,000 versions with the same trades shifted to random dates, and have
  under a 5% chance of no real profit, resampling whole quarters. Only a pass opens the mock years. If it fails, stop.
- For information only, build years: looking back 21, 63, 126 and 252 days, with lines of 0.25, 0.5 and 1. The best of these is not a result,
  because picking it afterwards is how you fool yourself.
- **The game** uses only build-year signals, with the market and dates hidden. Dan takes or skips each one and can get out early.
  His picks are compared with the same number of picks at random, and his exits with the rule's.

Known problem, before running: Yahoo joins one futures contract to the next without adjusting for the gap between them. Those gaps count
as profit or loss here and wouldn't in real life. It matters most for natural gas and live cattle.

Result, run once on 25 December 2026 (136 trades, build years): **failed.**

- **Corrected on 2 January 2027: it beat 99% of shifted versions, not 89%.** Some of them could see the future (section 12). It still failed, because of the 15% below.
- It made 191,773 pounds after costs, but beat only 89% of shifted versions (needed 95%), with a 15% chance of no real profit (needed
  under 5%). So the mock and final years stay shut for this idea.
- 36% of trades made money. The typical one lost 859 pounds and the best five made 167,264 between them. The worst fall was 194,853.
- Buying and holding the same markets made 339,509.
- All 12 settings made money. That's encouraging, but none of the other 11 was checked against luck.
- The game has 128 of these signals. The other eight were already past the line on the first day, so nobody could have seen them cross.
- The Live tab never shows what the rule would have made between 2015 and the day an account opens.

### Running out of steam, 25 December 2026

After playing the game Dan thought the signals were good and the exits were where it went wrong. He wanted something that keeps calculating
while he's in a trade, based on the move itself and not on what other trades did.

A look at the 128 game trades came first: 69% were up 1,000 pounds or more at some point, but 38% finished in profit.

Written before testing any version of this:

- **Pace now** is the average move a month over the last 63 trading days. **Usual pace** is the same over 252. Both in the trade's direction.
- **Out of steam:** pace now is zero or less. **Building:** at least the usual pace. **Slowing:** anything in between.
- **The test:** get out at the close after the first out-of-steam reading, or with the rule if that's sooner, and don't get back in. The same
  128 trades. To pass it has to make more than the rule, and beat 95% of 5,000 versions that get out as early but on the wrong trades
  (the share of each trade held is shuffled between trades).
- One version, run once. It's shown in the game whatever the result, because it's there to inform Dan and not to decide.
- **In the game:** shown on a random 64 of the 128 signals, fixed in advance. His exits are scored with and without it. Calls made before this
  was added don't count for that comparison.

Result, run once on 25 December 2026: **failed badly as an automatic exit.**

- It made 44,494 pounds against the rule's 205,787, and beat almost none of the shuffled versions (0.06%, needed 95%).
- It was better on 65% of the 124 trades it left early. 45% of trades made money instead of 38%, and the worst loss was 2,835 instead of 5,218.
- But it left all five of the rule's biggest winners early. They made 167,264 with the rule and about nothing with this. Big moves rest on the way.
- Don't tune the 63 days on these trades now. A new version needs its own rules written here and different data.

Sliders, Dan's idea, 25 December 2026: the line (0.1 to 1.5) and how slow counts as out of steam (-50% to 75% of the usual pace).

- They change the practice game, and a fake money account takes them when it opens. Both tests above keep the standard 0.5 and 0%.
- A different line gives different signals, so each line keeps its own score. The signal on screen goes to the back when a setting changes,
  because he may have seen how it goes.
- Every setting looked at counts as a try, starting from the three lines already shown on the test tab. The bar is 1 minus 5% over the tries.
- Anything that clears it still needs its rules written here and a test on 2015 onwards, once.

Sell half and take profit, Dan's ideas, 25 December 2026, practice game only:

- He was winning a lot (11 of 13) and often took a profit as soon as he had one. A quick look at 0.65 and 40% tried six profit targets, with
  and without the steam exit. Lower targets won more often and mostly made less. That was a look around, not a test.
- **Sell half** gets half out at the next close, once a trade. Both halves have the same entry, so comparing them shows whether taking
  profit early helps him.
- **Take profit** is off by default. It sees the profit at one close and gets out of everything at the next, like every other exit here.

**Fake money in real time (`paper.py`), Dan's idea, 26 December 2026.** It replaces the first version of the Live tab.

- Two accounts open together with the same pot. The rule joins all 13 trades it's already in, then takes every new signal. Dan's takes only
  what he picks, and he can sell half or get out early. The rule changing its mind always closes his trade too.
- Settings, pot and fee are fixed when it opens. Starting again is allowed, but it shows which attempt this is.
- Each trade is sized so a normal month's move is worth 0.25% of the starting pot. At that size the rule's worst fall before 2015 would have
  been about half the pot.
- Costs: the fee he picks on every order, 0.05% each way, and 3% a year of the position's size for holding it. The 3% is a guess.
- It trades in real time, because Dan wanted it like real life. An order goes through at the first price published after it, from 5-minute
  bars. The feed is about ten minutes behind for shares and can be over an hour behind for US futures, so an order waits for the feed to reach it and nobody can use a price already gone. If the
  market is shut it goes through when it opens.
- The signal and the take profit are still judged on daily closes, like the practice game. Their orders go in at 11pm UTC that day.
- Order prices are saved once known, because the 5-minute prices it loads only go back 10 days and hourly ones 60. If nobody opens the page for longer
  than that, the next daily close is used. Everything else is worked out again from published prices.
- Futures follow one real delivery month (Dan's choice, 30 December 2026), because Yahoo's own series flipped live cattle between two months 27
  times in three weeks, about £10 a flip on a normal trade. contracts.py has a fixed timetable. On the roll day a trade sells the old month and
  buys the next at that day's closes, keeps the same pounds, and pays 0.05% each way with no fee. The rule's signals and trade sizes still use
  the series it was tested on. Accounts opened before this keep the old way until Dan presses the button, and finished trades never change.
- Trade ideas on commodities do the same (30 December 2026). Entry, target and stop move at a roll by the gap between the two closes. Ideas from
  before this change only when Dan presses the button, and closed ones only if he reopens them.
- data/contracts.csv keeps each contract's closes, highs and lows, because Yahoo deletes old ones. scripts/update_contracts.py adds to it every weekday night.
- Real contracts also come in fixed sizes, often far bigger than these.
- Estimates (estimate.py) move the last real price by a matching fund, for looking at only. Nothing in the account uses them.
- A take profit in a future also has to be there on the prices through the day, not just the daily close (30 December 2026). The two can
  be different delivery months for a few days, which could close a losing trade as if it had hit its target. Exits already made stay.

Equities and bonds, Dan's idea, 27 December 2026. Written before seeing any result:

- Added to the same account: S&P 500, Nasdaq 100, Russell 2000, FTSE 100, DAX, Nikkei 225, US 10-year, US 30-year and UK gilts. That makes 22 markets.
- Same rule, sizing and costs. We have never tested it on these, and the account isn't a test either. It's a live look.
- The rule joins them at 2pm UTC on Sunday 27 December, or when the account opens if that's later. Every market was shut, so an account opened
  before then gets the same first prices as one opened after.
- FTSE 100, DAX and UK gilts are funds, because Yahoo has no futures for them. All three reinvest what they pay out. Funds that pay it out would
  look like they'd lost money on that day. They only trade in the daytime.
- US 2-year and 5-year are left out. They move so little that the position would be big enough for the 3% holding cost to eat much of a normal
  month's move. It still costs about £4 a month on the US 10-year, against £25 for a normal month.
- More trades at the same size means more at risk in total, and the six equity markets often fall together.
- Moves in the exchange rate are ignored, as they already were for commodities.

Its own page, Dan's idea, 27 December 2026 (`views/trading.py`):

- Settings can change freely until he locks them in. Trading only opens after that, and they stay fixed until he ends the simulation. The clock
  for both accounts starts at the lock. An account from before this counts as locked if he'd taken a trade in it.
- Trade size is now a setting, from 0.1% to 0.5% of the pot for a normal month's move. The page shows what the rule's worst fall before 2015
  (194,853 pounds at 1,000 a normal month) would be at that size. At 0.5% that's nearly the whole pot, so it doesn't go higher.
- He can join a trade after skipping it, or get back in after getting out, while the rule is still in it. It goes through at the next price like
  any other order, so it can't use a price that's gone.
- Every ended simulation where he traded is kept with its settings. The more there are, the more likely one looks good by luck.

Shares, own ideas and company bonds, Dan's idea, 27 December 2026. Written before seeing what the rule says on any of them:

- **Shares:** Moderna was his pick. Merck is its partner on the cancer vaccine. Eli Lilly, AstraZeneca, GSK, Nvidia, Tesla, Apple, JPMorgan and Shell are
  there because they're well known and have different stories, and PPH and XBI cover pharma and biotech as a whole. He can add up to ten more. Both
  accounts get those from the moment they're added, so adding one that has already gone up gives nobody that gain.
- **Own ideas:** he can buy or sell any market whatever the rule says, once he's written why. One at a time in each market. Same sizing and costs. The rule
  can't close them. "Your judgement" is still only his picks from the rule's trades less the rule, and his own ideas have their own total.
- **Company bonds:** LQDA.L and IHYA.L, which hold US investment grade and high yield bonds and reinvest what they pay.
- **Splits and dividends:** Yahoo rewrites a share's earlier prices after either, so a kept order price for a share is saved with a close from five days
  earlier and moves by as much as that close does. So a buyer gets the dividend and a seller pays it. On the chart it shows up a little early, because
  prices through the day aren't rewritten.
- Sizing uses the last 60 days, so it can't see a trial result coming. Moderna rose 177% on 19 August 2026. The page shows the biggest day of the last year.
- There are now 36 markets, and half of them are shares or share indexes, which often fall together.

Big movers and search, Dan's idea, 27 December 2026 (`movers.py`, `scripts/update_movers.py`):

- Equities and shares are one section now. It opens on big movers, then search, then his own list.
- Every weekday night the rule runs on everything in the S&P 500, S&P 400, FTSE 100 and FTSE 250, using today's members from Wikipedia. The result is saved for
  every signal line, so the page can show whichever one he locked in. This is a list to choose from, not a test. Nothing about it says the rule works on shares.
- **Left out:** under 600 days of prices, a day more than five times up or down in the last year or so (nearly always a bad price), or a normal month under 1%
  (usually being bought out, so the price is stuck and the trade would be huge).
- **Wrong closes:** on 21 December 2026 Yahoo had over twenty London investment trusts 20% to 55% too high for one day, which gave fake signals. A close that jumps
  more than 10% and six times a normal day, and comes back the next day, is dropped. The account's own share prices get the same treatment. The newest close
  can't be checked until the next one.
- **Fair to the rule:** if he takes the rule's trade in a company he found, the rule's account joins at the same moment. If it's his own idea, the rule stays
  out. So "your judgement" shows how well he gets out of those, not how well he chose them. His choices show up in what his picks made.
- The biggest movers are the ones that have already gone furthest, and out of 1,200 some will be there by luck.
- Up to 30 companies a simulation, because their prices load every minute.

Analyst label and running score, Dan's idea, 27 December 2026 (`analysts.py`). Written before there were any results:

- **Why:** a price can climb on hype. If analysts are raising their profit forecasts too, there may be a real reason. Mentions on Reddit or X mostly follow the price,
  so they'd confirm nearly everything, and the Crowd test in section 5 failed.
- **Label:** the average forecast for next year's profit now against 90 days ago, from Yahoo. More than 2% the same way as the signal is backed. Flat or the other way is
  not backed. Under 3 analysts, a zero, or a forecast that more than doubles or halves between two readings is no data. RH, Lennar and KB Home all "fell" over 50% in a week in
  December 2026, which looks like bad data.
- **It changes nothing else.** Signals, trades and the rule's account ignore it.
- **Running score:** every new signal at the standard 0.5 line is saved in `data/signals.json` with that night's label, which never changes. Each is measured from the next
  close, after 21 and 63 trading days, against the middle company in the same country. For a sell, falling behind counts as good. Costs are left out.
- A signal is dropped only if the close that caused it turns out to be a wrong price.
- **Weak spots:** analysts often raise forecasts because the price rose, so the label isn't fully separate evidence. Signals also come in bunches, so 100 of them is
  worth fewer than 100 separate tests.

A page for every market, Dan's idea, 28 December 2026:

- Tapping any row opens that market's page: what the rule says, a chart with its signals, the checks, how to trade it, and past signals with how each one went.
- The sentence at the top puts the signal, steam and analysts together in words. It isn't a score and it changes nothing.
- **Commodities leave out how past signals went.** Those results since 2015 are being saved for a final test, so the page only lists the last year's signals.
- Equities and bonds do show them, up to ten years back. So a future test of the rule on those can't treat these years as unseen. It would need new data.
- A few signals on one company is mostly luck, and he'll tend to notice the ones where it went well. The page says so.

New companies and trade size, Dan's ideas, 28 December 2026:

- **Too new:** a company with under 600 closes now has a page with its price, chart and moves so far. The rule says nothing about it, even between 253 and 600 closes
  when a number could be worked out. He can trade his own view once there are 61 closes, because the size comes from the last 60 daily moves.
- **Size:** each trade of his can be half, normal, double or triple. Normal is what was locked in, and it's the default every time. The rule is always on normal.
- Take profit scales with the size, so it needs about the same price move whatever he picks.
- **Scored apart:** "your judgement" is his picks as if every one was normal size, less the rule. "Your sizing" is what going smaller or bigger added or lost, on picks and
  own ideas. Without that, one lucky triple would look like good picking.
- Trades from before this count as normal size.

Rechecking every signal, Dan's idea, 28 December 2026. Written before seeing any result:

- **Why:** the rule only gets out when the opposite signal comes, so a buy can outlive the move that caused it. Dan's was live cattle: a buy from years ago, with the
  price down over the last year. The page called it "still going strong", because a slightly better three months beat a slightly worse year.
- **Gone:** the last year is flat or against the trade. **Flipped:** the last three months are too. Otherwise it's Building, Slowing or Out of steam as before.
- Worked out after every daily close, for every signal. His own ideas are left out, because they don't have to be about momentum.
- **It's a prompt and never gets him out.** The rule and its account don't change. Out of steam failed badly as an automatic exit, and this hasn't been tested as one.
  It isn't tested on the game's trades either, because those have been used too many times.
- **Running score, from when each account opens:** the rule's own trades, if it got out at the first close where the year was against them. Ones already gone when it joined are
  skipped. Once out, it stays out until the next signal. Don't read much into it before 30 trades have been changed.
- `simple.reading`, the practice game and the steam test are unchanged.

Phone alerts, Dan's idea, 29 December 2026 (`alerts.py`):

- Checked once a day, on closing prices, because that's all the rule uses. One message at most, and none if nothing changed.
- **What counts:** the momentum has gone or flipped on a trade he took with the rule, the rule or his take profit has closed a trade, or a new signal in the usual markets
  or a share he's added with the rule. Big movers are left out, because there would be too many to pay attention to.
- Gone is said once and flipped once for each trade. They only count as news again after the momentum has been back for 21 days.
- If the momentum had already gone when he took the trade, that isn't news. Trades he closes himself aren't either.
- The first check always sends a message, to show it works.

**RECHECK LATER: blending the two.** On hold since 27 December 2026.

- **When:** once 100 backed and 100 not backed signals have done three months. The Score page says so when it happens. At about 70 new signals a month, that's
  likely to be the second half of 2027.
- **The idea:** let the label change how big a move is needed. For a buy, something like 0.40 if forecasts are rising, 0.50 if flat and 0.65 if falling. Flipped for a sell.
  Those are examples, not settings to use.
- **Only go ahead if** the backed ones beat the others by at least 2 points over three months, and the gap is more than twice its standard error with signals from the same
  week counted together. If not, keep the label for information, or drop it.
- **Then** pick the numbers on the signals saved so far, and test them on ones that come afterwards.

## 10. New momentum weights (finished: failed)

Dan's idea, 2 January 2027. He wanted each day in the year weighted differently, with less on the newest days, and the weights chosen without
overfitting. `weights.py` is the rule, `scripts/run_weights.py` the test, `views/weights.py` the page. The old rule in section 9 doesn't change.

**Why:** in section 9 every day of the last year counts the same and then drops to nothing. So an old day leaving can cause a signal. That mattered more
than the new day in 73 of the 128 signals in the practice game. One huge day can also look like a trend.

Rules, written before running anything:

- **Weights:** a day's weight is a slow fade minus a quick one. The slow one halves every 87 trading days and the quick one every 10. So today counts for
  nothing, the weight peaks about 35 trading days back, and then it fades with no edge to fall off.
- **Cap:** a day counts as at most four normal days. A normal day is the standard deviation of the 252 daily moves before it (at least 60 of them).
- **Strength:** the weighted sum of the capped moves, divided by a normal day and by the square root of the sum of the squared weights. So 1 still means a
  normal move, whatever the market. Here a normal day is the standard deviation of the last 252 capped moves. It starts after 252 moves, like the old rule.
- **Everything else is section 9's:** a line of 0.5, hold until the opposite signal, seen at one close and traded at the next, a normal month worth 1,000
  pounds, 0.05% each way, the same 13 commodities and the same stored prices.
- **Where the numbers come from:** 87 gives a plain fade the same average age and the same noise as an equal-weighted year. 10 plays down the last two
  weeks or so, and is a judgement. With a cap of four, one day can add about 0.40 at most, which is under the line. None of them came from results.
- **To pass the build years (to the end of 2014):** the same as section 9. Make money after costs, beat 95% of 1,000 versions with the same trades
  shifted to random dates, and have under a 5% chance of no real profit, resampling whole quarters. One version, run once.
- **For information only:** a slow fade of 60, 87 and 120 with a quick one of 5, 10 and 20. This is to see if the result depends on the exact numbers. We
  don't switch to whichever did best.
- **If it passes,** it gets one go at 2015 onwards, which is still closed, with its rules written here first. **If it fails,** 2015 onwards stays closed for
  it, and the old rule stays as it is.

What had been seen before writing this: these years have been used a lot. The old rule's results, 12 settings of it and the sliders are all known, and
today we looked at how its strength behaved and at oil from 2007 to 2014. Nothing with the new weights had been run on real prices. So a pass here is weak
evidence, and only earns the test on later years.

The weights were tried on made-up markets first. Where trends halve in six months, a plain fade of 87 had a Sharpe ratio of 0.47, this one 0.46 and the old
rule's weights 0.43. Picking the best fade on each made-up history looked like 0.54 and was really worth 0.42, which is why we aren't searching for one.

Result, run once on 2 January 2027 (115 trades, build years): **failed.**

- **Corrected the same day: it beat 63% of shifted versions, not 37%.** Some of them could see the future (section 12). It still failed both marks.
- It made 86,342 pounds after costs, but beat only 37% of shifted versions (needed 95%), with a 30% chance of no real profit (needed under 5%).
  Random dates did better than it more often than not. So 2015 onwards stays shut for this idea, and the old rule stays.
- The old rule made 191,773 on the same years. Resampling whole quarters, the new one came out behind in over 99% of them, so that gap probably isn't luck.
- 35% of trades made money. The typical one lost 1,285 pounds and the best five made 136,099 between them. The worst fall was 204,016.
- **It wasn't earlier.** Of 96 signals the two share, the new one came a middle 2.5 trading days later. On a smooth made-up trend it had been about four weeks sooner.
- One trade was a third of the gap. The old rule bought copper in October 2002 and made 76,143. The new one bought it in January 2003 and made 42,246.
- All nine settings around it made money, from 86,014 to 150,743, and all nine made less than the old rule. So it isn't just the exact numbers. Don't pick one of them now.
- Lesson: fixing something that looks wrong on paper doesn't have to make money. The made-up markets said the new weights were slightly better, because we'd
  made up how long trends last.
- The running order below is unchanged, since none of it needs the new weights.

### What comes after it

Agreed with Dan on 2 January 2027, in this order. All of these are readings. None of them changes a trade.

1. **Volatility warning.** The last month's volatility against the last year's. Wild is 1.5 times or more. "Careful" if the last three months are going the
   trade's way, and "don't trade this one right now" if they're against it. Later, see if a hidden Markov model picks out bad signals any better.
2. **Rule health.** A running tally (CUSUM) of how new signals do, with an early look after 5 days and an alarm only if the one-month results agree.
   The idea is from Sanderink (2026), arXiv:2611.27992.
3. **Steady or jumpy.** Whether a move came from lots of small days or a few big ones, after Da, Gurun and Warachka (2014). Jumpy probably means late.
   Scores are kept by that and by how many analysts cover the company.
4. **News speed.** How long a group of similar companies takes to price in news, nudged towards a company's own record as it builds up. Measured on
   older years and checked on later ones.

They feed one reading, "Where are we in the move?", with the pace and the backed label.

- **Dropped: fair value.** Over the 90 days to 31 December 2026, changes in profit forecasts explained under 1% of how 1,081 companies moved against their market.
  So the part forecasts don't explain is nearly all of the move, and calling that "stretch" would be momentum under another name.
- **Parked:** forced selling (such as index changes) and GPU futures.

## 11. Readings around the momentum rule

Built 2 January 2027, after section 10 failed, from the running order at the end of it. `stage.py` reads one market, `speed.py` works out how fast news
gets priced in, `health.py` watches the rule, and the Sharpe ratios are in `paper.py`. Written before seeing any of them on real prices, apart from how
often volatility is 1.5 times normal, which was counted that morning.

**None of these opens, closes or sizes a trade, and the rule's account ignores them.** They can't turn section 9's fail into a pass.

- **Volatility warning.** The standard deviation of the last 21 daily moves against the last 252. Wild is 1.5 times or more. If the last three months are
  going the signal's way it says careful. If they're flat or against it, it says not to trade this one right now.
- **Steady or jumpy.** A jump is a day of more than three normal days, where normal is the 252 moves before it. Jumpy means jumps made half or more of the
  last year's move in the signal's direction. Steady is anything less. It says nothing once the year is against the signal. The idea is from Da, Gurun and
  Warachka (2014). Their measure ranks companies against each other, and this one works on a single market.
- **News speed,** companies only:
  - A big news day is a move of more than three normal days against the middle company in the same country. We don't have results dates for every company,
    so news that didn't move the price is missed, and so is a slow drip.
  - For each one: how far the company carried on in the same direction, against the same middle company, after 1, 5, 10, 20, 40 and 60 trading days.
  - Companies are grouped by country, and by whether 10 or more analysts cover them today. Errors are worked out from whole months, because news bunches up.
  - A group counts as slow only if it kept going over 60 days by at least two standard errors in the older half of the years, and by at least 1.65 in the
    newer half. Otherwise its news counts as priced in on the day.
  - A company's own record is blended in by n / (n + k), where n is its news days and k is how noisy one is next to how much companies really differ.
    k is measured, and if companies can't be told apart they all get their group's.
  - The time it takes is the first of those days when 90% of the average move is in.
  - **Weak spots:** today's members and today's analyst counts are used for past years, so companies that shrank or failed are missing.
- **Where are we in the move?** The first of these that fits:
  1. **Over:** the last year is flat or against the signal (Gone or Flipped in section 9).
  2. **Turning:** out of steam.
  3. **Late:** the signal is over a year old, or it's jumpy and its last big news is already priced in. Without a news speed, jumpy is enough.
     The year is from Moskowitz, Ooi and Pedersen (2012), who found momentum lasts about that long.
  4. **Early:** the signal is no more than 21 trading days old, steady, and building.
  5. **Riding it:** anything else.
- **Rule health.** Each new signal on the nightly companies is measured after 5 trading days and 21, against the middle company in the same country, in units
  of how much that company normally moves. Signals from the same week count as one reading, allowing for how much they move together.
  - A running tally (CUSUM) adds up weeks that did worse than nothing. Each week it goes up by minus the reading, less 0.25, and never below zero.
  - The alarm line is set on made-up results where the rule has no edge, so a false alarm comes about once every three years.
  - **Struggling** needs the 5-day tally over the line and the one-month results since it began rising to be below zero too. With only the first, it's **Watch**.
    Under 12 weeks it's **Too early**.
  - We don't know what normal is for this rule on shares, so it can only say it's doing worse than picking companies at random.
- **Scores.** From now on every new signal is saved with its shape, its analyst count and its normal month. Steady is scored against jumpy, and well covered
  against less covered, like the analyst label. Each needs 100 finished on both sides before it means anything.
- **Sharpe ratio,** in the trading account: the average daily change in the account over its standard deviation, times the square root of 252. Days with
  nothing on count. Interest isn't taken off. It's shown with a 95% range, which is about plus or minus 2 over the square root of the years, and only after
  21 trading days.

What came out, 2 January 2027:

- **News speed: big news is in the price on the day, in every group.** 45,802 news days on 1,231 companies since March 2017. The average was 7% to 8% on the day. Over the next 60
  trading days companies then went 0.4% to 1.1% the *other* way, which is close to nothing. Companies couldn't be told apart, so none has a speed of its own. Dan had
  worried markets are too quick for us now, and for one-off news he was right. So for now a jumpy signal always reads Late.
- This looked back over shares from 2017 to 2026, so a future test of the rule on shares can't treat those years as unseen.
- **Rule health:** the alarm line is 5.1. How noisy one signal is, and how alike signals in the same week are, came from 8,037 past signals on these companies. Their average was taken
  off first, so we still haven't looked at whether the rule made money on shares. One signal counts as at most six normal moves.
- On 31 December, 428 of the 1,231 companies were jumpy over the last year and 1.3% were wild.
- data/movers.json was filled in by hand once with the new columns, from the same closes. The nightly job does it from now on, and measures news speed again every 30 days.

## 12. Steady risk, a new exit and more markets (finished: close, but failed)

Agreed with Dan on 2 January 2027. `steady.py` has the rules, `scripts/run_steady.py` the test.

**Why:** section 9's rule sizes a trade when it gets in and never again. A normal month was meant to be worth 1,000 pounds. On the commodities before 2015, copper bought in October
2002 was worth 19,219 a normal month by July 2006. The whole account had the most at stake in April 2008, a month after its profits peaked, and then had its worst fall. It was also in trades with the
year against them on 11% of days, which lost 18,086 altogether. Those came from looking at years we'd already used, so they're reasons to test and not results.

Rules, written before running anything on the new markets:

- **Signals** are section 9's: strength over 252 trading days, a line of 0.5, seen at one close and traded at the next.
- **Two changes, each on or off,** which makes four versions: Old rule, Steady risk, New exit, Both.
  - **Steady risk:** at the last close of each calendar month, work out the size a new trade would get (1,000 pounds over a normal month's move from the last 60 days). If what the
    trade is worth at that close is more than 25% away from it, change to that size at the next close. Not if the trade is closing then anyway. Pay 0.05% of the pounds bought or sold.
    The last close in the data doesn't count as a month end.
  - **New exit:** once the last year is flat or against the trade, get out at the next close. Stay out until strength is past the line again, on either side.
- **Everything else is section 9's:** the first size, 0.05% each way, and the last trade closed at the final price.
- **Markets:** 20 this rule has never been run on before 2015.
  - Currencies against the dollar (futures): euro, pound, yen, Australian dollar, Canadian dollar, Swiss franc, New Zealand dollar, Mexican peso.
  - US government bonds: 2, 5, 10 and 20 year (changed before running, see below).
  - Shares: S&P 500 and Nasdaq 100 (futures), and the Nikkei 225, FTSE 100, DAX, CAC 40, Hang Seng and Russell 2000 (the indexes themselves).
- **Years:** January 2000, or when its prices start, to the end of 2014. Nothing later is downloaded into the stored prices. Starting in 2000 keeps the indexes near the futures' years.
- **Bad prices** are dropped with movers.tidy. Nothing else is changed by hand. Anything odd is written down here.
- **The winner** is the version with the best Sharpe ratio on the 20 markets added together (monthly pounds, average over standard deviation, times the square root of 12).
- **To pass, the winner needs all three:**
  1. To make money after costs.
  2. To beat 95% of 5,000 random versions, by Sharpe ratio. Each random version moves every market's sides to random dates, the way section 9 does, runs all four versions on them, and
     keeps its own best. So picking the winner is allowed for. A market's four versions are all moved by the same number of days.
  3. Under a 5% chance of being luck. Resample whole quarters 10,000 times, all four versions and all markets together, after taking each version's own average off. It's the share of
     times the best of the four gets a quarterly average over standard deviation as good as the real winner's.
- **For information only:** each version on its own, by kind of market, how much each change added to the Sharpe ratio with a 95% range, and the four versions on section 9's commodities and
  on all 33 markets. The commodities have been used too much to count.
- **If it passes,** it gets one go at 2015 onwards on all 33 markets, and only when Dan says so. **If it fails,** 2015 onwards stays closed and the rule stays as it is.
- **Checking:** the code is written twice from these rules, by two agents who don't see each other's. They have to agree to the pound before the result counts.

**Changes to the data, made on 2 January 2027 before running anything on it.** The agent checking the prices found these. It didn't work out any signals or profits.

- **Bonds come from yields instead of futures.** Yahoo's bond futures drop each time one contract replaces the next. On the 10-year that adds up to about 43% between 2001 and 2014. It's a
  downtrend that nobody could have made money from, and it would have paid the rule for selling bonds. So each bond is the price change and interest from the Fed's daily yields, less the
  Fed funds rate for borrowing the money, like the gilts in section 1. The fourth bond is the 20-year, because the Fed has no 30-year yield from 2002 to 2006.
- **Currencies start in January 2002, and the peso in November 2002.** Before that Yahoo has about one close a week for most of them, and the early yen and peso prices are for a contract
  months away.
- **Left alone:** one wrong close in the Australian dollar (26 December 2008, about 5% too high for a day) and one in the Nasdaq (8 December 2000, about 5% too low). tidy only looks for jumps
  over 10%, and the rules say nothing else gets changed by hand. The peso and the 10-year had some gaps in 2008, and the peso's remain, so its month end comes early twice.

**A change to the random versions, made on 2 January 2027 before running anything.** The agent writing the second copy found this, and it was checked with the app's own code.

- A random version moves the trades to other dates, and whatever goes off the end comes back round to the beginning. So a move of nearly the full length is really a small move *earlier*,
  and a trade moved a few months earlier is on during the very move that caused it. On made-up random prices those made 30,000 to 39,000 pounds a market out of nothing. Every other move made
  about nothing. With 20 markets, most random versions would have had at least one.
- So a market's sides now move at least 253 trading days later, and never end up less than 316 earlier. Nothing else changes.
- On 300 sets of 20 made-up markets with nothing to find, which move together in groups and where shares drift up, this whole test passes 3.3% of the time. Separately, the second mark passes 6.3%
  and the third 9.7%. So the marks stay as they are, and only passing all of them means anything.
- **Sections 9 and 10 used the old random versions,** so the share of them each rule beat was too low. They're worked out again below section 12's result.

Known problems, before running: the four bonds move almost as one, and so do some of the share indexes, so this is far fewer than 20 separate bets. Yahoo joins futures without
adjusting for the gap, which leaves out some of what a real bond or currency trade would earn or pay. The indexes leave out dividends and the cost of borrowing (the DAX includes dividends).
0.05% is far more than it costs to trade 2-year bonds, so that one is penalised.

Result, run once on 2 January 2027 (20 new markets, 14 years to the end of 2014): **failed, narrowly.**

| Version | Sharpe | Made | Worst fall | Trades |
| --- | --- | --- | --- | --- |
| Old rule | 0.60 | 300,499 | 100,600 | 172 |
| Steady risk | 0.61 | 255,245 | 90,369 | 172 |
| New exit | 0.62 | 300,456 | 86,003 | 288 |
| **Both (best)** | 0.64 | 263,618 | 78,125 | 288 |

- **Both** made money, and had a 2.1% chance of being luck (needed under 5%). But it beat 90.3% of random versions and needed 95%. So 2015 onwards stays closed.
- **The changes weren't shown to help.** Both added 0.05 to the Sharpe ratio, and the real figure could be anywhere from -0.18 to +0.28.
- They did cut the worst fall. On all 33 markets it went from 219,857 to 95,749, and the Sharpe ratio from 0.53 to 0.68. But the 13 commodities gave us the ideas, so that flatters them.
- **The surprise was the old rule.** Nothing about it was changed, and on markets it had never seen it had a Sharpe ratio of 0.60, against 0.29 on commodities. On section 9's own marks it would have passed
  there: more than all 1,000 random versions by pounds made, and a 1.6% chance of no real profit. By Sharpe ratio, against random versions of itself alone, it beat 92%. That was worked out afterwards
  for information, so it isn't a pass.
- Most of it came from buying: 321,578 from buys and -21,079 from sells. It was better before 2008 (0.82) than from 2008 on (0.34). Leaving out 2008 made little difference (0.57).
- The second copy of the code matched every version's daily pounds and Sharpe ratio. Its own random versions gave 91% on 600 sets, and its own resampling 1.8%.
- A test was failing when this was run, because it still drew its dates the old way. Only the test was wrong. It's been fixed, and the result doesn't change.
- The bonds worked out from yields made about 0.3 to 0.6 percentage points a year more than real bond funds, partly because funds charge fees. Small, but it helps buyers of bonds.

**On a 10,000 pound pot, worked out afterwards.** The same 20 markets at the trading account's normal size, a year, from February 2001 to 2014:

| Costs | Old rule | Both |
| --- | --- | --- |
| As tested | 543 | 476 |
| And 2 pounds an order | 494 | 330 |
| And 1% a year to hold positions | 288 | 142 |
| And 3% a year, the trading account's guess | -125 | -234 |

- So "Both" isn't offered in the trading account. It places 73 orders a year against 24, and on a small pot the fees cost more than the smoother ride is worth.
- Resizing took 48,000 pounds off the 81 winning trades and saved 3,000 on the 91 losing ones. The new exit made no difference overall, and 116 of its 268 exits went back in the same way.
- The cost of holding decides whether this could ever be real money. The old rule breaks even at about 2.4% a year. **To do:** find what a small account really pays, and replace the 3% guess.

What this means for later: having more kinds of market helped more than any change to the rule has. The next honest evidence has to come from new prices, which is what the trading account collects.

## 13. The old rule with a safety limit

Agreed with Dan on 2 January 2027, after section 12. `limit.py` has the rule, `scripts/run_limit.py` the test.

**Why:** resizing every month trimmed the winners, which cost 48,000 pounds on section 12's markets and saved 3,000 on the losers. But never resizing let one copper trade grow to 19 times its
normal risk. So leave trades alone until they get really big, and then cap them.

**What it costs to hold, looked up the same day.** The trading account's 3% is about right for the kind of bet a small pot can make, and far too high for the other kind:

- **Daily spread bets** can be tiny, and have no fee to deal. IG charges 3.4% a year on top of interest, or 1.5% on currencies.
- **Dated bets and futures** have no yearly charge, only a wider spread, paid again each time one runs out. IG's FTSE one is 4 points wide, so about 0.2% a year. But the smallest is 50p a point on the FTSE, or
  about 5,000 pounds, and one pound a point on the S&P 500, or about 7,400. The rule's normal trade on a 10,000 pound pot is only about 600. The smallest S&P 500 future is about 37,000 dollars.

Rules, written before getting any of the new prices:

- **Signals, first size and dealing costs** are section 9's. Nothing about when to buy or sell changes.
- **The limit:** at the last close of each month, work out what a normal month's move would make or lose on the trade (what it's worth, times a normal month from the last 60 days). If that's more than
  3 times the 1,000 pounds it started with, cut it at the next close to exactly 3 times. It never makes a trade bigger. Same month ends and same exceptions as section 12.
  The 3 is a judgement. Settings of 2, 4 and 5 are shown for information, and we don't switch to one.
- **Holding cost:** 0.2% a year of what the trade is worth, every day it's on. That's the cheap way. The dear way (3.4%, or 1.5% for currencies) is shown for information.
- **Markets:** 20 that none of our rules have been run on.
  - Commodities (futures): heating oil, petrol, palladium, soybean oil, soybean meal, lean hogs, feeder cattle, Kansas wheat and oats.
  - Share indexes: Spain, Switzerland, Canada, Australia, Korea, the Netherlands, Sweden, Singapore and Taiwan.
  - Currencies against the dollar: Swedish krona and Norwegian krone, from the Fed's daily rates.
  - Brazil, India and Mexico are left out. Their interest rates were so high that an index going up says little, and we can't take the interest off properly.
- **Years:** January 2000, or when its prices start, to the end of 2014. movers.tidy, and nothing else by hand. If a market has under 1,000 closes it's dropped and not replaced.
- **Question 1, does the rule work on them?** The safety limit version has to do all three, after costs: make money, beat 95% of 2,000 random versions of itself by Sharpe ratio (section 12's fair
  shifts), and have under a 5% chance of being luck (10,000 resamples of whole quarters, with its average taken off first).
- **Question 2, is it better than the old rule?** After the same costs, all three: a worst fall at least 10% smaller, at least 90% of the profit, and a Sharpe ratio that isn't lower.
- **Lots of checks, for information only.** They test the one version many ways, instead of lots of versions one way: each half of the years, without 2008, without each market in turn, buys and sells apart,
  starting the month-end check on other days of the month, the dear holding cost, and all 48 markets. Also 2,000 made-up histories, each built from whole quarters and random markets, counting how often
  the limit has the smaller worst fall and the better Sharpe ratio.
- **What happens next:** 2015 onwards stays closed whatever the answer, until Dan decides to open it.

**A change to the markets, made on 2 January 2027 before running anything on them.** Five are left out for bad prices: petrol, palladium, soybean meal, lean hogs and oats. The cut-off is more than five
daily moves over 12%, a gap of over 30 days, or the same close more than ten days running. Most of the jumps are on the day one contract replaces the next, where the new one is a different season's price, so
nobody could have made or lost that money. That leaves 15 markets: four commodities, nine share indexes and two currencies. Sweden's index only starts in November 2008.

Known problems, before running: these 15 move partly with the 33 already used, and cover the same years, so they're a weaker test than section 12's. Dan and I already know that 2008 had big trends and
a big fall, which is just what a limit helps with.

Checked before running: on 160 sets of made-up markets with no trends, which move together like the real ones, question 1 passes 2.5% of the time and question 2 passes 8%.

Result, run once on 2 January 2027 (15 new markets, 14 years to the end of 2014): **passed both.**

| Version | Sharpe | Made | Worst fall | Trades | Cuts |
| --- | --- | --- | --- | --- | --- |
| Old rule | 0.48 | 211,374 | 125,512 | 137 | 0 |
| **Safety limit** | 0.57 | 232,643 | 91,886 | 137 | 29 |

- **Question 1:** it beat 99.1% of random versions, with a 1.7% chance of being luck. Worked out afterwards, the old rule would have passed this too (98.2% and 3.8%).
- **Question 2:** the worst fall was 27% smaller, it made 110% of the profit, and the Sharpe ratio was higher.
- **The big catch is that it's one event.** All 29 cuts were on nine trades, opened in 2003 to 2005, and made between 2004 and 2008. Without 2008 it made 233,291 against 238,938, so slightly less.
- **All the profit came before 2008.** From 2008 to 2014 the old rule lost 27,901 and the limit lost 986. On all 48 markets those were +27,103 and +136,326.
- The details don't matter much. Limits of 2, 4 and 5 had Sharpe ratios of 0.65, 0.53 and 0.51, and all had a smaller worst fall. Checking 5, 10 or 15 trading days earlier gave 0.57, 0.57 and 0.58.
  It was ahead whichever market was left out. 2 looks best, but we said we wouldn't switch, and it's closer to the steady risk version that failed.
- In the 2,000 made-up histories it had the smaller worst fall 85% of the time and the better Sharpe ratio 94%. They reuse the same boom, so they can't tell us about a different one.
- On all 48 markets (13, 20 and 15; this said 53 at first, by mistake): 757,404 against 672,808, a worst fall of 183,477 against 296,859, and 0.66 against 0.53. Most of those gave us the idea.
- Selling lost money again: -15,713, against +248,356 from buying.
- **Interest and dividends, worked out afterwards.** These index and currency prices leave them out, and a real bet wouldn't. With 3-month interest rates by country, and rough guesses at dividends, the limit makes
  204,331 (Sharpe 0.51, beats 97.6%, 3.3% luck) and the old rule 183,576 (0.42). It still passes both, by less.
- A second version of the sums, written separately, matched the totals, worst falls, Sharpe ratios and number of cuts.

**On a 10,000 pound pot, a year, worked out afterwards.** Same 15 markets, at the trading account's normal size:

| How it's held | Old rule | Safety limit |
| --- | --- | --- |
| Dated bets or futures (0.2%) | 375, worst fall 3,138 | 413, worst fall 2,297 |
| Daily spread bets (3.4%, or 1.5% for currencies) | 121, worst fall 4,441 | 166, worst fall 3,546 |

- **The snag is size.** The rule would want about 560 pounds of the FTSE, and the smallest dated bet is about 5,000. That needs a pot of about 90,000 for one normal trade, and about 160,000 for the S&P 500.
  So a small pot is stuck with the dear way, which takes more than half the profit.
- The trading account keeps its 3% for now, because changing it would rewrite the results of the one that's running.

What this means: the limit is the first change that passed, and it costs almost nothing. It hasn't been put in the trading account. The next real test is 2015 onwards, once, when Dan decides.

## 14. The final test: old rule or safety limit, 2015 to 2026

Dan asked for this on 2 January 2027, after section 13 passed. `scripts/fetch_final_prices.py` gets the prices and `scripts/run_final.py` runs it once.

Rules, written before getting any price from after 2014 for it:

- **Nothing changes in either rule.** Same signals, sizes, dealing costs, limit of 3 and holding cost of 0.2% a year as section 13.
- **Markets:** all 48 we've used: the 13 commodities, section 12's 20 and section 13's 15. Same sources, and bonds are worked out from yields the same way.
- **Years:** the first close of 2015 to the end of 2026. Each market gets the 252 closes before 2015 so the rule can read its first signal, and both rules start with nothing on.
- **Bad prices:** movers.tidy, which also leaves out closes of zero or below (US oil went negative on 20 April 2020). A market is left out, and not replaced, if it has a gap of over 30 days, the same close ten
  days running, or no close in December 2026. Section 13's rule about 12% jumps isn't used, because real moves in 2020 would break it.
- **Question 1, does the rule work?** The safety limit has to do all three: make money, beat 95% of 2,000 random versions by Sharpe ratio, and have under a 5% chance of being luck.
- **Question 2, is the limit better than the old rule?** All three: a worst fall at least 10% smaller, at least 90% of the profit, and a Sharpe ratio that isn't lower. If it never cuts anything, there's no answer.
- **What each answer means, decided now:**
  - Both pass: the limit goes in the app for new trading accounts, and the rule is called passed.
  - Only question 2: the limit can still go in, because it's safer, but the app has to say the rule didn't pass its final test.
  - Only question 1: the old rule stays.
  - Neither: the old rule stays, and its page says it failed.
- **For information only:** the old rule on the same marks, each year, each kind of market, the 13 commodities alone, buys and sells, without each market, the dear holding cost, and interest and dividends.
  Other limits aren't run, so there's nothing to be tempted by.
- **These years are then used up.** Any later change needs prices from after today.

Known before running:

- **A good rule could still fail.** Going by the old years alone, if it's as good as it was (Sharpe 0.74 on all 48) it would clear the luck mark 79% of the time. If it's half as good, only 36%. And a useless
  one would 7% of the time. The limit, if it's as useful as before, would pass question 2 63% of the time.
- **Not all of it is unseen.** Market pages in the app show past signals since 2015 for shares and bonds, and anyone knows roughly how markets went. Neither was used to pick the rule or the limit. The results for the
  13 commodities were kept hidden for this, so they're the cleanest part.

Result, run once on 2 January 2027 (all 48 markets, none left out, 12 years): **failed both questions.**

| Version | Sharpe | Made | Worst fall | Trades | Cuts | Beats | Luck |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Old rule | -0.03 | -25,149 | 330,464 | 506 | 0 | 24% | 54% |
| Safety limit | 0.01 | 8,178 | 337,442 | 506 | 91 | 50% | 48% |

- **Question 1:** the limit made almost nothing and did about as well as random dates. If the rule were still as good as it was before 2015, a result this bad would come up less than 1 time in 100. If it
  were half as good, about 1 time in 9.
- **Question 2:** the worst fall was slightly bigger. This one was a slow loss over 2016 to 2020, mostly lots of ordinary trades going wrong, and a limit on big winners can't help with that.
- **What changed:** 30% of trades won, against 43% before, and the average winner was smaller (5,107 against 6,551). Losers were about the same size. Trends were shorter and turned round more.
- **By kind (old, limit):** commodities -14,393 and 35,547, shares -16,610 and -25,116, bonds 64,982 and 56,994, currencies -59,127 and -59,247. Bonds were helped by 2022.
- **The 13 commodities kept hidden for this:** -59,795 and -15,800. So the cleanest part failed too.
- Buying made 189,857 and 231,354, and selling lost 215,006 and 223,176.
- With the dear holding cost both lost over 500,000. So daily spread bets would have been far worse.
- With interest and rough dividends counted: 15,132 and 48,281 (Sharpe 0.02 and 0.06). Still nowhere near passing.
- Leaving out any one market never took the limit's Sharpe ratio above 0.05.
- Worked out afterwards: buying all 48 markets once and holding made 581,740, with a Sharpe ratio of 0.42 before interest. So the rule was worse than doing nothing clever.
- A second version of the sums matched both totals to within 10 pounds, and the worst falls and cuts exactly.

**What happens now, as decided beforehand:** the limit doesn't go in the app, and the pages say the rule failed. The trading account carries on as practice. 2015 to 2026 is used up, so any change to this rule
needs prices from after today. Selling has lost money in every test, but dropping it now would be picking after seeing the answer, and would mostly be a bet that prices go up.

## 15. Getting in earlier, with the safety limit and a volatility check

Dan's idea, 2 January 2027, and the last test of this rule: get in much earlier, accept lots more trades, keep the safety limit, and use volatility. `early.py` has it, `scripts/run_early.py` runs it.

**The problem with testing it:** 2000 to 2026 is used up. Any version that looks good there could be the best of many lucky ones. So those years are practice, the marks allow for having 12 goes, and a winner still
has to pass on prices none of our rules have seen. Those are from before 2000.

Rules, written before running any of it:

- **Six ways in,** each on the same strength measure: the old rule (252 days, line at 0.5), a lower line (252 days, 0.25), no line (252 days, 0, so it's always in), six months (126, 0.5), three months (63, 0.5)
  and one month (21, 0.5). Each one gets out or turns round when its own signal points the other way.
- **The volatility check, on or off:** if the last month is at least 1.5 times as volatile as the last year, don't open anything. Wait, and open it once it's calm if the signal still stands. A trade already on is
  kept, and still closed if its signal turns. That's 12 versions.
- **All 12 have the safety limit** of 3, and section 13's sizes and costs: 0.05% each way and 0.2% a year to hold. All start once a market has 252 days of moves.
- **Practice years:** the same 48 markets, 2000 to 2026, each market's two stored pieces joined at the end of 2014.
- **The winner** is the best Sharpe ratio over all those years. To go further it has to do all four:
  1. Make money from 2000 to 2014.
  2. Have a Sharpe ratio of at least 0.3 from 2015 to 2026. Only working before 2015 is what we already have.
  3. Beat 95% of 1,000 random sets, where each set also keeps its own best of 12.
  4. Have under a 5% chance of being luck, where each resample also keeps its own best of 12.
- **If it passes,** the clean test is opened: currencies, bonds and share indexes before 2000, with its markets and marks written here before getting a price. Trends are known to have been strong back then, so passing
  would only earn it a place as practice money in the app, next to the old rule, from today on.
- **If it fails,** that's the end for this rule. The prices from before 2000 stay shut for some other idea.
- **For information only:** every version in both halves, which one you'd have picked at the end of 2014 and how it then did, each kind of market, dealing costs of 0.02% and 0.1%, the dear holding cost, and how
  many trades and how much they made on average.

Known before running: section 9 ran all six ways in but one on 13 commodities to 2014, without the limit. At a line of 0.5 the Sharpe ratios were 0.28 for a year, 0.22 for six months,
0.26 for three and 0.11 for one. A year at 0.25 had 0.33. `stage.py` still never opens, closes or sizes
a trade. This test has its own copy of the 1.5 times check.

Checked before running: on 80 sets of made-up markets with no trends (16 of the 48), all four marks together pass 2.5% of the time.
On 30 sets with trends built in that lasted most of a year, where the best version had a Sharpe ratio of about 0.7, it passes 80% of the time. That second check finished after the real run.

Result, run once on 2 January 2027: **failed two of the four marks.** So the prices from before 2000 stay shut, and that's the end for this rule.

The winner was the lower line with the volatility check, with a Sharpe ratio of 0.45 over all the years:

1. Before 2015 it made 759,683. Passed.
2. Since 2015 its Sharpe ratio was 0.13 (104,299 pounds). It needed 0.3, so it failed.
3. It beat 93.7% of random sets that also kept their best of 12. It needed 95%, so it failed, narrowly.
4. A 2.3% chance of being luck. Passed.

Pounds made, with the Sharpe ratio after it:

| Way in | Trades | All years | Before 2015 | Since 2015 | Since 2015, wait if wild |
| --- | --- | --- | --- | --- | --- |
| Old rule | 903 | 0.39 | 758,270 (0.66) | 27,889 (0.03) | 75,607 (0.09) |
| Lower line | 1,516 | 0.43 | 771,173 (0.68) | 70,968 (0.09) | 104,299 (0.13) |
| No line | 7,476 | 0.40 | 756,619 (0.65) | 46,504 (0.06) | 72,478 (0.09) |
| Six months | 1,776 | 0.24 | 506,164 (0.48) | -55,922 (-0.07) | -1,569 (-0.00) |
| Three months | 3,428 | 0.12 | 456,088 (0.43) | -229,819 (-0.31) | -201,461 (-0.28) |
| One month | 9,417 | -0.13 | 134,982 (0.14) | -351,149 (-0.49) | -344,769 (-0.51) |

- **Much earlier is worse,** and steadily so: a year, six months, three months and one month go 0.39, 0.24, 0.12 and -0.13. The one month version made 9,417 trades and lost 23 pounds on an average one.
  It isn't only costs. With free dealing, the three and one month versions still lose money since 2015.
- **A little earlier is slightly better.** The lower line beat the old rule before and since 2015, by too little to mean much.
- **Waiting for calm helped all six ways in since 2015,** by 6,000 to 54,000 pounds. For four of them about half of that was 2020, and in 2008 it cost the same four 9,000 to 16,000 each. Small, and a few events.
- **The winners shrank.** For the best version, 37% of trades won before 2015 and 32% since. The average winner went from 5,068 to 3,173, and the average loser stayed at about 1,300.
- Picking on the years to 2014 would have chosen the lower line, which then made 71,154 (0.09). So no way of choosing beforehand would have found something good.
- With the dear holding cost every version lost at least 419,000 since 2015.
- By kind since 2015, only bonds were above 0.3 (six months 0.50, three months 0.43), and the same versions made about nothing in bonds before. That's four markets that move almost as one.
- A second version of the sums, written separately, matched four of the versions to the pound.

What this means: the speed, the limit, the sizes and the volatility check have all been tried now, and the problem is the signal. Since 2015, a past move in these markets hasn't said enough about the next one.

## 16. Dips with the trend

Dan's choice, 2 January 2027: join mean reversion and momentum into one rule. Buy a share that's been strong all year but has just fallen behind its sector with no news. Sell one that's been weak all year
but has just jumped ahead with no news. `dips.py` has it, `scripts/collect_dips.py` gets the data and `scripts/run_dips.py` runs it.

**Why it might pay:** someone in a hurry to sell can push a price too far, and whoever takes the other side gets paid when it comes back. The year is there to help pick which dips to buy, not to make money by itself.
**Why it might not:** after costs there may be nothing left, and everyone knows about it.

Rules, written before getting any prices for it:

- **Companies:** the S&P 500 (big) and S&P 400 (smaller) as the lists stood each July from 2010, from `share_lists.csv`. So it only uses companies that were in the index at the time. Ones we can't match to
  filings are left out.
- **Once a week,** at the last close of the week. **The gap** is the share's move over the last five trading days less the average of its sector's members. It counts when it's at least 1.5 normal weeks,
  where a normal week comes from the 60 days of gaps before those five.
- **No news:** no 8-K, 10-Q or 10-K filed from the day before those five to the last of them, and no single day in the five that was over 3 normal days. A filing can come up to four days after the news, so some
  will slip through.
- **The year:** simple.strength at the close before the five days, so the dip itself isn't counted. At least +0.5 to buy and at most -0.5 to sell, the same line as the old rule.
- **The trade:** in at the next day's open, out at the open after the following week's last close. Always out after a week, win or lose, which stands in for the safety limit. Each trade is set against the same
  amount of its sector's average, so a fall in the whole market doesn't matter much.
- **Size:** a normal month for the gap is worth 1,000 pounds. In a week with more than 30 trades they're all scaled down to add up to 30.
- **Costs each way,** as in section 5: 0.1% for big companies, 0.2% for smaller ones, 0.02% for the sector side, and 0.5% or 2% a year to borrow shares to sell.
- **Plain mean reversion** is the same without the year. It's run alongside to see what the year adds.
- **First years:** July 2010 to the end of 2019. **Locked years:** 2020 to 2026. Prices after 2019 are cut off when they're saved.
- **Counts first:** the number of trades is looked at before any profit. If the joined rule has under 1,000 trades in the first years, the 1.5 comes down to 1.0, once, and then nothing changes.
- **To pass the first years,** the joined rule has to do all four:
  1. Make money after costs.
  2. Beat 95% of 1,000 random versions by Sharpe ratio. Each random version swaps every trade for a random company in the same sector and week that also had no news and the same kind of year. So it tests the dip itself.
  3. Have under a 5% chance of being luck, resampling whole quarters.
  4. Have a higher Sharpe ratio than plain mean reversion.
- **If it passes,** the same four marks on the locked years, once. If it passes those too, it runs with practice money from then on. **If it fails,** the locked years stay shut.
- If only plain mean reversion looks good, it needs 97.5% and 2.5% on marks 2 and 3, because it's a second go, and then gets its own locked test.
- **For information:** before costs, each year, buys and sells, big and smaller, wild and calm markets, dips with news, and a spread bettor's holding cost of 3.4% a year.

Known before running:

- Section 5 already looked at betting against month-long climbs with a crowd in them, 2010 to 2019. It lost 0.27% a trade after costs and made about nothing before them.
- Section 11 found that after a big news day a share drifts slightly the other way over three months. That was on today's companies, 2017 to 2026.
- **Missing companies.** Yahoo has no prices for most companies that were bought or went bust. In 2016 that was about a quarter to a third of the list. A share that fell and then went bust is missing,
  which makes buying dips look better than it was. We'll count how many are missing.

Counts, looked at before any profit: 4,190 trades for the joined rule (3,307 buys and 883 sells) and 13,380 for the plain one, July 2010 to December 2019. That's over 1,000, so the 1.5 stays. About 552
companies can be used in a normal week. Yahoo has prices for 70% of the 2010 list, rising to 81% of the 2019 one, so 19% to 30% are missing.

**A change to mark 2, made before looking at any profit.** With the signals lined up against the wrong weeks, so there's nothing to find, mark 2 passed 21% of the time instead of about 5%. A share that has just dipped
is wilder, so its trade is smaller and costs less than a random one. Mark 2 now compares both before costs. The other marks still count costs.

## The morning brief, 31 December 2026

It replaced the GNews headlines, which were 12 hours late and often off the subject. Dan would rather have a few good stories once a day.

- **How:** the first time he opens Overview after 7:30am UK time on a weekday, the AI searches the news and writes up to 8 stories with links. Two tries a day at most.
- **Checks:** a story is dropped if its link isn't a page the search returned, if it's older than the last brief, or if it's from a blocked site.
- **Left out:** the FT, WSJ, MarketWatch, Barron's and Google News, because their terms rule out this kind of use or point that way. This is our reading, not legal advice.
- **Private:** only shown when signed in. Visitors see the podcasts.
- **Podcasts:** title, the start of the notes and a Spotify link. Bloomberg's feed bans computer analysis of it, so no podcast goes to the AI.
- **Moved to Claude, 31 December 2026:** Dan's choice. It uses OpenAI until a Claude key is added, and that code can go once Claude has worked for a few days.
- **Not used in any algo.** Every brief is kept in the `morning_archive` tab with the time it was made, so it can be tested on news that hadn't happened yet.
  The AI may already know how old news turned out, so testing it on the past would flatter it.

## Later

- Dan's idea: estimate fair value before the official number is known, and trade on the gap. The Bank's yield is a record of
  prices traders already saw, so it can't be used for that. It could work where a number really is news (such as CPI), or where one
  market is slower to move than another it follows.
- A model with more inputs, added one at a time and kept only if they help on unseen data.
