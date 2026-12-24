"""Fetch one calendar year's numbers for the Yearly Investing Report (roadmap item 34).

Usage, from anywhere:  python scripts/invests/weekly/recap_fetch.py YEAR
Writes data/recap/<YEAR>.json; recap.py turns that into the page.

Same sources and rules as fetch.py, which it reuses: Yahoo Finance for prices
(funds as total return, everything else as price), FRED (through its API when
FRED_API_KEY is set) for yields, rates and the economy, and AAII sentiment from
data/aaii.json merged with the owner's git-ignored history download
(private/aaii-history.csv). Only statistics calculated from the AAII history are
written here (averages, counts, the high and low): never the weekly readings.
The year runs from the last close of the year before to the last close of YEAR.
"""
import json, pathlib, sys
import pandas as pd
import fetch as F

HERE = pathlib.Path(__file__).resolve().parent
MONTHS = range(1, 13)


def year_bounds(y):
    return pd.Timestamp(y - 1, 12, 31), pd.Timestamp(y, 12, 31)


def series_for(t, g):
    fund = g in F.FUNDS
    if t in F.FX_INDEX:
        src, k = F.FX_INDEX[t]
        return k / F.closes(src, "11y", adjust=False)
    return F.closes(t, "11y", adjust=fund)


def drawdown(s):
    """Deepest fall from a running high within the series: depth %, peak, trough,
    and the first later close back at the peak (None if not recovered)."""
    peak_v, peak_d, best = float(s.iloc[0]), s.index[0], (0.0, None, None)
    for d, v in s.items():
        v = float(v)
        if v > peak_v:
            peak_v, peak_d = v, d
        dd = (v / peak_v - 1) * 100
        if dd < best[0]:
            best = (dd, peak_d, d)
    depth, pk, tr = best
    if pk is None:
        return None
    after = s[s.index > tr]
    back = after[after >= float(s[pk])]
    rec = back.index[0] if len(back) else None
    return {"pct": round(depth, 4), "peak": str(pk.date()), "trough": str(tr.date()),
            "rec": str(rec.date()) if rec is not None else None,
            "days": int(len(s[(s.index > tr) & (s.index <= rec)])) if rec is not None else None}


def asset(t, n, g, y):
    start, end = year_bounds(y)
    h = series_for(t, g)
    base = F.upto(h, start)
    s = h[(h.index > start) & (h.index <= end + F.EOD)]
    if base.empty or s.empty:
        return None
    b, last = float(base.iloc[-1]), float(s.iloc[-1])
    full = pd.concat([base.iloc[-1:], s])
    months, prev = {}, b
    for m in MONTHS:
        ms = s[s.index.month == m]
        if ms.empty:
            continue
        months[m] = round((float(ms.iloc[-1]) / prev - 1) * 100, 4)
        prev = float(ms.iloc[-1])
    # Each week's last trading day of the year, against the week before's (the
    # first against the year before's last close), dated by that trading day.
    wk = s.groupby(s.index.to_period("W-FRI")).tail(1)
    prevs = [b] + [float(x) for x in wk.values[:-1]]
    weeks = [[str(d.date()), round((float(v) / p - 1) * 100, 4)] for (d, v), p in zip(wk.items(), prevs)]
    r = {"t": t, "n": n, "g": g, "base": b, "last": last, "d": str(s.index[-1].date()),
         "ytd": round((last / b - 1) * 100, 4), "months": months, "weeks": weeks,
         "hi": [float(s.max()), str(s.idxmax().date())], "lo": [float(s.min()), str(s.idxmin().date())],
         "dd": drawdown(full)}
    if g in F.FUNDS or g in ("cmd", "oth"):
        r["range"] = F.range52(t, r["d"])
        p = F.upto(h if g not in F.FUNDS else F.closes(t, "11y", adjust=False), end)
        r["ma200"] = round((float(p.iloc[-1]) / float(p.iloc[-200:].mean()) - 1) * 100, 4) if len(p) >= 200 else None
    return r


