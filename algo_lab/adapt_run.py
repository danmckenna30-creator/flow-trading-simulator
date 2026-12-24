"""Run a changed version of a finished test next to the original, and say why it is or isn't better.

Every test becomes the same thing here: a list of trades, and what random versions of the same trade would have made.
Only years we've already looked at are used, unless `since` is given. Then only trades that start after that day count,
which is how a version is followed on new prices.
"""
from __future__ import annotations

from dataclasses import replace
from math import erf, sqrt

import numpy as np
import pandas as pd

from . import adapt, ask, auction_trade, auctions, backtest, crowd, gilts, lab, level_test, momentum, trend
from .adapt import ITSELF, PRICE_KINDS, Version

MANY = {"switch": "switches"}
UNITS = {"Trend": "%", "Levels": "%", "Auctions": "bp", "Momentum": "%", "Crowd": "%"}
NEARBY = {"lookback": [10, 20, 35, 50, 75, 100, 125, 150, 200, 250, 300, 400], "hold": [1, 2, 3, 5, 7, 10, 15, 21, 30, 42, 63], "share": [0.1, 0.2, 0.3, 0.4, 0.5, 0.6],
          "length": [1, 2, 3, 4, 5, 6, 7, 8, 10, 12, 15, 20], "score": [20, 30, 40, 50, 55, 60, 65, 70, 75, 80, 85], "size": [0.0, 0.5, 1.0, 1.5, 2.0], "window": crowd.WINDOWS,
          "crowd": crowd.CROWDS, "stop": [0.5, 1, 1.5, 2, 3, 4, 5, 7, 10, 15, 20, 30], "target": [0.5, 1, 1.5, 2, 3, 4, 5, 7, 10, 15, 20, 30]}
ASK_NAME = {ours: theirs for theirs, ours in adapt.COMMODITIES.items()}


def a(word: str) -> str:
    return f"{'an' if word[0] in 'aeiou' else 'a'} {word}"


def many(idea: str) -> str:
    one = lab.IDEAS[idea].trade
    return MANY.get(one, one + "s")


def needs_prices(v: Version) -> bool:
    """Whether it needs the lab's bigger set of prices, which takes longer to load."""
    return any(w.kind in PRICE_KINDS and w.market != ITSELF for w in (*v["only"], *v["skip"])) or v.idea == "Trend" and not v["market"].startswith("UK")


def markets_needed(v: Version) -> set[str]:
    named = {w.market for w in (*v["only"], *v["skip"]) if w.kind in PRICE_KINDS and w.market != ITSELF}
    return named | ({v["market"]} if v.idea == "Trend" and not ask.BY_NAME[v["market"]].bond else set())


# ── Conditions ─────────────────────────────────────────────────────────────

def holds(w: ask.When, start: pd.DatetimeIndex, end: pd.DatetimeIndex, series: dict, dates: dict, calendar: pd.DatetimeIndex) -> np.ndarray:
    """Whether a condition was true for each trade. Prices are read the evening before getting in, so nothing is seen early."""
    if w.kind in PRICE_KINDS:
        known = pd.Series(ask.fired(w, series[w.market].index, series, dates), series[w.market].index).shift(1, fill_value=False)
        spots = known.index.searchsorted(start, side="right") - 1
        return np.where(spots >= 0, known.to_numpy()[np.maximum(spots, 0)], False)
    if w.kind == "weekday":
        return np.asarray(start.day_of_week == ask.DAYS.index(w.event))
    if w.kind == "month":
        return np.asarray(start.month == ask.MONTHS.index(w.event) + 1)
    if w.way:
        hit = pd.Series(ask.fired(w, calendar, series, dates), calendar)
        return hit.reindex(start, fill_value=False).to_numpy(bool)
    if w.event in (ask.MONTH_END, ask.MONTH_START):
        days = pd.Series(calendar, calendar).groupby(calendar.to_period("M"))
        when = pd.DatetimeIndex(days.last().iloc[:-1] if w.event == ask.MONTH_END else days.first().iloc[1:])
    else:
        when = pd.DatetimeIndex(dates.get(f"{w.event}, planned", dates[w.event])).sort_values()       # emergency meetings can't be avoided
    return when.searchsorted(end, side="right") > when.searchsorted(start, side="right")      # at least one after getting in, up to getting out


