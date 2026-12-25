"""Build the Yearly Investing Report (roadmap item 34): the weekly report's yearly
recap, focused on each figure's performance over the full calendar year.

Usage, from anywhere:
  python scripts/invests/weekly/recap.py YEAR --demo PATH   the page, site links absolute, to PATH
  python scripts/invests/weekly/recap.py YEAR --export PATH the Export view (US Letter, one section a page)
  python scripts/invests/weekly/recap.py YEAR               invests/weekly/<YEAR>/index.html (live)
Reads data/recap/<YEAR>.json (recap_fetch.py) and data/summary/recap-<YEAR>.json
(the Executive Summary, the one-sentence summaries of the best and worst weeks,
and the headline, written by hand in the weekly summary's style). Reuses the
weekly report's template, styles, colors and Export from template.html and
build.py, so the two read alike.
"""
import datetime as dt, json, pathlib, re, sys
import build as W

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent.parent.parent
E, C, B, rich, sg, cl = W.E, W.C, W.B, W.rich, W.sg, W.cl
MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
IDX = ["SPY", "QQQ", "IWM", "DIA", "RSP", "VUG", "VTV", "VIG", "VBR", "VT", "VTI", "VXUS"]

EXTRA_CSS = """
  .tt td.why { white-space:normal; text-align:left; min-width:240px; line-height:1.35; font-size:0.86rem; }
  .tt .dt { color:var(--muted); font-size:max(12px, 0.8em); }
  .mt td, .mt th { padding:6px 5px; }
  .slide.cont { margin-top:22px; } .slide.cont > .sh.s3 { margin-top:0; }
  .duo2 { display:grid; grid-template-columns:1fr 1fr; gap:18px; align-items:start; }
  @media (max-width:640px) { .duo2 { grid-template-columns:1fr; } }
"""


def day(s, year=False):
    d = dt.date.fromisoformat(s)
    return f"{d:%b} {d.day}" + (f", {d.year}" if year else "")


def pct(v, d=1):
    return "<td class='mut'>n/a</td>" if v is None else f"<td class='{cl(round(v, d))}'>{sg(v, d, '%')}</td>"


def bps(v, fear=True):
    """A rate change in bps: red when it rose, green when it fell (the Rates table's rule)."""
    n = round(v * 100)
    return f"<td class='{cl(-n) if fear else cl(n)}'>{sg(n, 0, ' bps')}</td>"


def name(r):
    return f"<b>{E(r['t'])}</b> <span class='fn'>{E(W.short(r))}</span>" if r["g"] in ("idx", "sec") else f"<b>{E(r['n'])}</b>"


def label(r):
    return r["t"] if r["g"] in ("idx", "sec") else r["n"]


def quarters(r):
    out = []
    for q in range(4):
        ms = [r["months"].get(str(m)) for m in range(3 * q + 1, 3 * q + 4)]
        ms = [m for m in ms if m is not None]
        if not ms:
            out.append(None)
            continue
        v = 1.0
        for m in ms:
            v *= 1 + m / 100
        out.append((v - 1) * 100)
    return out


def best_worst_month(r):
    ms = [(int(k), v) for k, v in r["months"].items()]
    b, w = max(ms, key=lambda x: x[1]), min(ms, key=lambda x: x[1])
    cell = lambda m: f"<td><span class='dt'>{MON[m[0] - 1]}</span> <span class='{cl(round(m[1], 1))}'>{sg(m[1], 1, '%')}</span></td>"
    return cell(b) + cell(w)


def status(r):
    return W.ret_status(r.get("ma200"), r.get("range"))


def head(title, key, extra=""):
    return W.head(title, key, extra=extra)


def tile(k, v, cls, d):
    return f"<div class='tile'><div class='k'>{k}</div><div class='v {cls}'>{v}</div><div class='d'>{d}</div></div>"