def weekly_signals(t, y):
    """For each week of the year (its last trading day), the fund's own three
    signals as the weekly report reads them: Strong and Caution counts."""
    start, end = year_bounds(y)
    h = F.hist(t, "5y", False)
    c_y = h[(h.index > start) & (h.index <= end + F.EOD)]["Close"].dropna()
    out = []
    for day in c_y.groupby(c_y.index.to_period("W-FRI")).tail(1).index:
        hh = h[h.index <= day + F.EOD]
        year = hh[hh.index > day - pd.Timedelta(days=365)]
        c = [float(x) for x in year["Close"].dropna()]
        last, lo, hi = c[-1], float(year["Low"].min()), float(year["High"].max())
        allc = [float(x) for x in hh["Close"].dropna()]
        rsi = F.rsi14(c)
        pos = (last - lo) / (hi - lo) * 100 if hi > lo else None
        ma = (last / (sum(allc[-200:]) / 200) - 1) * 100 if len(allc) >= 200 else None
        sig = []
        if rsi is not None:
            v = round(rsi)
            sig.append("strong" if v < 45.0001 else "caution" if v >= 70.0001 else "neutral")
        if pos is not None:
            v = round(pos)
            sig.append("strong" if v < 25 else "caution" if v >= 90 else "neutral")
        if ma is not None:
            v = round(ma, 1)
            sig.append("caution" if v < -2 else "strong" if v >= 2.0001 else "neutral")
        out.append([str(day.date()), sig.count("strong"), sig.count("caution")])
    return out


def vix_year(y):
    start, end = year_bounds(y)
    v = F.closes("^VIX", "max", False)
    s = v[(v.index > start) & (v.index <= end + F.EOD)]
    zones = [0, 0, 0, 0, 0]
    for x in s:
        zones[0 if x < 15 else 1 if x < 25 else 2 if x < 35 else 3 if x <= 45 else 4] += 1
    return {"base": F.at(v, start), "last": float(s.iloc[-1]), "avg": float(s.mean()),
            "hi": [float(s.max()), str(s.idxmax().date())], "lo": [float(s.min()), str(s.idxmin().date())],
            "days": zones, "n": len(s), "series": v}


def aaii_year(y, vix):
    """AAII statistics for the year, from the public readings and the private history."""
    pub = json.loads(F.AAII_PUBLIC.read_text(encoding="utf-8"))
    weeks = {}
    if F.AAII_PRIVATE.exists():
        import csv
        with F.AAII_PRIVATE.open(encoding="utf-8") as f:
            for r in csv.DictReader(f):
                weeks[r["date"]] = {"d": r["date"], "bull": float(r["bull"]), "neut": float(r["neut"]), "bear": float(r["bear"])}
    for w in pub["weeks"]:
        weeks[w["d"]] = w
    W = [w for d, w in sorted(weeks.items()) if d[:4] == str(y)]
    if not W:
        return None
    n = len(W)
    bands = [0, 0, 0, 0, 0]  # below 25, 25-35, 35-50, 50-60, above 60, as AAII_BANDS
    for w in W:
        b = w["bear"]
        bands[0 if b < 25 else 1 if b < 35 else 2 if b < 50 else 3 if b < 60 else 4] += 1
    tiers = {}
    for w in W:
        vx = F.at(vix, pd.Timestamp(w["d"]))
        tiers[tier(vx, w["bear"])] = tiers.get(tier(vx, w["bear"]), 0) + 1
    hi = max(W, key=lambda w: w["bear"])
    lo = min(W, key=lambda w: w["bear"])
    hib = max(W, key=lambda w: w["bull"])
    # The longest run of weeks with bearish above bullish.
    run = best = 0
    for w in W:
        run = run + 1 if w["bear"] > w["bull"] else 0
        best = max(best, run)
    return {"n": n, "first": W[0]["d"], "last": W[-1]["d"],
            "avg": {k: round(sum(w[k] for w in W) / n, 2) for k in ("bull", "neut", "bear")},
            "bear_hi": [hi["bear"], hi["d"]], "bear_lo": [lo["bear"], lo["d"]], "bull_hi": [hib["bull"], hib["d"]],
            "bands": bands, "tiers": {str(k): v for k, v in tiers.items()},
            "bear_over_bull": sum(w["bear"] > w["bull"] for w in W), "bear_run": best,
            "end": {k: W[-1][k] for k in ("bull", "neut", "bear")}}