def keep(v: Version, start, end, series: dict, dates: dict, data: dict, market: str | None = None) -> np.ndarray:
    """Which trades pass every condition and are in the chosen years."""
    start, end = pd.DatetimeIndex(start), pd.DatetimeIndex(end)
    ok = np.ones(len(start), bool)
    year = start.year
    ok &= (year >= (v["first"] or 0)) & (year <= (v["last"] or 9999)) & ~np.isin(year, v["without"])
    calendar = data["treasuries"].index
    for wanted, conditions in ((True, v["only"]), (False, v["skip"])):
        for w in conditions:
            if w.market == ITSELF:
                name = ASK_NAME[market]
                w, known = replace(w, market=name), {name: data["commodities"][market]}
            else:
                known = series
            ok &= holds(w, start, end, known, dates, calendar) == wanted
    return ok


def settle(paths: np.ndarray, length, stop: float, target: float):
    """Where each trade got out. paths is the profit after 1, 2, 3... days, with gaps where there's no price yet.

    A stop or target seen at one close is acted on at the next. Returns the profit, the day it got out and whether it's finished.
    """
    have = np.minimum((~np.isnan(paths)).sum(axis=1), length)
    leave, done = have.copy(), have >= length
    if stop or target:
        with np.errstate(invalid="ignore"):
            hit = (paths <= -stop if stop else False) | (paths >= target if target else False)
        first = np.where(hit.any(axis=1), hit.argmax(axis=1) + 2, 10 ** 6)          # day k is column k-1, and it's acted on a day later
        early = first <= have
        leave, done = np.where(early, first, have), done | early
    made = np.where(leave > 0, paths[np.arange(len(paths)), np.maximum(leave, 1) - 1], 0.0)
    return np.nan_to_num(made), leave, done


def windows(price: np.ndarray, start: np.ndarray, days: int) -> np.ndarray:
    """The % change after 1 to `days` days from each starting row, with gaps past the end."""
    longer = np.append(price, np.full(days, np.nan))
    return (np.lib.stride_tricks.sliding_window_view(longer, days + 1)[start][:, 1:] / price[start][:, None] - 1) * 100


def trades(when, start, end, gross, cost, done) -> pd.DataFrame:
    t = pd.DataFrame({"start": pd.DatetimeIndex(start), "end": pd.DatetimeIndex(end), "gross": np.asarray(gross, float), "cost": np.asarray(cost, float),
                      "open": ~np.asarray(done, bool)}, pd.DatetimeIndex(when))
    return t.dropna().sort_index()


def _result(parts: list[pd.DataFrame], random) -> lab.Result:
    return lab.Result(pd.concat(parts).sort_index() if parts else trades([], [], [], [], [], []), random)


# ── The five tests ─────────────────────────────────────────────────────────

def bond_days(curve: pd.DataFrame, funds: pd.Series, bond: str) -> tuple[pd.Series, pd.Series]:
    """What holding a bond made each day in %, and what a 1bp move is worth. The same sums as gilts.py, for any length of bond."""
    curve = curve.dropna(subset=[bond, *lab.SLOPE[bond]])
    y, (low, high), years = curve[bond], lab.SLOPE[bond], lab.BOND_YEARS[bond]
    slope = (curve[high] - curve[low]) / (lab.BOND_YEARS[high] - lab.BOND_YEARS[low])
    per_bp = pd.Series(gilts.bond_price(y - 0.005, y, years) - gilts.bond_price(y + 0.005, y, years), y.index)
    overnight = funds.reindex(funds.index.union(y.index)).ffill().reindex(y.index)
    before = y.shift(1)
    pays = (y + slope * per_bp * 100 - overnight).shift(1) * y.index.to_series().diff().dt.days / 365
    return pd.Series(gilts.bond_price(y, before, years) - 100, y.index) + pays, per_bp