def headline_tile(x, D, R, rates):
    """One Headline Numbers tile, chosen per year in data/summary/recap-<year>.json
    ("tiles"), so the tiles follow what the Executive Summary calls out. Kinds:
    ytd (a ticker's year), dd (a ticker's deepest drop), week (SPY's best or worst
    week), vix (the year's highest close), aaii (the highest bearish reading),
    rate (a FRED rate's level and change), econ (an inflation rate or unemployment)."""
    Y = D["year"]
    (kind, key), = x.items()
    if kind == "ytd":
        r = R[key]
        what = "Total return" if r["g"] in ("idx", "sec") else "Price change"
        extra = ""
        if r["dd"] and r["dd"]["pct"] <= -20 and not r["dd"]["rec"]:
            extra = f"; {-r['dd']['pct']:.1f}% below its {day(r['dd']['peak'])} high"
        return tile(E(r["n"]), sg(r["ytd"], 1, "%"), cl(round(r["ytd"], 1)), f"{what}, {Y}{extra}")
    if kind == "dd":
        r, dd = R[key], R[key]["dd"]
        cls = "k-r3" if dd["pct"] <= -20 else "k-r2" if dd["pct"] <= -10 else "k-r1"
        back = f"back at high {day(dd['rec'])}" if dd["rec"] else "not yet back at high"
        return tile(f"{E(key)} Deepest Drop", sg(dd["pct"], 1, "%"), cls, f"{day(dd['peak'])} to {day(dd['trough'])}; {back}")
    if kind == "week":
        w = sorted(R["SPY"]["weeks"], key=lambda w: w[1])
        d, v = w[-1] if key == "best" else w[0]
        return tile(f"SPY {'Best' if key == 'best' else 'Worst'} Week", sg(v, 1, "%"), cl(round(v, 1)), f"Week ending {day(d)}")
    if kind == "vix":
        V = D["vix"]
        return tile("VIX Highest Close", f"{V['hi'][0]:.1f}", W.fear_class(W.vix_band(V["hi"][0])[0], W.VIX_BANDS), f"{day(V['hi'][1])}; year end {V['last']:.1f}")
    if kind == "aaii":
        A = D["aaii"]
        return tile("AAII Highest Bearish", f"{A['bear_hi'][0]:.1f}%", W.fear_class(W.aaii_band(A["bear_hi"][0])[0], W.AAII_BANDS), f"Week of {day(A['bear_hi'][1])}; year end {A['end']['bear']:.1f}%")
    if kind == "rate":
        r = rates[key]
        n = round((r["last"] - r["base"]) * 100)
        return tile(E(r["n"]), f"{r['last']:.2f}%", "", f"<span class='{cl(-n)}'>{sg(n, 0, ' bps')}</span> from {r['base']:.2f}%")
    if kind == "econ":
        e = D["econ"][key]
        vals = [(m, v) for m, v in e["months"] if v is not None]
        m, v = vals[-1]
        ch = v - e["base"]
        lab = "Unemployment" if key == "UNRATE" else f"{e['n']} Inflation"
        return tile(lab, f"{v:.1f}%", "", f"{MON[int(m[5:]) - 1]}; <span class='{cl(-round(ch, 1))}'>{sg(ch, 1)}</span> from {e['base']:.1f}% in Dec {Y - 1}")
    raise ValueError(f"unknown tile kind {kind}")