def tier(vix, bear):
    """The weekly report's combined tier (build.py tier()), repeated here so the
    fetch needs nothing from build.py."""
    fear, calm = vix > 25 or bear > 50, vix < 15 or bear < 25
    if fear and calm:
        return "mixed"
    if vix > 45 and bear > 60:
        return 3
    if vix > 35 and bear > 55:
        return 2
    if fear:
        return 1
    if vix < 15 and bear < 25:
        return -2
    return -1 if calm else 0


RATES = [("DGS1MO", "1-Month Treasury"), ("DGS3MO", "3-Month Treasury"), ("DGS6MO", "6-Month Treasury"),
         ("DGS1", "1-Year Treasury"), ("DGS2", "2-Year Treasury"), ("DGS5", "5-Year Treasury"),
         ("DGS10", "10-Year Treasury"), ("DGS20", "20-Year Treasury"), ("DGS30", "30-Year Treasury"),
         ("DFII10", "10-Year Real Yield (TIPS)"), ("DFF", "Fed Funds Rate"), ("MORTGAGE30US", "30-Year Mortgage"),
         ("BAMLH0A0HYM2", "High-Yield Spread")]


def rates_year(y):
    start, end = year_bounds(y)
    out = []
    for sid, name in RATES:
        h = F.fred_series(sid)
        s = h[(h.index > start) & (h.index <= end)]
        out.append({"t": sid, "n": name, "base": float(F.upto(h, start).iloc[-1]), "last": float(s.iloc[-1]),
                    "d": str(s.index[-1].date()), "hi": [float(s.max()), str(s.idxmax().date())],
                    "lo": [float(s.min()), str(s.idxmin().date())]})
        print(sid, out[-1]["base"], out[-1]["last"])
    return out


def yoy(h, m):
    prev = m - pd.DateOffset(years=1)
    return round((float(h[m]) / float(h[prev]) - 1) * 100, 2) if m in h.index and prev in h.index else None


def economy_year(y):
    out = {}
    for sid, name in (("CPIAUCSL", "CPI"), ("CPILFESL", "Core CPI"), ("PCEPI", "PCE"), ("PCEPILFE", "Core PCE")):
        h = F.fred_series(sid)
        months = [[f"{y}-{m:02d}", yoy(h, pd.Timestamp(y, m, 1))] for m in MONTHS]
        out[sid] = {"n": name, "base": yoy(h, pd.Timestamp(y - 1, 12, 1)), "months": months}
    u = F.fred_series("UNRATE")
    out["UNRATE"] = {"n": "Unemployment", "base": float(u.get(pd.Timestamp(y - 1, 12, 1))),
                     "months": [[f"{y}-{m:02d}", float(u[pd.Timestamp(y, m, 1)]) if pd.Timestamp(y, m, 1) in u.index else None] for m in MONTHS]}
    g = F.fred_series("A191RL1Q225SBEA")
    out["GDP"] = {"n": "GDP Growth", "quarters": [[f"Q{q}", float(g[pd.Timestamp(y, 3 * q - 2, 1)]) if pd.Timestamp(y, 3 * q - 2, 1) in g.index else None] for q in range(1, 5)]}
    return out


def main(y):
    y = int(y)
    rows = []
    for t, n, g in F.TICKERS:
        r = asset(t, n, g, y)
        if r:
            rows.append(r)
            print(t, r["d"], round(r["ytd"], 2))
        else:
            print(t, "no data for", y)
    sig = {r["t"]: weekly_signals(r["t"], y) for r in rows if r["g"] in F.FUNDS}
    vx = vix_year(y)
    vseries = vx.pop("series")
    d = {"year": y, "rows": rows, "signals": sig, "vix": vx, "aaii": aaii_year(y, vseries),
         "rates": rates_year(y), "econ": economy_year(y), "fetched": pd.Timestamp.now().strftime("%Y-%m-%d %H:%M")}
    out = HERE / "data" / "recap" / f"{y}.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(d, indent=1) + "\n", encoding="utf-8", newline="\n")
    print("wrote", out)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