def run_trend(v: Version, data: dict, series: dict, dates: dict, since=None) -> lab.Result:
    m = ask.BY_NAME[v["market"]]
    if v["market"] == adapt.GILTS:
        curve = data["gilts"].dropna(subset=["5Y", "10Y"])
        signal, made = curve["10Y"], gilts.daily_profit(curve, data["sonia"])["total"]
        bp, cost = gilts.value_of_a_bp(signal), backtest.COST_BP
    elif m.bond:
        curve, funds = (data["treasuries"], data["fed_funds"]) if m.curve[0] == "treasuries" else (data["gilts"], data["sonia"])
        signal = curve[m.curve[1]].dropna()
        made, bp = bond_days(curve, funds, m.curve[1])
        cost = m.cost
    else:
        price = series[v["market"]]
        signal, made, bp, cost = -np.log(price), price.pct_change(fill_method=None) * 100, pd.Series(1.0, price.index), m.cost        # up is good, like a falling yield
    if since is None and v["market"] != adapt.GILTS:
        signal = signal[signal.index <= ask.SEALED]                        # these haven't been tested before, so their later years stay shut
    wanted = trend.positions(signal, v["lookback"])[v["way"]] * (-1 if v["flip"] else 1)
    if v["long_short"]:
        wanted = wanted.clip(lower=0) if v["long_short"] == "long" else wanted.clip(upper=0)
    day = wanted.index
    price_only = Version(v.idea, {"only": tuple(w for w in v["only"] if w.kind in PRICE_KINDS), "skip": tuple(w for w in v["skip"] if w.kind in PRICE_KINDS)})
    known = Version(v.idea, {"only": tuple(w for w in v["only"] if w.kind not in PRICE_KINDS), "skip": tuple(w for w in v["skip"] if w.kind not in PRICE_KINDS)})
    ok = keep(price_only, day, day, series, dates, data)
    if known["only"] or known["skip"]:                                    # on the calendar, so it can be out of the market in time
        eve = day[np.maximum(np.arange(len(day)) - 1, 0)]
        ok &= pd.Series(keep(known, eve, day, series, dates, data), day).shift(-2, fill_value=True).to_numpy(bool)
    wanted = wanted.where(ok, 0.0)
    made = made.loc[wanted.index[0]:signal.index[-1]].dropna()
    out = backtest.run(wanted, made, bp, cost)
    year = out.index.year
    out = out[(year >= (v["first"] or 0)) & (year <= (v["last"] or 9999)) & ~np.isin(year, v["without"])]
    if since is not None:
        out = out[out.index > since]
        if not len(out):
            return _result([], np.zeros(1))
        return _result([trades(out.index[-1:], out.index[:1], out.index[-1:], [out["gross"].sum()], [out["cost"].sum()], [False])], np.zeros(1))
    month = out.groupby(out.index.to_period("M"))[["gross", "cost"]].sum()
    held, profit, rng = out["held"].to_numpy(), made.reindex(out.index).to_numpy(), np.random.default_rng(1)
    edge = min(250, len(held) // 4)
    rolls = rng.integers(edge, max(len(held) - edge, edge + 1), lab.RANDOM)
    ends = month.index.to_timestamp(how="end").normalize()
    result = _result([trades(ends, month.index.to_timestamp(), ends, month["gross"], month["cost"], np.ones(len(month), bool))],
                     np.array([(np.roll(held, k) * profit).sum() for k in rolls]) / max(len(month), 1))
    just_holding = made.reindex(out.index).groupby(out.index.to_period("M")).sum()
    result.trades.attrs |= {"hold": float(just_holding.mean() / just_holding.std() * sqrt(12)), "hold_average": float(just_holding.mean())}
    return result


def _chosen(v: Version, data: dict) -> list[str]:
    return [m for m in data["commodities"] if not v["markets"] or m in v["markets"]]


def _one_side(v: Version, side: np.ndarray) -> np.ndarray:
    return side > 0 if v["long_short"] == "long" else side < 0 if v["long_short"] == "short" else np.ones(len(side), bool)


def run_levels(v: Version, data: dict, series: dict, dates: dict, since=None) -> lab.Result:
    sign, days, parts, groups = 1 if v["side"] == lab.WITH_FUNDS else -1, v["hold"], [], []
    for name in _chosen(v, data):
        price = data["commodities"][name]
        price = price if since is not None else price[:level_test.MOCK_END]
        money = (level_test.switches(price) @ data["mix"]).rename("money")
        rows = price.index.get_indexer(money.index)
        if since is None:
            rows, money = rows[: -days - 1], money.iloc[: -days - 1]      # leave out trades whose result comes after the last year
        when, x = price.index[rows], price.to_numpy()
        ok = keep(v, when, price.index[np.minimum(rows + days, len(x) - 1)], series, dates, data, name)
        hit = ok & (money.abs() >= v["share"]).to_numpy()
        side = sign * np.sign(money.to_numpy())
        hit &= _one_side(v, side) & (when > since if since is not None else True)
        path = windows(x, rows, days)
        gross, out, done = settle(path[hit] * side[hit, None], np.full(hit.sum(), days), v["stop"], v["target"])
        parts.append(trades(when[hit], when[hit], price.index[np.minimum(rows[hit] + np.maximum(out, 0), len(x) - 1)], gross, np.full(hit.sum(), 2 * momentum.COST), done))
        if since is None and ok.any():
            flips = np.random.default_rng(len(groups)).choice([-1, 1], len(rows)) if not v["long_short"] else np.full(len(rows), 1 if v["long_short"] == "long" else -1)
            groups.append((settle(path[ok] * flips[ok, None], np.full(ok.sum(), days), v["stop"], v["target"])[0], int(hit.sum())))
    return _result(parts, lab.pick_random(groups))


def run_auctions(v: Version, data: dict, series: dict, dates: dict, since=None) -> lab.Result:
    bond, uk = f"{v['market'].split()[1].split('-')[0]}Y", v["market"] == adapt.GILTS
    curve, funds = (data["gilts"], data["sonia"]) if uk else (data["treasuries"], data["fed_funds"])
    sold = data["gilt_auctions"] if uk else data["auctions"][bond]
    if since is None:
        curve = curve[curve.index <= (auctions.GILTS_TO if uk else auctions.LAST)]
    curve = curve.dropna(subset=[bond, *lab.SLOPE[bond]])
    if since is not None:
        curve = curve[curve.index > since - pd.Timedelta(days=60)]            # enough to see trades that started just before
    made, per_bp = bond_days(curve, funds, bond)
    day, total, worth = made.index, made.fillna(0).cumsum().to_numpy(), per_bp.to_numpy()
    enter, length, sign = v["enter"], v["leave"] - v["enter"], -1 if v["side"] == "sell" else 1

    def outcome(first):
        path = np.append(total, np.full(length, np.nan))[first[:, None] + np.arange(1, length + 1)] - total[first][:, None]
        return settle(sign * path / worth[first][:, None], np.full(len(first), length), v["stop"], v["target"])

    if since is not None:
        rows, when = [], []
        for auction in sold:
            starts = day.get_loc(auction) + enter if auction in day else day.searchsorted(auction + enter * auction_trade.TRADING_DAY) if enter < 0 else len(day)
            if starts < len(day) and day[starts] > since and auction >= day[0]:
                rows.append(starts)
                when.append(auction)
        first, when = np.array(rows, int), pd.DatetimeIndex(when)
    else:
        anchor = np.arange(max(-enter, 1), len(day) - max(v["leave"], enter, 0))         # every day that could have been an auction
        first = anchor + enter
        when = day[anchor]
    gross, out, done = outcome(first) if len(first) else (np.zeros(0), np.zeros(0, int), np.zeros(0, bool))
    end = day[np.minimum(first + np.maximum(out, 0), len(day) - 1)]
    planned = day[np.minimum(first + length, len(day) - 1)]
    ok = keep(v, day[first], planned, series, dates, data)
    cost = np.full(len(first), 2 * backtest.COST_BP)
    if since is not None:
        return _result([trades(when[ok], day[first][ok], end[ok], gross[ok], cost[ok], done[ok])], np.zeros(1))
    hit = ok & when.isin(sold)
    near = auctions.fake_choices(when, when[hit])
    picks = [c[ok[c]] for c in near]
    return _result([trades(when[hit], day[first][hit], end[hit], gross[hit], cost[hit], done[hit])], lab.pick_random([(gross[c], 1) for c in picks if len(c)]))


def recent_months(history: dict, dates: pd.DataFrame, since) -> pd.DataFrame:
    """Finished commodity months after a date, scored against the months before them."""
    rows = []
    for market, (price, held) in history.items():
        daily = momentum.parts(price, held, market, dates)
        ends = momentum.month_ends(daily.index)
        months = daily.iloc[ends]
        for k in np.flatnonzero(months.index > since):
            ranks = {f"{p}_rank": momentum.rank(months[p].iloc[k], months[p].to_numpy()[:k]) for p in momentum.PARTS}
            rows.append({"date": months.index[k], "market": market, "side": months["side"].iloc[k], "size": months["size"].iloc[k], **ranks,
                         "score": float(np.mean(list(ranks.values()))), "left": pd.NaT})
    return pd.DataFrame(rows, columns=["date", "market", "side", "size", *(f"{p}_rank" for p in momentum.PARTS), "score", "left"]).set_index("date")


def run_momentum(v: Version, data: dict, series: dict, dates: dict, since=None) -> lab.Result:
    t = data["months"] if since is None else recent_months(data["history"], data["news"], since)
    names = {label: f"{k}_rank" for k, label in momentum.PARTS.items()}
    sign, parts, groups = 1 if v["side"] == lab.FOLLOW else -1, [], []
    t = t[(t["size"] >= v["size"]) & t["score"].notna()]
    for market in _chosen(v, data):
        rows, price = t[t["market"] == market], data["commodities"][market]
        price = price[price > 0].dropna()
        price = price if since is not None else price[:momentum.BUILD_END]
        x, enter = price.to_numpy(), price.index.get_indexer(rows.index) + 1
        some = enter < len(x)
        rows, enter = rows[some], enter[some]
        if not len(rows):
            continue
        if v["hold"]:
            length = np.full(len(rows), v["hold"])
        elif since is None:
            length = price.index.get_indexer(rows["left"]) - enter
        else:                                                          # until the day after the next month end
            ends = momentum.month_ends(price.index) + 1
            follow = np.searchsorted(ends, enter, side="right")
            length = np.array([ends[f] - e if f < len(ends) else 10 ** 4 for f, e in zip(follow, enter)])
        most = int(min(length.max(), 70))
        path = windows(x, enter, most)
        path[np.arange(1, most + 1)[None, :] > length[:, None]] = np.nan
        side = sign * rows["side"].to_numpy()
        gross, out, done = settle(path * side[:, None], length, v["stop"], v["target"])
        ok = keep(v, rows.index, price.index[np.minimum(enter + np.minimum(length, most), len(x) - 1)], series, dates, data, market) & _one_side(v, side)
        if since is None:
            ok &= done
        marks = rows["score"] if v["part"] == "All three" else rows[names[v["part"]]]
        hit = ok & (marks <= v["score"] if v["under"] else marks >= v["score"]).to_numpy()
        parts.append(trades(rows.index[hit], price.index[enter[hit]], price.index[np.minimum(enter[hit] + out[hit], len(x) - 1)], gross[hit],
                            np.full(hit.sum(), 2 * momentum.COST), done[hit]))
        groups.append((gross[ok], int(hit.sum())))
    return _result(parts, lab.pick_random(groups))


def crowd_cost(size: pd.Series, way: str) -> pd.Series:
    borrow = size.astype(str).map(crowd.BORROW).astype(float) * crowd.AGAINST_DAYS / 252 if way == crowd.NOW else 0
    return (2 * size.astype(str).map(crowd.COST).astype(float) + borrow) * 100


def run_crowd(v: Version, data: dict, series: dict, dates: dict, since=None) -> lab.Result:
    way = v["way"]
    if since is not None:
        t = live_rides(data["crowd_days"], (v["window"], v["climb"], v["crowd"]), since)
        if not len(t):
            return _result([], np.zeros(1))
    else:
        t = data["rides"]
    t = t[(t["size"] == v["size"]) | (v["size"] == lab.BOTH)]
    if v["markets"]:
        t = t[t["sector"].isin(v["markets"])]
    if since is None:
        fits = (t["window"] == v["window"]) & np.isclose(t["climb"], v["climb"]) & np.isclose(t["crowd"], v["crowd"])
        t = t[fits | (t["window"] == 0)]
    t = t[keep(v, t["start"], t["start"], series, dates, data)]
    cost = crowd_cost(t["size"], way)
    if since is not None:
        return _result([trades(t["start"], t["start"], t["end"], t[way] + cost, cost, ~t["open: " + way].to_numpy(bool))], np.zeros(1))
    before, random = t[way].astype(float) + cost, (t["window"] == 0).to_numpy()
    hit = t[~random]
    key = lambda x: [x["start"].dt.to_period("Q").astype(str), x["size"].astype(str)]
    counts = hit.groupby(key(hit)).size()
    groups = [(rows.to_numpy(), int(counts.get(k, 0))) for k, rows in before[random].groupby(key(t[random]))]
    return _result([trades(hit["start"], hit["start"], hit["start"], before[~random], cost[~random], np.ones(len(hit), bool))], lab.pick_random(groups))


def live_rides(lines: list[dict], signal: tuple, since) -> pd.DataFrame:
    """Rides on crowds the daily job has found since a date. lines is one record for each trading day. See scripts/update_crowd.py."""
    days, last, rows = [pd.Timestamp(x["day"]) for x in lines], {}, []
    for k, line in enumerate(lines):
        for found in line["found"]:
            ticker = found["ticker"]
            if list(signal) not in found["fits"] or k - last.get(ticker, -10 ** 6) < crowd.LONGEST + crowd.MONTH:
                continue
            last[ticker] = k
            after = lines[k + 1: k + 2 + crowd.LONGEST + crowd.AGAINST_DAYS + 1]
            if days[k] <= since or not after:
                continue
            step = lambda key, name: np.array([1.0, *(1 + (x[key].get(name) or 0) / 100 for x in after[1:])]).cumprod()
            price, other = step("moves", ticker), step("similar", found["sector"])
            reading = np.array([x["crowd"].get(ticker) or 0 for x in after], float)
            end = min(crowd.LONGEST, len(price) - 1)
            seen = crowd.exits(price[:end + 1], reading[:end + 1]) | crowd.more_exits(price[:end + 1])
            seen[crowd.IN_OUT] = crowd.in_and_out(price[:end + 1], other[:end + 1], crowd.COST[found["size"]])[1]
            seen[crowd.SLICES] = max(seen[w] for w in (crowd.LEAVES, crowd.SLIPS, crowd.TIME))
            limit = {crowd.TIME: crowd.CLOCK, crowd.NEVER: crowd.LONGEST, crowd.NOW: crowd.AGAINST_DAYS} | crowd.AFTER_DAYS
            seen[crowd.NOW] = min(crowd.AGAINST_DAYS, len(price) - 1)
            still = {f"open: {w}": bool(d == len(price) - 1 and d < limit.get(w, crowd.LONGEST)) for w, d in seen.items()}
            made = crowd.ride(price, other, reading, found["size"]) if len(price) > 1 else {w: -crowd.COST[found["size"]] * 200 for w in seen}
            made = {w: 0.0 if isinstance(x, float) and np.isnan(x) else x for w, x in made.items()}
            rows.append({"start": days[k], "end": days[min(k + 1 + max(seen.values()), len(days) - 1)], "size": found["size"], "sector": found["sector"], **made, **still})
    return pd.DataFrame(rows)


RUN = {"Trend": run_trend, "Levels": run_levels, "Auctions": run_auctions, "Momentum": run_momentum, "Crowd": run_crowd}


def run(v: Version, data: dict, series: dict | None = None, dates: dict | None = None, since=None) -> lab.Result:
    return RUN[v.idea](v, data, series or {}, dates or {}, since)


# ── Next to the original ───────────────────────────────────────────────────

def checks(v: Version, j: dict, result: lab.Result) -> list[dict]:
    """The lab's six, and for a trend, whether it was worth doing at all."""
    found = lab.checks(j, UNITS[v.idea])
    if "hold" in result.trades.attrs:
        profit = lab.net(result.trades, v["costs"])
        mine, hold = float(profit.mean() / profit.std() * sqrt(12)) if profit.std() else 0.0, result.trades.attrs["hold"]
        found.append({"check": "Better than just holding", "ok": mine > hold, "why": f"Made {mine:.2f} for each 1 of risk, against {hold:.2f} for buying and doing nothing"})
    return found


def nearby(v: Version) -> tuple[str, list[Version], int] | None:
    """The same version with the number that was changed set a bit lower and higher, to see whether it only works at one exact value."""
    options = [k for k in ("lookback", "hold", "enter", "leave", "stop", "target", "share", "score", "window", "crowd", "size") if k in v.changes and not isinstance(v[k], str)]
    if not options or v.idea == "Momentum" and options[0] == "hold" and not v["hold"]:
        return None
    k = options[0]
    now = v["leave"] - v["enter"] if k in ("enter", "leave") else v[k]
    values = sorted({*NEARBY["length" if k in ("enter", "leave") else k], now})
    at = values.index(now)
    first = max(min(at - 3, len(values) - 7), 0)
    values = values[first: first + 7]
    if k in ("enter", "leave"):                                    # keep the end nearest the auction where it is, and change how long it's held
        start = v["enter"] < 0 and "enter" in v.changes
        make = (lambda n: {"enter": v["leave"] - n}) if start else (lambda n: {"leave": v["enter"] + n})
        what = "Days held"
    else:
        make, what = lambda n: {k: n}, adapt.phrases(v, [k]).popitem()[1][0]
    versions = [Version(v.idea, v.changes | make(n)) for n in values]
    return what, [x for x in versions if not adapt.check(x)], now


def gap(new: lab.Result, old: lab.Result, costs: float) -> dict:
    """How much better the new version's average is, and the chance that a gap this big is luck.

    Both share many of the same trades, so quarters are compared side by side instead of treating them as separate.
    """
    a, b = lab.net(new.trades, costs), lab.net(old.trades)
    by = lambda x: (x - x.mean()).groupby(x.index.to_period("Q")).sum() / len(x)
    pull = by(a).sub(by(b), fill_value=0)
    size, give = float(a.mean() - b.mean()), float(np.sqrt((pull ** 2).sum()))
    return {"size": size, "luck": 0.5 * (1 - erf(abs(size) / give / sqrt(2))) if give else 0.5}


def compare(v: Version, data: dict, series: dict, dates: dict, tried: int = 1) -> dict:
    """The changed version, the original, and the versions nearby."""
    new, old = run(v, data, series, dates), run(Version(v.idea), data, series, dates)
    out = {"trades": len(new.trades), "before": len(old.trades), "enough": len(new.trades) >= lab.FEWEST}
    if not out["enough"]:
        return out
    out |= {"new": new, "old": old, "costs": v["costs"], "gap": gap(new, old, v["costs"]), "near": None}
    if found := nearby(v):
        what, versions, now = found
        rows = []
        for x in versions:
            r = new if x.key == v.key else run(x, data, series, dates)
            n = x["leave"] - x["enter"] if what == "Days held" else x[next(k for k in ("lookback", "hold", "stop", "target", "share", "score", "window", "crowd", "size")
                                                                      if k in v.changes and not isinstance(v[k], str))]
            if len(r.trades) >= lab.FEWEST:
                rows.append((n, float(lab.net(r.trades, v["costs"]).mean())))
        out["near"] = {"what": what, "now": now, "values": rows} if len(rows) > 2 else None
    return out


def why(v: Version, c: dict, new: dict, old: dict) -> tuple[str, str, list[str]]:
    """The verdict in a few words, whether it's good, and the main reasons in plain words. new and old are from lab.judge."""
    unit, trade = UNITS[v.idea], lab.IDEAS[v.idea].trade
    a_trade = a(trade)
    show = lambda x: f"{x:+.2f}{unit}"
    found = checks(v, new, c["new"])
    clear, holding = lab.passed(found), found[6:]
    better, luck = c["gap"]["size"] > 0, c["gap"]["luck"]
    sure = luck < 0.05
    said = []
    if clear:
        verdict, mood = "It clears the bar.", "up"
        if holding and v["market"] != adapt.GILTS:
            held = c["new"].trades.attrs["hold_average"]
            said.append(f"But just buying and doing nothing made {show(held)} a month. " + ("So most of this is the market going up, and what the trend adds is a "
                        "smoother ride." if held > 0.5 * new["average"] else "So the trend is doing most of the work."))
        said.append("These are years we've already looked at, so it isn't proof. It's a reason to give it a fair test.")
    elif new["average"] <= 0 and better:
        verdict, mood = "Better, but it still loses money." if sure else "It still loses money.", "down"
    elif better:
        verdict, mood = "Better, but not good enough." if sure else f"It looks better, but that could {'easily' if luck > 0.15 else 'still'} be luck.", ""
    else:
        verdict, mood = "Worse than the original." if sure else "No real difference." if new["average"] > 0 else "It loses money.", "down"
    if new["gross"] <= 0:
        said.append(f"It loses even before costs ({show(new['gross'])} {a_trade}), so cheaper trading wouldn't save it.")
    elif new["average"] <= 0:
        said.append(f"It points the right way ({show(new['gross'])} {a_trade}), but costs of {new['gross'] - new['average']:.2f}{unit} eat all of it.")
    if holding and not holding[0]["ok"] and new["average"] > 0:
        said.append("Buying and doing nothing did better for the risk, so the trend isn't earning its keep.")
    if new["average"] > 0:
        if not new["without_best"] > 0:
            said.append(f"Take out {new['best_year']} and it loses money, so it's really a bet on one year.")
        if new["lately"] <= 0:
            said.append(f"It has stopped working. Since {new['since']:%B %Y} it has made {show(new['lately'])} {a_trade}.")
        if near := c["near"]:
            at = [n for n, _ in near["values"]].index(near["now"]) if near["now"] in [n for n, _ in near["values"]] else None
            sides = [near["values"][k][1] for k in (at - 1, at + 1) if 0 <= k < len(near["values"])] if at is not None else []
            if sides and max(sides) <= 0:
                said.append("The settings either side of yours lose money. A real effect wouldn't need the exact number, so this looks like a lucky spot.")
            elif sides and min(sides) > 0.5 * new["average"]:
                said.append("The settings either side of yours do about as well, which is a good sign.")
        if new["beats"] < 0.95:
            said.append(f"Random versions did about as well. It only beats {new['beats']:.0%} of them, so the timing isn't adding much." if new["beats"] < 0.8 else
                        f"It beats {new['beats']:.0%} of random versions, and it needs 95%.")
        if new["beats"] >= 0.95 and new["luck"] >= new["needed"]:
            said.append("It beats random versions, but the trades jump around too much to rule out luck.")
    if better and not sure:
        said.append(f"There's a {luck:.0%} chance the gap from the original is just luck.")
    if c["trades"] < 0.4 * c["before"]:
        said.append(f"It only has {c['trades']} {many(v.idea)}, against {c['before']}. With fewer, a couple of lucky ones move the average a lot.")
    return verdict, mood, said[:3]


def wait(new: dict, trades_: pd.DataFrame, costs: float) -> dict:
    """How long it would have to run before we could be fairly sure it works, if it's as good as it looks."""
    profit = lab.net(trades_, costs)
    years = max((profit.index[-1] - profit.index[0]).days / 365.25, 0.5)
    a_year = len(profit) / years
    count = (2 * profit.std() / new["average"]) ** 2 if new["average"] > 0 else None
    return {"a_year": a_year, "count": count, "years": count / a_year if count else None}


def score(t: pd.DataFrame, costs: float = 1.0) -> dict:
    net = lab.net(t, costs) if len(t) else pd.Series(dtype=float)
    return {"closed": int((~t["open"].astype(bool)).sum()), "open": int(t["open"].sum()), "profit": float(net.sum()),
            "line": net.groupby(pd.DatetimeIndex(t["end"])).sum().cumsum() if len(t) else net}


def follow(v: Version, data: dict, series: dict, dates: dict, since) -> dict:
    """How a version has done on trades that started after a date, next to the original."""
    return {name: score(run(x, data, series, dates, since).trades, x["costs"]) for name, x in (("yours", v), ("original", Version(v.idea)))}