def build(D, S):
    Y = D["year"]
    R = {r["t"]: r for r in D["rows"]}
    rates = {r["t"]: r for r in D["rates"]}
    secs = [r for r in D["rows"] if r["g"] == "sec"]
    idx = [R[t] for t in IDX if t in R]
    out = []

    # 1. The Year: the Executive Summary, the headline numbers and the best and
    # worst weeks (owner, 2026-12-24: one section). On the website it reads as one
    # section; the Export gives each part its own page, each titled The Year.
    paras = "".join(f"<p class='para'>{rich(p)}</p>" for p in S["summary"])
    tiles = "".join(headline_tile(x, D, R, rates) for x in S["tiles"])
    spy_w = R["SPY"]["weeks"]
    qqq = {d: v for d, v in R["QQQ"]["weeks"]}
    vx = {d: v for d, v in R["VXUS"]["weeks"]}
    srt = sorted(spy_w, key=lambda x: x[1])

    def w_rows(ws):
        h = ""
        for d, v in ws:
            why = S["weeks"].get(d)
            assert why, f"no summary for the week ending {d} in data/summary/recap-{Y}.json"
            h += (f"<tr><td><b>{day(d)}</b></td>" + pct(v) + pct(qqq.get(d)) + pct(vx.get(d)) + f"<td class='why'>{E(why)}</td></tr>")
        return h
    wh = lambda t, sub=False: f"<tr{' class=' + chr(39) + 'tsub' + chr(39) if sub else ''}><th>{t}</th><th>SPY</th><th>QQQ</th><th>VXUS</th><th style='text-align:left'>What Happened</th></tr>"
    n_up = sum(v > 0 for _, v in spy_w)
    out.append(
        "<section class='slide' id='p-summary'>" + head("The Year", "summary")
        + f"<p class='lede'>The year {Y}: what happened, its headline numbers, and its best and worst weeks. Every figure runs from the last close of {Y - 1} to the last close of {Y}.</p>"
        + f"<div class='card exec'><div class='twh'>Executive Summary</div>{paras}</div></section>")
    out.append(
        "<section class='slide cont' id='p-numbers' data-title='The Year'><div class='sh s3'><h3>Headline Numbers</h3></div>"
        + f"<div class='tiles'>{tiles}</div></section>")
    out.append(
        "<section class='slide cont' id='p-weeks' data-title='The Year'><div class='sh s3'><h3>Best and Worst Weeks</h3><button class='btn explain' type='button' data-x='weeks'>Explain</button></div>"
        + f"<p class='lede'>SPY's three best and three worst weeks of {Y}, each dated by its last trading day, with what moved the market. SPY rose in {n_up} of {len(spy_w)} weeks.</p>"
        + "<div class='card wrap'><table class='tt'>" + wh("Best Weeks") + w_rows(srt[::-1][:3]) + wh("Worst Weeks", True) + w_rows(srt[:3]) + "</table></div></section>")

    # 2. Returns
    def ret_rows(rows):
        h = ""
        for r in rows:
            h += f"<tr><td>{name(r)}</td>" + pct(r["ytd"]) + "".join(pct(q) for q in quarters(r)) + best_worst_month(r) + status(r) + "</tr>"
        return h
    hdr = lambda t, sub=False: (f"<tr{' class=' + chr(39) + 'tsub' + chr(39) if sub else ''}><th>{t}</th><th>{Y}</th><th>Q1</th><th>Q2</th><th>Q3</th><th>Q4</th>"
                                "<th>Best Month</th><th>Worst Month</th><th class='st'>Status</th></tr>")
    up = sum(r["ytd"] > 0 for r in secs)
    out.append(
        "<section class='slide dense' id='p-returns'>" + head("Returns", "returns")
        + f"<p class='lede'>Each fund's total return for {Y}, dividends reinvested, by quarter, with its best and worst month. Status is where it ended the year.</p>"
        + "<div class='card wrap'><table class='tt'>" + hdr("Major Funds") + ret_rows(idx) + hdr("Sectors", True)
        + ret_rows(sorted(secs, key=lambda r: -r["ytd"])) + "</table></div>"
        + f"<p class='lead'>{up} of {len(secs)} sectors rose in {Y}; sectors are listed from best to worst.</p></section>")

    # 3. Month by Month
    def m_rows(rows):
        h = ""
        for r in rows:
            h += f"<tr><td><b>{E(r['t'])}</b></td>" + "".join(pct(r["months"].get(str(m))) for m in range(1, 13)) + pct(r["ytd"]).replace("<td", "<td style='font-weight:700'") + "</tr>"
        return h
    mh = lambda t, sub=False: f"<tr{' class=' + chr(39) + 'tsub' + chr(39) if sub else ''}><th>{t}</th>" + "".join(f"<th>{m}</th>" for m in MON) + f"<th>{Y}</th></tr>"
    spy_up = sum(v > 0 for v in R["SPY"]["months"].values())
    out.append(
        "<section class='slide dense' id='p-months'>" + head("Month by Month", "months")
        + f"<p class='lede'>Each month's total return, green up and red down, with the full year at the end. SPY rose in {spy_up} of 12 months.</p>"
        + "<div class='card wrap'><table class='tt mt'>" + mh("Major Funds") + m_rows(idx) + mh("Sectors", True) + m_rows(secs) + "</table></div></section>")

    # 5. Highs, Lows and Drawdowns
    def dd_cls(p):
        return "k-r3" if p <= -20 else "k-r2" if p <= -10 else "k-r1"

    def d_rows(rows):
        h = ""
        for r in rows:
            dd = r["dd"]
            back = (f"{day(dd['rec'])} <span class='dt'>({dd['days']} days)</span>" if dd["rec"] else "<span class='mut'>Not yet</span>")
            h += (f"<tr><td>{name(r)}</td><td>{day(r['hi'][1])}</td><td>{day(r['lo'][1])}</td>"
                  f"<td class='{dd_cls(dd['pct'])}'>{sg(dd['pct'], 1, '%')}</td><td>{day(dd['peak'])}</td><td>{day(dd['trough'])}</td><td>{back}</td></tr>")
        return h
    dh = lambda t, sub=False: (f"<tr{' class=' + chr(39) + 'tsub' + chr(39) if sub else ''}><th>{t}</th><th>High Close</th><th>Low Close</th><th>Deepest Drop</th>"
                               "<th>From High</th><th>To Low</th><th>Back at High</th></tr>")
    spy = R["SPY"]["dd"]
    out.append(
        "<section class='slide dense' id='p-drawdowns'>" + head("Highs, Lows and Drawdowns", "drawdowns")
        + f"<p class='lede'>The date of each fund's highest and lowest close of {Y}, its deepest fall from a high during the year, and when it got back to that high, counted in trading days from the low.</p>"
        + "<div class='card wrap'><table class='tt'>" + dh("Major Funds") + d_rows(idx) + dh("Sectors", True) + d_rows(secs) + "</table></div>"
        + f"<p class='lead'>Drops of 10% or more are a {C('k-r2', 'correction')}, 20% or more a {C('k-r3', 'bear market')}. SPY fell {sg(spy['pct'], 1, '%')} from {day(spy['peak'])} to {day(spy['trough'])}.</p>".replace("\x01k-r2\x02", "<span class='k-r2'>").replace("\x01k-r3\x02", "<span class='k-r3'>").replace("\x03", "</span>")
        + "</section>")

    # 6. Biggest Movers
    allr = sorted(D["rows"], key=lambda r: -r["ytd"])

    def mv(rows):
        return "".join(f"<tr><td>{name(r)}</td>" + pct(r["ytd"]) + "</tr>" for r in rows)
    out.append(
        "<section class='slide' id='p-movers'>" + head("Biggest Movers", "movers")
        + f"<p class='lede'>The ten biggest gains and ten biggest losses of {Y} across every fund, sector, commodity, coin and currency in the report ({len(allr)} in all).</p>"
        + "<div class='duo2'><div class='card wrap'><table class='tt'><tr><th>Top 10</th><th>" + str(Y) + "</th></tr>" + mv(allr[:10]) + "</table></div>"
        + "<div class='card wrap'><table class='tt'><tr><th>Bottom 10</th><th>" + str(Y) + "</th></tr>" + mv(allr[::-1][:10]) + "</table></div></div></section>")

    # 7. Sentiment and VIX
    V, A = D["vix"], D["aaii"]
    vcls = lambda v: W.fear_class(W.vix_band(v)[0], W.VIX_BANDS)
    zones = "".join(f"<tr><td class='{W.FEAR_TEXT[i]}'><b>{E(b[1])}</b></td><td>{E(b[3])}</td><td>{V['days'][i]}</td><td>{V['days'][i] / V['n'] * 100:.0f}%</td></tr>"
                    for i, b in enumerate(W.VIX_BANDS))
    vt = ("<div class='tiles'>" + tile("VIX at Year End", f"{V['last']:.1f}", vcls(V["last"]), f"<span class='{cl(-round(V['last'] - V['base'], 1))}'>{sg(V['last'] - V['base'], 1)}</span> from {V['base']:.1f}")
          + tile("Average Close", f"{V['avg']:.1f}", vcls(V["avg"]), f"{V['n']} trading days")
          + tile("Highest Close", f"{V['hi'][0]:.1f}", vcls(V["hi"][0]), day(V["hi"][1])) + "</div>")
    a_part = ""
    if A:
        pub = json.loads((HERE / "data" / "aaii.json").read_text(encoding="utf-8"))["published"]["avg"]
        acls = lambda v: W.fear_class(W.aaii_band(v)[0], W.AAII_BANDS)
        bands = "".join(f"<tr><td class='{W.FEAR_TEXT[i]}'><b>{E(b[1])}</b></td><td>{E(b[3])}</td><td>{A['bands'][i]}</td></tr>" for i, b in enumerate(W.AAII_BANDS))
        a_part = (f"<h3 class='sub2'>AAII Investor Sentiment</h3><div class='tiles'>"
                  + tile("Average Bearish", f"{A['avg']['bear']:.1f}%", acls(A["avg"]["bear"]), f"Long-run average {pub['bear']:.1f}%")
                  + tile("Average Bullish", f"{A['avg']['bull']:.1f}%", "", f"Long-run average {pub['bull']:.1f}%")
                  + tile("Highest Bearish", f"{A['bear_hi'][0]:.1f}%", acls(A["bear_hi"][0]), f"Week of {day(A['bear_hi'][1])}") + "</div>"
                  + "<div class='duo2' style='margin-top:12px'><div class='card wrap'><table class='tt'><tr><th>VIX Zone</th><th>Range</th><th>Days</th><th>Share</th></tr>" + zones + "</table></div>"
                  + "<div class='card wrap'><table class='tt'><tr><th>Bearish Zone</th><th>Range</th><th>Weeks</th></tr>" + bands + "</table></div></div>"
                  + f"<p class='lead'>Bearish readings topped bullish ones in {A['bear_over_bull']} of {A['n']} weeks, the longest run {A['bear_run']} weeks in a row. "
                  + f"The lowest bearish reading was {A['bear_lo'][0]:.1f}% (week of {day(A['bear_lo'][1])}), and the year ended at {A['end']['bear']:.1f}%.</p>")
    else:
        a_part = "<div class='card wrap'><table class='tt'><tr><th>VIX Zone</th><th>Range</th><th>Days</th><th>Share</th></tr>" + zones + "</table></div>"
    out.append(
        "<section class='slide' id='p-sentiment'>" + head("Sentiment and VIX", "sentiment")
        + f"<p class='lede'>How fearful the market was over {Y}: the VIX each trading day and the AAII survey each week, sorted into the Index &amp; ETF Method's zones.</p>"
        + vt + a_part + "</section>")

    # 8. Signals
    tiers = A["tiers"] if A else {}
    order = ["3", "2", "1", "0", "-1", "-2", "mixed"]
    t_tiles = "".join(f"<div><div class='k'>{rich(W.tier_name(int(k) if k != 'mixed' else 'mixed'))}</div><div class='v'>{tiers[k]}</div><div class='d'>{'week' if tiers[k] == 1 else 'weeks'}</div></div>" for k in order if k in tiers)

    def s_rows(rows):
        h = ""
        for r in rows:
            s = D["signals"][r["t"]]
            st, ca = sum(x[1] >= 2 for x in s), sum(x[2] >= 2 for x in s)
            h += (f"<tr><td>{name(r)}</td><td class='{'s-strong' if st else 'mut'}'>{st}</td><td class='{'s-caution' if ca else 'mut'}'>{ca}</td><td class='mut'>{len(s)}</td></tr>")
        return h
    sh = lambda t, sub=False: f"<tr{' class=' + chr(39) + 'tsub' + chr(39) if sub else ''}><th>{t}</th><th>2+ Strong</th><th>2+ Caution</th><th>Weeks</th></tr>"
    out.append(
        "<section class='slide dense' id='p-signals'>" + head("Signals", "signals")
        + f"<p class='lede'>How often the method's timing signals fired in {Y}, read at the end of each week as the weekly report reads them.</p>"
        + (f"<h3 class='sub2' style='margin-top:0'>AAII and VIX Combined, Weeks in Each Tier</h3><div class='mx' style='margin-top:0'>{t_tiles}</div>" if t_tiles else "")
        + "<h3 class='sub2'>Weeks With 2 or More of a Fund's Own Signals</h3><div class='card wrap'><table class='tt'>" + sh("Major Funds") + s_rows(idx) + sh("Sectors", True) + s_rows(secs) + "</table></div>"
        + "<p class='key'>Each fund's own three signals are its RSI, its place in its 52-week range and its gap to its 200-day average.</p></section>")

    # 9. Rates and Economy
    def r_rows(keys):
        h = ""
        for k in keys:
            r = rates[k]
            h += (f"<tr><td><b>{E(r['n'])}</b></td><td>{r['base']:.2f}%</td><td><b>{r['last']:.2f}%</b></td>" + bps(r["last"] - r["base"])
                  + f"<td>{r['hi'][0]:.2f}% <span class='dt'>{day(r['hi'][1])}</span></td><td>{r['lo'][0]:.2f}% <span class='dt'>{day(r['lo'][1])}</span></td></tr>")
        return h
    ec = D["econ"]

    def e_row(k):
        e = ec[k]
        vals = [(m, v) for m, v in e["months"] if v is not None]
        last_m, last = vals[-1]
        hi, lo = max(vals, key=lambda x: x[1]), min(vals, key=lambda x: x[1])
        chg = last - e["base"]
        return (f"<tr><td><b>{E(e['n'])}</b></td><td>{e['base']:.1f}%</td><td><b>{last:.1f}%</b> <span class='dt'>{MON[int(last_m[5:]) - 1]}</span></td>"
                f"<td class='{cl(-round(chg, 1))}'>{sg(chg, 1)}</td><td>{hi[1]:.1f}% <span class='dt'>{MON[int(hi[0][5:]) - 1]}</span></td><td>{lo[1]:.1f}% <span class='dt'>{MON[int(lo[0][5:]) - 1]}</span></td></tr>")
    gdp = ", ".join(f"{q} {C(cl(round(v, 1)), sg(v, 1, '%') if v < 0 else f'{v:.1f}%')}" for q, v in ec["GDP"]["quarters"] if v is not None)
    missing = [MON[int(m[5:]) - 1] for m, v in ec["CPIAUCSL"]["months"] if v is None]
    out.append(
        "<section class='slide dense xdense' id='p-rates'>" + head("Rates and Economy", "rates")
        + f"<p class='lede'>Where yields, the Fed funds rate and the economy started and ended {Y}. A rise in a rate is red and a fall green, as on the weekly Rates page.</p>"
        + f"<div class='card wrap'><table class='tt'><tr><th>Rate</th><th>Dec 31, {Y - 1}</th><th>Dec 31, {Y}</th><th>Change</th><th>High</th><th>Low</th></tr>"
        + r_rows([r["t"] for r in D["rates"]]) + "</table></div>"
        + f"<h3 class='sub2'>Inflation and Jobs</h3><div class='card wrap'><table class='tt'><tr><th>12-Month Rate</th><th>Dec {Y - 1}</th><th>Latest</th><th>Change</th><th>High</th><th>Low</th></tr>"
        + "".join(e_row(k) for k in ("CPIAUCSL", "CPILFESL", "PCEPI", "PCEPILFE", "UNRATE")) + "</table></div>"
        + f"<p class='lead'>GDP growth (annualized) by quarter: {rich(gdp)}."
        + (f" No CPI or unemployment figure was published for {', '.join(missing)} {Y}." if missing else "") + "</p></section>")

    # 10. Other Markets
    def o_rows(rows):
        h = ""
        for r in rows:
            fmt = lambda x: f"{x:,.0f}" if x >= 1000 else f"{x:.4f}" if x < 1 else W.money(x)
            h += f"<tr><td>{name(r)}</td><td>{fmt(r['base'])}</td><td><b>{fmt(r['last'])}</b></td>" + pct(r["ytd"]) + best_worst_month(r) + status(r) + "</tr>"
        return h
    oh = lambda t, sub=False: (f"<tr{' class=' + chr(39) + 'tsub' + chr(39) if sub else ''}><th>{t}</th><th>Start</th><th>End</th><th>{Y}</th>"
                               "<th>Best Month</th><th>Worst Month</th><th class='st'>Status</th></tr>")
    cmd = [r for r in D["rows"] if r["g"] == "cmd" and not r["t"].endswith("-USD")]
    cry = [r for r in D["rows"] if r["t"].endswith("-USD")]
    fx = [r for r in D["rows"] if r["g"] == "oth"]
    out.append(
        "<section class='slide dense xdense' id='p-other'>" + head("Other Markets", "other")
        + f"<p class='lede'>Commodities, crypto and currencies over {Y}: price at the start and end of the year and the change. Each currency is its value in US dollars, so a rise means it got stronger; the US Dollar is the Dollar Index.</p>"
        + "<div class='card wrap'><table class='tt'>" + oh("Commodities") + o_rows(cmd) + oh("Crypto", True) + o_rows(cry) + oh("Currencies", True) + o_rows(fx) + "</table></div></section>")
    return "\n".join(out)


SITE = "https://azqato.com/invests/"


def page(Y, demo):
    D = json.loads((HERE / "data" / "recap" / f"{Y}.json").read_text(encoding="utf-8"))
    S = json.loads((HERE / "data" / "summary" / f"recap-{Y}.json").read_text(encoding="utf-8"))
    p = (HERE / "template.html").read_text(encoding="utf-8")
    rep = [
        ("<title>Weekly Investing Report - Azqato Invests</title>", f"<title>Yearly Report, {Y} - Azqato Invests</title>"),
        ('content="Every Friday: major index and sector returns, AAII sentiment, the VIX, RSI, 52-week and 200-day timing signals, bond yields and commodities, read against the Index &amp; ETF Method. Printable export."',
         f'content="The {Y} Yearly Investing Report: full-year returns for major funds and sectors, month by month, the best and worst weeks, drawdowns, sentiment, signals, rates and other markets. Printable export."'),
        ('<link rel="canonical" href="https://azqato.com/invests/weekly/">', f'<link rel="canonical" href="{SITE}weekly/{Y}/">'),
        ("<!-- Built by scripts/invests/weekly/build.py from template.html, explain.html and data/<friday>.json; edit those, not this file. -->",
         "<!-- Built by scripts/invests/weekly/recap.py from template.html, recap_explain.html and data/recap/<year>.json; edit those, not this file. -->"),
        (".big .lab { font-weight:700; font-size:1.1rem; }\n</style>", ".big .lab { font-weight:700; font-size:1.1rem; }" + EXTRA_CSS + "</style>"),
        ("<h1>Weekly Investing Report</h1>", "<h1>Yearly Investing Report</h1>"),
        ('<span aria-current="page">Weekly Report</span><span aria-hidden="true">/</span><a href="archive/index.html">Past Reports</a>',
         f'<a href="../index.html">Weekly Report</a><span aria-hidden="true">/</span><a href="../archive/index.html">Past Reports</a><span aria-hidden="true">/</span><span aria-current="page">{Y} Recap</span>'),
        ("Prices from Yahoo Finance, sentiment from AAII, the high-yield spread from FRED.", "Prices from Yahoo Finance, sentiment from AAII, rates and the economy from FRED."),
        ("<a href='https://azqato.com/invests/weekly/'>Azqato Invests</a><small><a class='plain' href='https://azqato.com/invests/weekly/'>Weekly Investing Report</a>",
         f"<a href='{SITE}weekly/{Y}/'>Azqato Invests</a><small><a class='plain' href='{SITE}weekly/{Y}/'>Yearly Investing Report</a>"),
        ("<title>Weekly Investing Report, \" + esc", "<title>Yearly Investing Report, \" + esc"),
        ('a.download = "Weekly Investing Report, "', 'a.download = "Yearly Investing Report, "'),
        ("title=\"Download the report as a US Letter HTML file, one section per page\"", "title=\"Download the recap as a US Letter HTML file, one section per page\""),
        ('var sh = c.querySelector(".sh:not(.s3)"), title = sh ? sh.querySelector("h2").textContent : "";',
         'var sh = c.querySelector(".sh:not(.s3)"), title = sh ? sh.querySelector("h2").textContent : (s.dataset.title || "");'),
    ]
    for a, b in rep:
        assert p.count(a) == 1, a[:60]
        p = p.replace(a, b)
    # One folder deeper than the latest weekly report (invests/weekly/<YEAR>/).
    p = p.replace('href="../indices', 'href="../../indices').replace('href="../index.html">Azqato', 'href="../../index.html">Azqato')
    p = p.replace('<a href="../index.html">Azqato Invests</a> ·', '<a href="../../index.html">Azqato Invests</a> ·')
    fill = {"__SECTIONS__": build(D, S), "__EXPLAIN__": (HERE / "recap_explain.html").read_text(encoding="utf-8").strip(),
            "__SUB__": "<a class='discord' href='https://discord.com/invite/6bnZFtNd5p'>Discord</a> · " + f"Full Year {Y}"
            + " · <a class='discord' href='../archive/index.html'>Past Reports</a>", "__WEEK__": str(Y), "__FETCHED__": D["fetched"]}
    for k, v in fill.items():
        assert p.count(k) == 1, k
        p = p.replace(k, v)
    if demo:
        for rel, url in (("../../indices/method.html", SITE + "indices/method"), ("../../indices/index.html", SITE + "indices/"),
                         ("../../index.html", SITE), ("../archive/index.html", SITE + "weekly/archive/"), ("../index.html", SITE + "weekly/")):
            p = p.replace(f'href="{rel}', f'href="{url}').replace(f"href='{rel}", f"href='{url}")
        assert 'href="../' not in p and "href='../" not in p, "a relative site link is left in the demo"
        p = p.replace('<nav class="crumbs"', W.DEMO_NOTE + '<nav class="crumbs"', 1)
    return p


def export(Y, out):
    import tempfile
    from playwright.sync_api import sync_playwright
    with tempfile.TemporaryDirectory() as tmp:
        f = pathlib.Path(tmp) / "index.html"
        f.write_text(page(Y, True), encoding="utf-8", newline="\n")
        with sync_playwright() as pw:
            b = pw.chromium.launch()
            pg = b.new_page()
            errs = []
            pg.on("pageerror", lambda e: errs.append(str(e)))
            pg.goto(f.as_uri())
            rep = pg.evaluate("buildReport()")
            b.close()
    if errs:
        sys.exit("script error: " + "; ".join(errs))
    pathlib.Path(out).write_text(rep, encoding="utf-8", newline="\n")
    print("wrote export", out)


if __name__ == "__main__":
    a = sys.argv[1:]
    if len(a) == 3 and a[1] == "--demo":
        pathlib.Path(a[2]).write_text(page(int(a[0]), True), encoding="utf-8", newline="\n")
        print("wrote demo", a[2])
    elif len(a) == 3 and a[1] == "--export":
        export(int(a[0]), a[2])
    elif len(a) == 1:
        out = ROOT / "invests" / "weekly" / a[0] / "index.html"
        out.parent.mkdir(exist_ok=True)
        out.write_text(page(int(a[0]), False), encoding="utf-8", newline="\n")
        print("wrote", out.relative_to(ROOT))
    else:
        sys.exit(__doc__)
