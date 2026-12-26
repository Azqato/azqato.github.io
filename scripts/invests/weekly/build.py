"""Build the Weekly Investing Report page from one week's saved data.

Usage, from anywhere:  python scripts/invests/weekly/build.py 2026-11-13
To try changes before they go live:  build.py 2026-11-13 --demo PATH
writes a standalone copy to PATH instead (the site's links made absolute, a
"Demo" note on top) and leaves invests/weekly/index.html alone.
Reads data/<friday>.json (written by fetch.py), renders every section, fills
template.html with them and the popups in explain.html, and writes two pages:
invests/weekly/<YYYYMMDD>/index.html, that week's permanent copy (its own address,
/invests/weekly/20261127/, kept as published), and, when <friday> is the newest
report, invests/weekly/index.html, the latest report with links to the past
ones. It also adds the dated address to invests/sitemap.xml. Changes nothing
else; rebuilding an older Friday rewrites only that week's copy.

The page is roadmap item 23 in docs/PRD.md, launched in 2.41.0: the Invests
sidebar, Home, the Indices & ETFs page, the sitemap and search link to it
(EXTRA_PAGES in scripts/invests/site.py). Claude Code updates it when the owner asks.

The labels follow the Index & ETF Method page (invests/indices/method.html):
the VIX and AAII action levels, the three technical timing signals, the
combined AAII and VIX tiers, and the "What Strong Signals Look Like" table.
Where the method leaves a band undefined, the owner approved these fills
(2026-11-14): RSI 60 to 70 "Elevated", 52-week range 75 to 90% "Upper",
within 2% of the 200-day average "Average". Every label is one word. The
report describes; it gives no posture or advice (owner's rule), so it shows the
method's "What It Signals" text but never its "Recommended Posture".
"""
import math, os, re, datetime as dt, html, json, pathlib, sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent.parent.parent
OUT = ROOT / "invests" / "weekly" / "index.html"
METHOD = "../indices/method.html"

# ---------------------------------------------------------------- the method's rules
# Each band: (upper bound, label, signal, range text). Signal is the method's
# "What Strong Signals Look Like" column: strong, neutral or caution.
VIX_BANDS = [(15, "Complacent", "caution", "below 15"), (25, "Moderate", "neutral", "15 to 25"),
             (35, "Elevated", "neutral", "25 to 35"), (45, "High", "strong", "35 to 45"),
             (999, "Crisis", "strong", "above 45")]
VIX_SAYS = {  # the method's "What It Signals" column, word for word
    "Complacent": "Investors are not pricing in risk. Protective positioning is minimal. Assets are likely priced near cyclical highs.",
    "Moderate": "Normal to moderately elevated uncertainty. Some hedging activity. This is the typical backdrop for equity markets over most of any given year.",
    "Elevated": "Meaningful uncertainty or a developing correction. Quality assets are being sold alongside weaker ones. Forced selling may be beginning.",
    "High": "Widespread panic. Markets are pricing in scenarios that often do not fully materialize. Most near-term bad news is already reflected in prices. Historically one of the most reliable entry windows.",
    "Crisis": "Acute market stress. Liquidity events, forced de-leveraging, or systemic fear. These moments are rare (roughly once per decade) and historically represent the highest-conviction long entry in the market cycle.",
}
AAII_BANDS = [(25, "Optimism", "caution", "below 25%"), (35, "Average", "neutral", "25 to 35%"),
              (50, "Concern", "neutral", "35 to 50%"), (60, "Fear", "neutral", "50 to 60%"),
              (999, "Extreme", "strong", "above 60%")]
AAII_SAYS = {
    "Optimism": "Retail investors are overwhelmingly bullish. Most equity exposure has already been deployed. Few buyers remain to push prices meaningfully higher. March 2000 is the clearest historical example at ~17% bearish.",
    "Average": "Near the long-run baseline of approximately 31% bearish. No significant contrarian signal in either direction. Conditions are within the normal range of investor sentiment.",
    "Concern": "Sentiment is drifting above the historical average. Investors are becoming cautious. Prices and sentiment are beginning to diverge from the bullish zone.",
    "Fear": "More investors expect a market decline than at any point in the historical average range. This level has historically preceded meaningful recoveries across multiple cycles, including December 2018 and February 2003.",
    "Extreme": "Readings above 60% are historically rare and have clustered at or near major market bottoms: 2009 (~70%), 2022 (~61%), 2025 (~61%). Retail investors are at or near maximum pessimism. The selling is largely exhausted.",
}
# RSI: the method's table marks 30 to 45 as the strong range; below 30 it calls
# "deep oversold, high conviction", so both count as strong here.
RSI_BANDS = [(30, "Oversold", "strong"), (45.0001, "Pullback", "strong"), (60, "Neutral", "neutral"),
             (70.0001, "Elevated", "neutral"), (999, "Overbought", "caution")]
POS_BANDS = [(25, "Lower", "strong"), (75.0001, "Middle", "neutral"), (90, "Upper", "neutral"), (999, "High", "caution")]
MA_BANDS = [(-2, "Below", "caution"), (2.0001, "Average", "neutral"), (999, "Above", "strong")]
# The combined AAII and VIX reading (owner, 2026-12-18). Tiers 1 to 3 are the
# method's "Combining AAII with VIX" tiers, the fear side. The rest are fills the
# owner asked for, built from the method's own levels: Tier 0 when neither is
# elevated or unusually calm; the calm side from the two readings the method marks
# Caution ("Build cash. Defer new entries."), VIX below 15 and AAII bearishness
# below 25%; and Mixed when one shows high fear and the other little. The method's
# Tier 1 says "but not both simultaneously" and leaves both elevated short of
# Tier 2 undefined; it reads as Tier 1, the next tier it has not reached.
TIERS = {3: ("Maximum", "VIX above 45 and AAII bearishness above 60%."),
         2: ("Strong", "VIX above 35 and AAII bearishness above 55%."),
         1: ("Moderate", "VIX above 25 or AAII bearishness above 50%."),
         0: ("None", "Neither elevated nor unusually calm."),
         -1: ("Complacent", "VIX below 15 or AAII bearishness below 25%: one measure shows little fear."),
         -2: ("Overconfident", "VIX below 15 and AAII bearishness below 25%: both measures show little fear."),
         "mixed": ("Mixed", "The two disagree: one shows high fear (VIX above 25 or bearishness above 50%), the other little (VIX below 15 or bearishness below 25%).")}
SIG = {"strong": "Strong", "neutral": "Neutral", "caution": "Caution"}


def band(v, bands):
    for b in bands:
        if v < b[0]:
            return b
    return bands[-1]


def vix_band(v):
    b = band(v, VIX_BANDS)
    sig = "strong" if v > 35 else "caution" if v < 15 else "neutral"
    return b[1], sig, b[3]


def aaii_band(bear):
    b = band(bear, AAII_BANDS)
    sig = "strong" if bear > 60 else "caution" if bear < 25 else "neutral"
    return b[1], sig, b[3]


def tier(vix, bear):
    """The combined reading's key in TIERS (see there)."""
    fear_v, fear_a, calm_v, calm_a = vix > 25, bear > 50, vix < 15, bear < 25
    if (fear_v and calm_a) or (fear_a and calm_v):
        return "mixed"
    if vix > 45 and bear > 60:
        return 3
    if vix > 35 and bear > 55:
        return 2
    if fear_v or fear_a:
        return 1
    if calm_v and calm_a:
        return -2
    if calm_v or calm_a:
        return -1
    return 0


def tier_name(T, tone=True):
    """"Tier 1 (Moderate)" for the method's tiers and Tier 0, the word alone for
    the calm side and Mixed, colored unless tone is False."""
    word = C(TIER_TONE[T], TIERS[T][0]) if tone else TIERS[T][0]
    return f"Tier {T} ({word})" if isinstance(T, int) and T >= 0 else word


def tier_next(T):
    """The tile's one line (owner, 2026-12-18: less text): the next step up the
    scale, or what the reading means where there is none. The full rules are in
    the Explain popup."""
    return {0: "Next: Tier 1 above VIX 25 or 50% bearish.", 1: "Next: Tier 2 above VIX 35 and 55% bearish.",
            2: "Next: Tier 3 above VIX 45 and 60% bearish.", 3: "The method's highest tier.",
            -1: "Overconfident if both: VIX under 15, bearish under 25%.", -2: "Both readings unusually calm.",
            "mixed": "One fearful, one calm: neither confirms."}[T]


# Unemployment trend (roadmap item 26, owner, 2026-12-07), from a rule the
# owner shared: unemployment stable or falling, rising for 2+ months, rising
# for 4+ months. "Rising" (default, UNEMP_RULE "low"): the rate is at least
# UNEMP_GAP points above its lowest reading of the past 12 months, which a
# single 0.1-point uptick (within the survey's noise) does not reach; the count
# is how many months in a row that has held. The other rule ("streak"): how
# many months in a row the rate went up from the reading before. Backtest,
# S&P 500 1985 to 2026, price only, cash in Treasury bills, out of stocks at
# 4+: "low" cut the worst drop from -52.6% to -30.2% at about the same return
# (9.3% a year against 9.2%), in cash 22% of the time; "streak" barely
# triggers (3% of the time) and missed 2020. The page describes the trend and
# never says to reduce risk or go to cash (the report's no-posture rule).
UNEMP_RULE = os.environ.get("WEEKLY_UNEMP_RULE", "low")
UNEMP_GAP = 0.3
UNEMP_STEPS = [(4, "Rising 4+ months", "k-r3"), (2, "Rising 2+ months", "k-r1"), (0, "Stable", "k-g2")]  # one word (owner, 2026-12-07)


def unemp_trend(hist, rule=None):
    """hist: [["YYYY-MM", rate or None], ...], oldest first. Returns the latest
    reading, the 12-month low, the months-rising count and the step."""
    rule = rule or UNEMP_RULE
    known = [(m, v) for m, v in hist if v is not None]
    counts = []
    for i, (m, v) in enumerate(known):
        if rule == "streak":
            up = i > 0 and v > known[i - 1][1]
        else:
            win = [x for mm, x in known[:i + 1] if mm > f"{int(m[:4]) - 1}{m[4:]}"]  # the 12 calendar months to m
            up = v - min(win) >= UNEMP_GAP - 1e-9
        counts.append(counts[-1] + 1 if counts and up else 1 if up else 0)
    m, v = known[-1]
    win = [(mm, x) for mm, x in known if mm > f"{int(m[:4]) - 1}{m[4:]}"]
    low_m, low = min(reversed(win), key=lambda p: p[1])
    n = counts[-1]
    step = next(s for s in UNEMP_STEPS if n >= s[0])
    prev = known[-2][1] if len(known) > 1 else None
    return {"month": m, "rate": v, "prev": prev, "low": low, "low_month": low_m, "n": n,
            "label": step[1], "tone": step[2], "rule": rule, "counts": counts, "known": known}


def month_name(m, short=False):
    d = dt.date(int(m[:4]), int(m[5:7]), 1)
    return f"{d:%b} {d.year}" if short else f"{d:%B} {d.year}"


def fund_signals(r, vsig, asig):
    t = r["tech"]
    # Labels use the numbers as the page shows them (RSI and range to whole
    # numbers, the 200-day gap to one decimal), so a shown 75% is never "Middle".
    out = {"rsi": band(round(t["rsi"]), RSI_BANDS)[1:] if t["rsi"] is not None else None,
           "pos": band(round(t["pos"]), POS_BANDS)[1:] if t["pos"] is not None else None,
           "ma": band(round(t["ma200"], 1), MA_BANDS)[1:] if t["ma200"] is not None else None}
    # Only the fund's own three signals (owner, 2026-12-18): the VIX and AAII are
    # the same for every fund and have their own tiles. Until 2.59.0 the count
    # was out of 5 and included them.
    sigs = [v[1] for v in out.values() if v]
    out["strong"] = sum(s == "strong" for s in sigs)
    out["caution"] = sum(s == "caution" for s in sigs)
    return out


# ---------------------------------------------------------------- formatting
E = html.escape


def sg(n, d=1, u=""):
    # A value that rounds to zero shows no sign (sense check, 2026-11-20: a
    # spread change of -0.004 read "-0.0").
    if round(n, d) == 0:
        return f"{0:.{d}f}{u}"
    return ("+" if n >= 0 else "-") + f"{abs(n):.{d}f}{u}"


def cl(n):
    return "up" if n > 0 else "down" if n < 0 else ""


def ch(n, d=1, u=""):
    return f"<span class='{cl(round(n, d))}'>{sg(n, d, u)}</span>"


def fch(n, d=1, u=""):
    """A change in a fear reading (the VIX, the bearish share, the high-yield
    spread): red when it rose, green when it fell (owner, 2026-11-20)."""
    return f"<span class='{cl(-round(n, d))}'>{sg(n, d, u)}</span>"


# Rich text (owner, 2026-11-20): every value named in the report's text takes
# the color it has in its table, and bold marks only the key figures, never a
# whole sentence. Every change carries its sign ("fell -8.9%", "rose +17.4%");
# levels ("is 42.2%") stay unsigned. Text is built with the markers below,
# then escaped and rendered by rich().
def C(cls, t):
    return f"\x01{cls}\x02{t}\x03" if cls else t


def B(t):
    return f"\x04{t}\x05"


def pv(n, d=1, u="%"):
    """A price or return change: green up, red down, as in the Returns tables."""
    return C(cl(round(n, d)), sg(n, d, u))


def fv(n, d=1, u=""):
    """A change in a fear reading: red up, green down."""
    return C(cl(-round(n, d)), sg(n, d, u))


def yv(n):
    """A yield change in bps: red up (a falling bond price), green down, as in the Rates table."""
    return C(cl(-round(n)), sg(n, 0, " bps"))


TONES = r"r|g|up|down|mut|bear|bull|k-[rg][123]"
ALIAS = {"r": "down", "g": "up"}


def rich(s):
    """Escape text and render its markers. The summary file writes them by hand:
    **x:...** bold and colored, {x:...} colored, x one of TONES (r red, g green)."""
    s = re.sub(rf"\*\*(?:({TONES}):)?(.+?)\*\*", lambda m: B(C(m.group(1), m.group(2)) if m.group(1) else m.group(2)), s)
    s = re.sub(rf"\{{({TONES}):(.+?)\}}", lambda m: C(m.group(1), m.group(2)), s)
    s = re.sub("\x01([^\x02]+)\x02", lambda m: f"<span class='{ALIAS.get(m.group(1), m.group(1))}'>", E(s))
    return s.replace("\x03", "</span>").replace("\x04", "<b>").replace("\x05", "</b>")


def capf(s):
    """Capitalize the first letter, skipping any markers in front of it."""
    i = 0
    while i < len(s):
        if s[i] == "\x01":
            i = s.index("\x02", i) + 1
        elif s[i] in "\x02\x03\x04\x05":
            i += 1
        else:
            return s[:i] + s[i].upper() + s[i + 1:]
    return s


def wday(D):
    """The report day's weekday name: Friday, or Thursday in a holiday week."""
    return f"{dt.date.fromisoformat(D['friday']):%A}"


def day(s, year=False):
    d = dt.date.fromisoformat(s)
    return f"{d:%b} {d.day}" + (f", {d.year}" if year else "")


def money(n):
    return f"{n:,.2f}"


def head(title, key, level=2, extra=""):
    return (f"<div class='sh{extra}'><h{level}>{title}</h{level}><button class='btn explain' type='button' "
            f"data-x='{key}'>Explain</button></div>")


def ana(points):
    return "<div class='ana'><b>What the numbers show</b>" + " ".join(points) + "</div>"


def method_link(anchor, text="Read the method"):
    return f"<a href='{METHOD}#{anchor}'>{text}</a>"


def plural(n, word):
    return f"{n} {word}" + ("" if n == 1 else "s")


def short(r):
    return r["n"].rsplit(" (", 1)[0]


CRYPTO_SUFFIX = "-USD"  # Yahoo crypto tickers, e.g. BTC-USD
SPANS = [("w", "1W"), ("m1", "1M"), ("m6", "6M"), ("ytd", "YTD"), ("y1", "1Y"), ("y5", "5Y"), ("y10", "10Y")]


# Status on the returns tables (owner, 2026-11-15): the past month's total
# return, Rising at +2% or more (green), Falling at -2% or less (red),
# otherwise Steady. Prices, so up is green, as in the change columns.
def ret_status(v, rng=None):
    """Status, the first that applies (owner, 2026-11-20), for every asset:
    Bear, 20% or more below its 52-week closing high (red); Correction, 10% or
    more below it (red); Bull, 20% or more above its 52-week closing low (green),
    which by then means within 10% of the high. Otherwise the price against its
    200-day average (owner, 2026-11-15; for funds the same gap as the Signals
    page): Rising more than 5% above, Falling more than 5% below, otherwise
    Steady. The 5% band: a 10-year test showed the method's 2% almost never reads
    Steady for crypto and natural gas."""
    # Only the word is shown (owner, 2026-12-18: "just have Status instead of
    # Status %"). The figure that decides it is still worked out here: the
    # distance from the 52-week high for Bear and Correction, from the low for
    # Bull, and the 200-day gap otherwise. From 2026-11-20 to 2.58.0 it was
    # shown in brackets in its own % column.
    def td(c, word, n):
        return f"<td class='{c} st'>{word}</td>"
    # Decide on the figure rounded to one decimal, as when it was shown, so a
    # label never changes from that rule: -19.96% rounds to -20.0% and reads
    # Bear (owner, 2026-11-20).
    if rng:
        rng = {k: round(x, 1) for k, x in rng.items()}
    if v is not None:
        v = round(v, 1)
    if rng:
        if rng["hi"] <= -20:
            return td("k-r3", "Bear", rng["hi"])
        if rng["hi"] <= -10:
            return td("k-r2", "Correction", rng["hi"])
        if rng["lo"] >= 20:
            return td("k-g3", "Bull", rng["lo"])
    if v is None:
        return "<td class='mut st'>n/a</td>"
    return td("k-g1", "Rising", v) if v > 5 else td("k-r1", "Falling", v) if v < -5 else td("", "Steady", v)


def returns_table(sections, named=False):
    """One table split into sections like the bond table (owner, 2026-11-15):
    sections is [(title, rows)], each title heading its own header row. named
    labels rows by name alone, for assets whose tickers mean little (CL=F),
    and adds a Price column (owner, 2026-11-15)."""
    h = ""
    for i, (title, rows) in enumerate(sections):
        h += (f"<tr{'' if i == 0 else chr(32) + 'class=' + chr(39) + 'tsub' + chr(39)}><th>{title}</th>"
              + ("<th>Price</th>" if named else "") + "".join(f"<th>{s[1]}</th>" for s in SPANS) + "<th class='st'>Status</th></tr>") + returns_rows(rows, named)
    return f"<div class='card wrap'><table class='tt'>{h}</table></div>"


def returns_rows(rows, named=False):
    h = ""
    for r in rows:
        if named:  # prices of 1,000 or more without cents, to fit the page
            price = f"{r['last']:,.0f}" if r["last"] >= 1000 else f"{r['last']:.4f}" if r["last"] < 1 else money(r["last"])
            h += f"<tr><td><b>{E(r['n'])}</b></td><td><b>{price}</b></td>"
        else:
            h += f"<tr><td><b>{E(r['t'])}</b> <span class='fn'>{E(short(r))}</span></td>"
        for k, _ in SPANS:
            v = r["ch"][k]
            h += "<td class='mut'>n/a</td>" if v is None else f"<td class='{cl(v)}'>{sg(v, 1, '%')}</td>"
        h += ret_status(r["tech"]["ma200"] if "tech" in r else r.get("ma200"), r.get("range")) + "</tr>"
    return h


# Fear-scale colors for the VIX and AAII bands (owner, 2026-11-14): calm is
# green, the middle grey, rising fear red. Deliberately not the method's
# Strong/Caution colors, which would paint high fear green and read as "buy";
# those stay on the Timing signals tables, where the word is shown with them.
FEAR_TONES = ["zs", "zn", "zc", "zc2", "zc3"]
# Every step of a scale has its own color (owner, 2026-11-20): the shades k-g1
# (dark green) to k-g3 (bright green) and k-r1 (dark red) to k-r3 (bright red),
# brighter for the more extreme end.
FEAR_TEXT = ["k-g2", "mut", "k-r1", "k-r2", "k-r3"]
# Timing signal labels: RSI, 52-week range and 200-day, each step its own color
# (owner, 2026-11-20: Oversold bright green, Pullback dark green, Elevated dark
# red, Overbought bright red). The Strong and Caution counts are unchanged.
LABEL_TONE = {"Oversold": "k-g3", "Pullback": "k-g1", "Neutral": "mut", "Elevated": "k-r1", "Overbought": "k-r3",
              "Lower": "k-g3", "Middle": "mut", "Upper": "k-r1", "High": "k-r3",
              "Above": "k-g2", "Average": "mut", "Below": "k-r2"}
# Fear tiers green (the method's entry signals), the calm side red (its Caution
# levels), each step its own shade.
TIER_TONE = {3: "k-g3", 2: "k-g2", 1: "k-g1", 0: "mut", -1: "k-r1", -2: "k-r2", "mixed": "mut"}


def fear_class(label, bands):
    return FEAR_TEXT[[b[1] for b in bands].index(label)]


def zn(label, bands):
    """A zone named in the text, in its scale color."""
    return C(fear_class(label, bands), label)


def zone_bar(bands, lo, hi, marks, fmt):
    """A horizontal scale split into the method's bands, with markers, colored
    as a fear scale. bands: [(upper, label, signal)], marks: [(value, text, is_previous)]."""
    segs, labs, start = "", "", lo
    for i, b in enumerate(bands):
        end = min(b[0], hi)
        if end <= start:
            continue
        w = (end - start) / (hi - lo) * 100
        cls = FEAR_TONES[i]
        segs += f"<span class='{cls}' style='width:{w:.2f}%'></span>"
        labs += f"<span style='width:{w:.2f}%'>{E(b[1])}</span>"
        start = end
    m = ""
    for v, text, prev in sorted(marks, key=lambda x: not x[2]):
        x = max(0, min(100, (v - lo) / (hi - lo) * 100))
        m += f"<div class='zm{' prev' if prev else ''}' style='left:{x:.2f}%'>{'' if prev else E(text)}</div>"
    return f"<div class='zbar'><div class='ztrack'>{m}<div class='zseg'>{segs}</div></div><div class='zlab'>{labs}</div></div>"


def line_chart(series, ymin, ymax, guides, w=640, h=170, labels=None, tick=None, marks=(), ticks=None):
    """series: [(points [(x_label, y)], css color)]. guides: [(y, text)].
    tick formats the x labels (default: day). marks: [(index, text, below)] points on the first series,
    each drawn as a grey dashed line across the chart at its level, labeled at its right end
    (below is unused).
    ticks: the indexes to label on the x axis (default: about six, evenly spaced)."""
    pl, pr, pt, pb = 34, (70 if marks else 26), 8, 32
    n = max(len(s[0]) for s in series)
    X = lambda i: pl + (w - pl - pr) * (i / (n - 1) if n > 1 else 0.5)
    Y = lambda y: pt + (h - pt - pb) * (1 - (y - ymin) / (ymax - ymin))
    out = f"<svg viewBox='0 0 {w} {h}' role='img' aria-label='{E(labels or 'chart')}'>"
    for y, text in guides:
        out += (f"<line x1='{pl}' x2='{w - pr}' y1='{Y(y):.1f}' y2='{Y(y):.1f}' stroke='var(--line)' stroke-dasharray='4 4'/>"
                f"<text x='{pl - 4}' y='{Y(y) + 4:.1f}' text-anchor='end'>{E(text)}</text>")
    for pts, color in series:
        d = " ".join(f"{'M' if i == 0 else 'L'}{X(i):.1f},{Y(p[1]):.1f}" for i, p in enumerate(pts))
        # Dense lines (more points than pixels) are drawn thinner so they stay smooth.
        sw = 2.2 if len(pts) <= 300 else 1.3
        out += f"<path d='{d}' fill='none' stroke='{color}' stroke-width='{sw}' stroke-linejoin='round' stroke-linecap='round'/>"
        if len(pts) <= 12:
            out += "".join(f"<circle cx='{X(i):.1f}' cy='{Y(p[1]):.1f}' r='3' fill='{color}'/>" for i, p in enumerate(pts))
    pts = series[0][0]
    for i, text, below in marks:
        y = Y(pts[i][1])
        # High and low marks are a line across the chart at that level, in their
        # subtle grey (owner, 2026-11-15).
        out += f"<line x1='{pl}' x2='{w - pr}' y1='{y:.1f}' y2='{y:.1f}' stroke='var(--muted)' stroke-width='1' stroke-dasharray='5 3' opacity='0.7'/>"
        # Labeled at the line's right end (owner, 2026-11-15).
        out += f"<text x='{w - pr + 5}' y='{y + 4:.1f}' text-anchor='start' font-weight='600'>{E(text)}</text>"
    step = max(1, (len(pts) - 1) // 5) if len(pts) > 8 else 1
    # Default day labels name each month once, at its first label: "Oct 28,
    # Nov 4, 11, 18, 25, Dec 2, 9, 16" (owner, 2026-12-18).
    prev_month = None
    for i in (ticks if ticks is not None else range(0, len(pts), step)):
        if tick:
            text = tick(pts[i][0])
        else:
            d = dt.date.fromisoformat(pts[i][0][:10])
            text = day(pts[i][0]) if (d.year, d.month) != prev_month else str(d.day)
            prev_month = (d.year, d.month)
        out += f"<text x='{X(i):.1f}' y='{h - 4}' text-anchor='middle'>{E(text)}</text>"
    return f"<div class='chart'>{out}</svg></div>"


def month_chart(months, series, w=740, h=370, labels=None):
    """A monthly line chart on one % axis (owner, 2026-11-22: CPI, core CPI and
    the Fed funds rate over 10 years). months: ["YYYY-MM"]. series: [(name,
    values with None for a missing month, css color, decimals in the end label)].
    A missing month breaks the line, bridged by a dotted segment. Each line ends
    in a dot; its latest value is labelled at the left, in the line's color, at
    the end of a dotted guide across the chart (owner, 2026-11-22). The left axis has a tick every 0.25%. The
    current year is widened so each month carries its number (1 = January);
    a shaded band marks it. Hovering a month shows every value for it."""
    pl, pr, pt, pb = 54, 14, 8, 40
    vals = [v for _, vs, _, _ in series for v in vs if v is not None]
    ymin, ymax = min(0, math.floor(min(vals))), max(2, math.ceil(max(vals) / 2) * 2)
    n, W = len(months), w - pl - pr
    j0 = max(i for i, m in enumerate(months) if m.endswith("-01"))  # this year's January
    step = 16 if n - 1 - j0 >= 1 else 0  # px per month this year (owner, 2026-11-22)
    Wa = W - step * (n - 1 - j0)
    X = lambda i: pl + Wa * i / j0 if i <= j0 else pl + Wa + step * (i - j0)
    Y = lambda y: pt + (h - pt - pb) * (1 - (y - ymin) / (ymax - ymin))
    out = f"<svg viewBox='0 0 {w} {h}' role='img' aria-label='{E(labels or 'chart')}'>"
    if step:
        out += f"<rect x='{X(j0) - step / 2:.1f}' y='{pt}' width='{X(n - 1) - X(j0) + step:.1f}' height='{h - pt - pb}' style='fill:var(--text);fill-opacity:0.035'/>"
    # Each line's latest value sits on the left, beside the axis (owner,
    # 2026-11-22), nudged apart; an axis label it would cover is left out.
    tags = sorted([Y(v), f"{v:.{dp}f}%", color] for _, vs, color, dp in series for v in [next(v for v in reversed(vs) if v is not None)])
    for j in range(1, len(tags)):
        tags[j][0] = max(tags[j][0], tags[j - 1][0] + 14)
    for y in range(int(ymin), int(ymax) + 1, 2):
        out += f"<line x1='{pl}' x2='{w - pr}' y1='{Y(y):.1f}' y2='{Y(y):.1f}' stroke='var(--line)' stroke-dasharray='4 4'/>"
        if all(abs(Y(y) - t[0]) >= 13 for t in tags):
            out += f"<text x='{pl - 9}' y='{Y(y) + 4:.1f}' text-anchor='end'>{y}%</text>"
    for y, t, color in tags:
        out += f"<text x='{pl - 9}' y='{y + 4:.1f}' text-anchor='end' style='fill:{color};font-weight:600'>{t}</text>"
    # A tick every 0.25% on the left axis (owner, 2026-11-22), longer at each whole %.
    out += f"<line x1='{pl}' x2='{pl}' y1='{pt}' y2='{h - pb}' stroke='var(--muted)' stroke-width='1'/>"
    for q in range(int(ymin * 4), int(ymax * 4) + 1):
        out += f"<line x1='{pl - (6 if q % 4 == 0 else 3)}' x2='{pl}' y1='{Y(q / 4):.1f}' y2='{Y(q / 4):.1f}' stroke='var(--muted)' stroke-width='1'/>"
    for i, m in enumerate(months):  # a year label each January of an even year
        if m.endswith("-01") and int(m[:4]) % 2 == 0 and i < j0 - 6:
            out += f"<text x='{X(i):.1f}' y='{h - 6}' text-anchor='middle'>{m[:4]}</text>"
    if step:  # this year: each month by number, the year under them
        for i in range(j0, n):
            out += f"<text x='{X(i):.1f}' y='{h - 24}' text-anchor='middle'>{int(months[i][5:])}</text>"
        out += f"<text x='{(X(j0) + X(n - 1)) / 2:.1f}' y='{h - 6}' text-anchor='middle'>{months[j0][:4]}</text>"
    # A dotted guide across the chart at each line's latest value, in its
    # color (owner, 2026-11-22), drawn under the lines.
    for name, vs, color, dp in series:
        v = next(v for v in reversed(vs) if v is not None)
        out += f"<line x1='{pl}' x2='{w - pr}' y1='{Y(v):.1f}' y2='{Y(v):.1f}' stroke='{color}' stroke-width='1' stroke-dasharray='2 3' stroke-opacity='0.8'/>"
    for name, vs, color, dp in series:
        d, pen = "", "M"
        for i, v in enumerate(vs):
            if v is None:
                pen = "M"
                continue
            d += f"{pen}{X(i):.1f},{Y(v):.1f} "
            pen = "L"
        out += f"<path d='{d.strip()}' fill='none' stroke='{color}' stroke-width='2' stroke-linejoin='round' stroke-linecap='round'/>"
        # A month with no data inside the line is bridged with a dotted
        # segment (owner, 2026-11-22), so the gap reads as "not reported".
        have = [i for i, v in enumerate(vs) if v is not None]
        for a, b in zip(have, have[1:]):
            if b - a > 1:
                out += (f"<line x1='{X(a):.1f}' y1='{Y(vs[a]):.1f}' x2='{X(b):.1f}' y2='{Y(vs[b]):.1f}' stroke='{color}' "
                        "stroke-width='2' stroke-dasharray='1 4' stroke-linecap='round'/>")
        k = max(have)
        out += f"<circle cx='{X(k):.1f}' cy='{Y(vs[k]):.1f}' r='4.5' fill='{color}' style='stroke:var(--card)' stroke-width='2'/>"
    # Hover: one band per month, with every value for it.
    for i, m in enumerate(months):
        x0 = (X(i - 1) + X(i)) / 2 if i else X(i)
        x1 = (X(i) + X(i + 1)) / 2 if i < n - 1 else X(i)
        tip = f"{dt.date.fromisoformat(m + '-01'):%b %Y}: " + ", ".join(
            f"{name} {'n/a' if vs[i] is None else f'{vs[i]:.2f}%'}" for name, vs, _, _ in series)
        out += f"<rect class='hov' x='{x0:.1f}' y='{pt}' width='{max(x1 - x0, 1):.2f}' height='{h - pt - pb}'><title>{E(tip)}</title></rect>"
    return f"<div class='chart'>{out}</svg></div>"


# ---------------------------------------------------------------- the sections
def build(D):
    rows = D["rows"]
    grp = lambda g: [r for r in rows if r["g"] == g]
    idx, sec = grp("idx"), grp("sec")
    V, A, M = D["vix"], D["aaii"], D["mood"]
    cur = A["weeks"][-1]
    vz, vsig, vrange = vix_band(V["cur"])
    vz1 = vix_band(V["w1"])[0]
    vtop, vbot = V["cur"] >= V["hi"][0], V["cur"] <= V["lo"][0]  # a past-year high or low reads as such, not "100%"
    az, asig, arange = aaii_band(cur["bear"])
    T = tier(V["cur"], cur["bear"])
    U = unemp_trend(D["unrate"]) if D.get("unrate") else None
    for r in idx + sec:
        r["sig"] = fund_signals(r, vsig, asig)
    S = {}

    # --- AAII facts used on several pages
    d1 = cur["bear"] - A["w1"]["bear"] if A["w1"] else None
    dk = cur["bear"] - A["back"]["bear"] if A["back"] else None
    spread = cur["bull"] - cur["bear"]
    bb, bb_exact = A["streak"]["bearBull"]
    b50, b50_exact = A["streak"]["bear50"]
    atleast = lambda exact: "" if exact else "at least "

    # ===== 1. This week + Major indices
    best = max(idx, key=lambda r: r["ch"]["w"])
    worst = min(idx, key=lambda r: r["ch"]["w"])
    ups = sum(r["ch"]["w"] > 0 for r in idx)
    gvd = [r for r in idx if r["t"] in ("VUG", "VTV", "VIG")]
    lead = {k: max(gvd, key=lambda r: r["ch"][k]) for k in ("w", "m1", "ytd")}
    sbest = max(sec, key=lambda r: r["ch"]["w"])
    sworst = min(sec, key=lambda r: r["ch"]["w"])
    tnx = next(r for r in rows if r["t"] in ("DGS10", "^TNX"))  # ^TNX in data before 2.44.3
    top = max(idx, key=lambda r: r["sig"]["strong"])["sig"]["strong"]
    tops = [r["t"] for r in idx if r["sig"]["strong"] == top]
    cauts = [r["t"] for r in idx if r["sig"]["caution"]]
    # ===== 1b. Stock Returns (owner, 2026-11-15: renamed from Major indices
    # and sectors): one table, indices then sectors, built below once the sector
    # figures are worked out.
    idx_lead = (
        "<p class='lead'><b>Leader, growth vs value vs dividend:</b> "
        + " &nbsp;·&nbsp; ".join(f"{lab} {E(short(lead[k]))} ({lead[k]['t']} {ch(lead[k]['ch'][k], 1, '%')})" for k, lab in (("w", "1W"), ("m1", "1M"), ("ytd", "YTD")))
        + "</p>")

    # ===== 2. AAII
    avg, hi, W = A["avg"], A["hi1y"], A["weeks"]
    kk = f"{A['span']}W" if A["span"] else ""
    # This week against last week, a few weeks back and the long-run average.
    rows_a = [("Bullish", "bull", "bull"), ("Neutral", "neut", "neut"), ("Bearish", "bear", "bear"), ("Spread", None, "")]
    val = lambda w, k: (w["bull"] - w["bear"]) if k is None else w[k]
    at_ = "<tr><th></th><th>This week</th><th>1W</th>" + (f"<th>{kk}</th>" if kk else "") + "<th>Average</th></tr>"
    for lab, k, c in rows_a:
        chg = fch if k == "bear" else (lambda n: sg(n)) if k == "neut" else ch  # rising fear red (owner, 2026-11-20)
        v = val(cur, k)
        shown = sg(v) if k is None else f"{v:.1f}%"
        base = sg(avg["spread"]) if k is None else f"{avg[k]:.1f}%"
        at_ += (f"<tr><td class='{c}'>{lab}</td><td class='{c}'><b>{shown}</b></td>"
                + (f"<td>{chg(v - val(A['w1'], k))}</td>" if A["w1"] else "<td class='mut'>n/a</td>")
                + (f"<td>{chg(v - val(A['back'], k))}</td>" if kk else "")
                + f"<td class='mut'>{base}</td></tr>")
    atable = f"<div class='wrap'><table class='tt'>{at_}</table></div>"
    mx = [
        ("Change in bearish", (fch(d1) if d1 is not None else "n/a") + " <span class='mut' style='font-size:max(12px, .7em)'>1W</span>",
         (f"{fch(dk)} over {A['span']} weeks" if dk is not None else "")),
        ("In a row", f"{atleast(bb_exact)}{plural(bb, 'week')}", f"bearish above bullish; {plural(b50, 'week')} above 50%"),
    ]
    if A["pct"] is not None:
        mx.append(("Percentile", f"{A['pct']:.0f}th", f"bearish higher than {A['pct']:.0f}% of weeks since {A['first'][:4]}"))
    if len(W) >= 8:
        mx.append(("8-week average", f"{sum(w['bear'] for w in W) / len(W):.1f}%", f"bearish; bullish {sum(w['bull'] for w in W) / len(W):.1f}%"))
    mx.append(("1-year bearish high", f"<span class='bear'>{hi['bear'][0]:.1f}%</span>", f"{day(hi['bear'][1], True)}; bullish high {hi['bull'][0]:.1f}%"))
    if len(mx) < 4:
        mx.insert(0, ("Zone", f"<span class='{fear_class(az, AAII_BANDS)}'>{az}</span>", f"bearish {arange}"))
    mx = mx[:4]
    mxh = "<div class='mx'>" + "".join(f"<div><div class='k'>{k}</div><div class='v'>{v}</div><div class='d'>{d}</div></div>" for k, v, d in mx) + "</div>"
    abar = zone_bar([(b[0], b[1], b[2]) for b in AAII_BANDS], 10, 70,
                    [(cur["bear"], f"{cur['bear']:.1f}% {az}", False)] + ([(A["w1"]["bear"], f"{A['w1']['bear']:.1f}%", True)] if A["w1"] else []), None)
    trend = ""
    if len(W) >= 2:
        trend = (line_chart([([(w["d"], w["bull"]) for w in W], "var(--up)"), ([(w["d"], w["bear"]) for w in W], "var(--down)"),
                             ([(w["d"], w["neut"]) for w in W], "var(--muted)")], 10, 60, [(20, "20%"), (40, "40%"), (50, "50%")], w=420, h=165,
                            labels="AAII bullish, bearish and neutral by week")
                 + "<div class='legend'><span>Last " + plural(len(W), "week") + ":</span><span><i class='sw' style='background:var(--up)'></i>Bullish</span>"
                 + "<span><i class='sw' style='background:var(--down)'></i>Bearish</span><span><i class='sw' style='background:var(--muted)'></i>Neutral</span></div>")
    fwd = ""
    if A.get("fwd") and A["fwd"].get("bear50"):
        f50, fa = A["fwd"]["bear50"], A["fwd"]["all"]
        fwd = ("<div class='wrap' style='margin-top:12px'><table class='tt'><tr><th>Past S&amp;P 500 price change after survey weeks</th><th>Weeks</th>"
               "<th>6 months later</th><th>12 months later</th><th>Higher after 12M</th></tr>"
               + "".join(f"<tr><td>{lab}</td><td>{s['n']:,}</td><td class='{cl(s['m6'])}'>{sg(s['m6'], 1, '%')}</td><td class='{cl(s['m12'])}'>{sg(s['m12'], 1, '%')}</td><td>{s['pos12']:.0f}%</td></tr>"
                         for lab, s in (("Weeks with bearish above 50%", f50), ("All weeks", fa)))
               + "</table></div><p class='key'>Past results, not a forecast. Averages over every survey week since "
               + A["first"][:4] + "; neighbouring weeks overlap.</p>")
    bear_s, hb_s = C("bear", f"{cur['bear']:.1f}%"), C("bear", f"{hi['bear'][0]:.1f}%")
    a_pts = [f"Bearish sentiment is {bear_s}, in the {zn(az, AAII_BANDS)} zone ({arange})."]
    if d1 is not None:
        a_pts.append(f"It {'rose' if d1 >= 0 else 'fell'} {fv(d1)} points from last week"
                     + (f" and {'rose' if dk >= 0 else 'fell'} {fv(dk)} over {A['span']} weeks." if dk is not None else "."))
    a_pts.append(f"The bull-bear spread of {sg(spread)} is {abs(spread - avg['spread']):.1f} points {'below' if spread < avg['spread'] else 'above'} its long-run average of {sg(avg['spread'])}.")
    # A count of zero reads as a sentence of its own (sense check, 2026-12-04).
    # One week reads "this week", not "for 1 week in a row" (sense check, 2026-12-18).
    a_pts.append((("Bearish readings topped bullish ones this week" if bb == 1 and bb_exact else
                   f"Bearish readings have topped bullish ones for {atleast(bb_exact)}{plural(bb, 'week')} in a row")
                  + (f", and this is {'the first week' if b50 == 1 else f'week {b50}'} above 50%." if b50 else "."))
                 if bb else "Bullish readings are at or above bearish ones this week.")
    if cur["bear"] > hi["bear"][0]:
        a_pts.append(f"That is above the 1-year bearish high of {hb_s} ({day(hi['bear'][1], True)}).")
    if A["pct"] is not None:
        a_pts.append(f"It is higher than {A['pct']:.0f}% of all weekly readings since {A['first'][:4]}.")
    a_pts.append("The method gives more weight to several weeks in a row at an extreme than to a single week.")
    # AAII and market mood share one page (owner, 2026-11-15): each is a
    # sub-section; the page is assembled with the market mood section.
    aaii_part = (
        head("AAII Survey", "aaii", 3, " s3")
        + "<p class='lede'>Individual investors' six-month outlook, surveyed weekly. The method reads the bearish share as a contrarian signal.</p>"
        + "<div class='card'>"
        + f"<div class='duo'><div>{atable}</div><div>{trend}</div></div>" + abar + mxh + fwd
        + f"<p class='quote'><b>The method on {az} ({arange} bearish):</b> “{E(AAII_SAYS[az])}” {method_link('aaii-sentiment-action-levels')}</p>"
        + ana([rich(p) for p in a_pts])
        + f"<div class='src webonly'>Survey week ending {day(cur['d'], True)}. Spread is bullish minus bearish, in points. The grey tick on the bar is last week. "
        + "Source: American Association of Individual Investors, Sentiment Survey (aaii.com/sentimentsurvey)"
        + (". Averages, highs and percentiles calculated from AAII's full history.</div>" if A["hist"] else ". Averages and 1-year highs as AAII publishes them.</div>")
        + "</div>")

    # ===== 3. VIX
    v3, v3w = V["v3m"]
    ratio, ratio1 = V["cur"] / v3, V["w1"] / v3w
    # Two decimals when the two round to the same tenth, so "below" never sits
    # beside two equal numbers (2026-11-27: 23.81 against 23.82).
    vdp = 2 if f"{V['cur']:.1f}" == f"{v3:.1f}" else 1
    term = "Inverted" if ratio >= 1 else "Normal"
    gap50 = M["volatility"][2]
    vmx = [
        ("Change", fch(V["cur"] - V["w1"]) + " <span class='mut' style='font-size:max(12px, .75em)'>1W</span>", f"{fch(V['cur'] - V['m1'])} over 1M (from {V['m1']:.1f})"),
        ("Past-year percentile", *(("Highest", f"the highest close of the last {V['n']} trading days") if vtop
                                    else ("Lowest", f"the lowest close of the last {V['n']} trading days") if vbot
                                    else (f"{V['pct']:.0f}th", f"higher than {V['pct']:.0f}% of the last {V['n']} trading days"))),
        ("Past-year range", f"{V['lo'][0]:.1f} to {V['hi'][0]:.1f}", f"low {day(V['lo'][1], True)}, high {day(V['hi'][1], True)}"),
        ("Term structure", f"<span class='{'s-caution' if term == 'Inverted' else 's-neutral'}'>{term}</span>", f"VIX {V['cur']:.{vdp}f} vs 3-month VIX {v3:.{vdp}f}"),
    ]
    vmxh = "<div class='mx'>" + "".join(f"<div><div class='k'>{k}</div><div class='v'>{v}</div><div class='d'>{d}</div></div>" for k, v, d in vmx) + "</div>"
    vbar = zone_bar([(b[0], b[1], b[2]) for b in VIX_BANDS], 10, 50, [(V["cur"], f"{V['cur']:.1f}", False), (V["w1"], f"{V['w1']:.1f}", True)], None)
    days = V["days"]
    tones = FEAR_TONES

    def days_bar(days):
        n_all = sum(days)
        bar = "<div class='zseg' style='height:20px'>" + "".join(
            f"<span class='{tones[i]}' style='width:{n / n_all * 100:.2f}%' title='{VIX_BANDS[i][1]}: {n:,} days'></span>" for i, n in enumerate(days) if n) + "</div>"
        return bar + "<div class='legend'>" + "".join(f"<span><i class='sw {tones[i]}'></i>{VIX_BANDS[i][1]} {n:,}</span>" for i, n in enumerate(days)) + "<span>(trading days)</span></div>"

    dbar, dleg = days_bar(days), ""
    # All time (owner, 2026-11-15): the same zones over the full daily history.
    dall = ("<h3 class='sub2'>Days in each zone, all time</h3>" + days_bar(V["days_all"])) if V.get("days_all") else ""
    cv = [p[1] for p in V["chart"]]
    lo_i, hi_i = cv.index(min(cv)), cv.index(max(cv))
    VH = 135  # VIX chart height
    vchart = line_chart([(V["chart"], "var(--text)")], 0, max(40, max(cv) + 4), [(0, "0"), (15, "15"), (25, "25"), (35, "35")], h=VH,
                        labels="VIX daily close, past year",
                        tick=lambda s: f"{dt.date.fromisoformat(s):%b} '{dt.date.fromisoformat(s):%y}",
                        marks=[(lo_i, f"Low {cv[lo_i]:.1f}", True), (hi_i, f"High {cv[hi_i]:.1f}", False)])
    common = max(range(5), key=lambda i: days[i])
    v_pts = [f"The VIX closed the week at {V['cur']:.1f}, in the {zn(vz, VIX_BANDS)} zone ({vrange}), {'down' if V['cur'] < V['w1'] else 'up'} {fv(V['cur'] - V['w1'])} points from {V['w1']:.1f} a week ago"
             + (f", when it was in the {zn(vz1, VIX_BANDS)} zone." if vz1 != vz else "."),
             f"A month ago it was {V['m1']:.1f}.",
             ("It is the highest close of the past year" if vtop else "It is the lowest close of the past year" if vbot
              else f"Over the past year it was lower than today on {V['pct']:.0f}% of trading days") + f", and it spent {days[common]} of {V['n']} days in the {zn(VIX_BANDS[common][1], VIX_BANDS)} zone.",
             f"It sits {C(cl(-round(gap50)), f'{abs(gap50):.0f}% ' + ('above' if gap50 >= 0 else 'below'))} its 50-day average.",
             f"The VIX{f' ({V["cur"]:.2f})' if vdp == 2 else ''} is {'above' if ratio >= 1 else 'below'} the 3-month VIX ({v3:.{vdp}f}), so expected swings over the next month are {'larger' if ratio >= 1 else 'smaller'} than over the next three months"
             + (f"; a week ago the order was the other way round ({V['w1']:.1f} against {v3w:.1f})." if (ratio >= 1) != (ratio1 >= 1) else ".")]
    vall = ""
    if V.get("all"):
        VA = V["all"]
        top = max(range(len(VA)), key=lambda k: VA[k][1])
        bot = min(range(len(VA)), key=lambda k: VA[k][1])
        vall = (f"<h3 class='sub2'>Weekly close, {VA[0][0][:4]} to {VA[-1][0][:4]}</h3>"
                + line_chart([(VA, "var(--text)")], 0, VA[top][1] + 22,
                             [(v, str(v)) for v in range(0, int(VA[top][1]) + 20, 20)], h=VH, labels="VIX weekly close since 1990",
                             tick=lambda s: s[:4], marks=[(bot, f"Low {VA[bot][1]:.1f}", True), (top, f"High {VA[top][1]:.1f}", False)],
                             ticks=[k for k in range(len(VA)) if int(VA[k][0][:4]) % 5 == 0 and (k == 0 or VA[k - 1][0][:4] != VA[k][0][:4])])
)
    S["vix"] = (
        "<section class='slide'>" + head("VIX", "vix")
        + "<p class='lede'>The market's expectation of how much the S&amp;P 500 will swing over the next 30 days, priced from options. The method treats it as its most actionable timing signal for index funds.</p>"
        + "<div class='card'>"
        + f"<div class='big'><span class='v'>{V['cur']:.1f}</span><span class='lab {fear_class(vz, VIX_BANDS)}'>{vz}</span><span class='mut'>VIX {vrange}, week ending {day(D['friday'], True)}</span></div>"
        + vbar + vmxh
        + "<h3 class='sub2'>Days in each zone, past year</h3>" + dbar + dleg + dall
        + "<h3 class='sub2'>Daily close, past year</h3>" + vchart
        # All time (owner, 2026-11-15): weekly closes since 1990.
        + vall
        + f"<p class='quote'><b>The method on {vz} (VIX {vrange}):</b> “{E(VIX_SAYS[vz])}” {method_link('vix-action-levels')}</p>"
        + ana([rich(p) for p in v_pts])
        + "<div class='src webonly'>The grey tick on the bar is last week. Source: Cboe VIX and VIX3M indexes, daily closes from Yahoo Finance.</div>"
        + "</div></section>")

    # ===== 4 and 6. Timing signals
    def cell(v, s, txt):
        return f"<td><span class='{LABEL_TONE[s[0]]}'>{txt} {s[0]}</span></td>" if s else "<td class='mut'>n/a</td>"

    def timing_table(sections):
        """One table split into sections like Stock Returns (owner, 2026-11-15)."""
        h = ""
        for i, (title, fs) in enumerate(sections):
            h += (f"<tr{'' if i == 0 else chr(32) + 'class=' + chr(39) + 'tsub' + chr(39)}><th>{title}</th>"
                  "<th>RSI (14)</th><th>52-week range</th><th>vs 200-day</th><th>Strong</th><th>Caution</th></tr>") + timing_rows(fs)
        return f"<div class='card wrap'><table class='tt'>{h}</table></div>"

    def timing_rows(fs):
        h = ""
        for r in fs:
            t, s = r["tech"], r["sig"]
            # Two or three Strong signals of three are rare: the row is shaded
            # (owner, 2026-12-18).
            h += (f"<tr><td><b>{E(r['t'])}</b> <span class='fn'>{E(short(r))}</span></td>"
                  + cell(t["rsi"], s["rsi"], f"{t['rsi']:.0f}" if t["rsi"] is not None else "")
                  + cell(t["pos"], s["pos"], f"{t['pos']:.0f}%" if t["pos"] is not None else "")
                  + cell(t["ma200"], s["ma"], sg(t["ma200"], 1, "%") if t["ma200"] is not None else "")
                  + f"<td><b class='{'s-strong' if s['strong'] else 'mut'}'>{s['strong']} of 3</b></td>"
                  + f"<td><b class='{'s-caution' if s['caution'] else 'mut'}'>{s['caution']} of 3</b></td></tr>")
        return h

    # Signal tiles (owner, 2026-11-20): the signal in bold, then in plain words
    # what the reading means to the method. Describes, never advises.
    # One short line each (owner, 2026-12-18: less text); the Explain popup has the rest.
    VIX_SAY = {"strong": "Above 35.", "neutral": "Strong above 35, Caution below 15.", "caution": "Below 15."}
    AAII_SAY = {"strong": "Above 60% bearish.", "neutral": "Strong above 60%, Caution below 25%.", "caution": "Below 25% bearish."}
    say = lambda sig, txt: f"<b class='s-{sig}'>{SIG[sig]} signal.</b> {txt[sig]}"
    if U:
        # The unemployment trend tile (roadmap item 26): describes the trend
        # and how the steps are read, never an action.
        # Not one of the method's timing signals: an economic signal kept with
        # them (owner, 2026-12-18, reworded), and on the Rates page too.
        gap = U["rate"] - U["low"]
        how = ((f"At its 12-month low" if round(gap, 1) == 0 else f"{gap:.1f} above its 12-month low")
               + f"; Rising at {U['low'] + UNEMP_GAP:.1f}%." if U["rule"] == "low" else "Rising counts months it went up.")
        U_TILE = (f"<div><div class='k'>Unemployment trend</div><div class='v'>{U['rate']:.1f}% <span class='{U['tone']}'>{U['label']}</span></div>"
                  f"<div class='d'>{how}</div></div>")
    # The tiles wrap on a narrow screen (a fixed column count here would
    # override the phone layout and scroll sideways).
    market = ("<div class='mx' style='grid-template-columns:repeat(auto-fit,minmax(150px,1fr));margin:0 0 14px'>"
              + f"<div><div class='k'>VIX</div><div class='v'>{V['cur']:.1f} <span class='s-{vsig}'>{vz}</span></div><div class='d'>{say(vsig, VIX_SAY)}</div></div>"
              + f"<div><div class='k'>AAII bearish</div><div class='v'>{cur['bear']:.1f}% <span class='s-{asig}'>{az}</span></div><div class='d'>{say(asig, AAII_SAY)}</div></div>"
              + f"<div><div class='k'>Combined AAII and VIX</div><div class='v'>{rich(tier_name(T))}</div><div class='d'>{E(tier_next(T))}</div></div>"
              + (U_TILE if U else "") + "</div>")
    key = ("<p class='key'>Labels follow the method's “What Strong Signals Look Like” table. Strong: RSI 45 or below, lower 25% of the 52-week range, more than 2% above the 200-day average. "
           "Caution: RSI above 70, top 10% of the range, more than 2% below the 200-day average. Strong and Caution count each fund's own three signals; the VIX and AAII, the same for every fund, are in the tiles above. " + method_link("section-timing", "The timing signals") + "</p>")
    dca = ("<p class='quote'><b>From the method:</b> “The VIX, RSI, and AAII sentiment framework is a tool for deploying a pool of cash you already have more opportunistically. "
           "It is not a reason to stop or delay your regular contributions.” " + method_link("dollar-cost-averaging", "Dollar-cost averaging") + "</p>")

    cap_ = lambda t: t[0].upper() + t[1:]

    def timing_points(fs, what):
        n = len(fs)
        cnt = lambda k, lab: [r["t"] for r in fs if r["sig"][k] and r["sig"][k][0] == lab]
        pull, over, ob = cnt("rsi", "Pullback") + cnt("rsi", "Oversold"), cnt("rsi", "Overbought"), cnt("rsi", "Elevated")
        lower, high = cnt("pos", "Lower"), cnt("pos", "High")
        above, below = cnt("ma", "Above"), cnt("ma", "Below")
        top = max(r["sig"]["strong"] for r in fs)
        tops = [r["t"] for r in fs if r["sig"]["strong"] == top]
        lst = lambda xs: ", ".join(xs) if xs else "none"
        p = [f"RSI is at 45 or below for {len(pull)} of {n} {what} ({lst(pull)})" + (f"; {len(over)} {'is' if len(over) == 1 else 'are'} above 70 ({lst(over)})." if over else "; none is above 70.")]
        num = lambda xs: str(len(xs)) if xs else "none"
        p.append(f"{cap_(num(high))} {'sits' if len(high) == 1 else 'sit'} in the top 10% of the 52-week range" + (f" ({lst(high)})" if high else "")
                 + f" and {num(lower)} in the lower 25%" + (f" ({lst(lower)})." if lower else "."))
        p.append(f"{cap_(num(above))} {'is' if len(above) == 1 else 'are'} more than 2% above the 200-day average and {num(below)} more than 2% below" + (f" ({lst(below)})." if below else "."))
        p.append(f"Most Strong readings: {lst(tops)} ({C('up' if top else 'mut', f'{top} of 3')}).")
        return p

    t_pts = timing_points(idx, "major funds")
    # The combined tier and the unemployment trend are on their tiles, not
    # repeated here (owner, 2026-12-18).
    s_pts = timing_points(sec, "sector funds")
    # Major funds and sectors on one page (owner, 2026-11-15).
    S["timing"] = (
        "<section class='slide dense'>" + head("Signals", "timing")
        + "<p class='lede'>The method's timing signals: two for the whole market, three for each fund. "
        "Sector funds swing more, so the method reads them more aggressively.</p>"
        + market + timing_table([("Indices", idx), ("Sectors", sorted(sec, key=lambda r: (-r["sig"]["strong"], r["sig"]["caution"], r["t"])))])
        + key + dca + ana([rich(p) for p in t_pts] + [rich(p) for p in s_pts]) + "</section>")

    # ===== 5. Sector returns
    srt = sorted(sec, key=lambda r: -r["ch"]["w"])
    sup = sum(r["ch"]["w"] > 0 for r in sec)
    ytd_best = max(sec, key=lambda r: r["ch"]["ytd"])
    S["indices"] = (
        "<section class='slide dense'>" + head("Returns", "indices")
        + "<p class='lede'>Total return over each period, price change plus dividends reinvested, for 12 major funds and the 11 sector funds that make up the S&amp;P 500. Status reads Correction when a fund is 10% or more below its past-year high, Bear at 20% or more, and Bull when it is 20% or more above its past-year low.</p>"
        + returns_table([("Indices", idx), ("Sectors", srt)])
        + idx_lead
        + "<p class='key webonly'>Sectors are the 11 Select Sector SPDR funds, which together make up the S&amp;P 500, sorted by this week's change. "
        "<button class='btn explain' type='button' data-x='sectors'>Explain sectors</button></p>"
        + "<div class='src webonly'>Total return: price change plus dividends reinvested, to " + wday(D) + "'s close.<span> Status, the first that applies: Bear (red) 20% or more below the 52-week closing high; Correction (red) 10% or more below it; Bull (green) 20% or more above the 52-week closing low; otherwise the price against its 200-day average: Rising (green) more than 5% above, Falling (red) more than 5% below, otherwise Steady.</span></div>"
        + "</section>")

    # ===== 7. Market mood
    ab = lambda n, d=1, u="%": f"{abs(n):.{d}f}{u}" + (" above" if n >= 0 else " below")
    cs = lambda n, txt: f"<span class='{cl(n)}'>{txt}</span>"
    MOOD = [
        ("Momentum", "S&amp;P 500 against its 125-day average", cs(M["momentum"][0], ab(M["momentum"][0])), cs(M["momentum"][1], ab(M["momentum"][1])), M["momentum"][0] - M["momentum"][1], 1, " pts"),
        ("Breadth", "S&amp;P 500 stocks above their 200-day average", f"{M['breadth'][0]:.1f}%", f"{M['breadth'][1]:.1f}%", M["breadth"][0] - M["breadth"][1], 1, " pts"),
        ("Safe-haven demand", "Stocks (SPY) minus Treasuries (TLT), 20-day return", cs(M["safehaven"][0], sg(M["safehaven"][0], 1, " pts")), cs(M["safehaven"][1], sg(M["safehaven"][1], 1, " pts")), M["safehaven"][0] - M["safehaven"][1], 1, " pts"),
        ("Junk bond demand", f"High-yield bond spread over Treasuries (1-year average {M['junk'][2]:.2f}%)", f"{M['junk'][0]:.2f}%", f"{M['junk'][1]:.2f}%", (M["junk"][0] - M["junk"][1]) * 100, 0, " bps"),
    ]
    mt = "<tr><th>Indicator</th><th style='text-align:left'>What it measures</th><th>This week</th><th>Last week</th><th>Change</th></tr>" + "".join(
        f"<tr><td><b>{a}</b></td><td style='text-align:left;white-space:normal;color:var(--muted)'>{b}</td><td>{c}</td><td>{d}</td><td class='{cl(-e if a.startswith("Junk") else e)}'>{sg(e, f, g)}</td></tr>"
        for a, b, c, d, e, f, g in MOOD)
    S["aaii"] = (
        "<section class='slide'><div class='sh'><h2>Sentiment</h2></div>" + aaii_part
        + head("Market Mood", "mood", 3, " s3")
        + "<p class='lede'>Four readings of how investors are positioned, each measured the same way every week. The VIX has its own page. A reading describes the market; it is not a forecast.</p>"
        + f"<div class='card wrap'><table>{mt}</table></div>"
        + f"<div class='src'>Sources: Yahoo Finance (S&amp;P 500, SPY, TLT and the S&amp;P 500 members); ICE BofA US High Yield Index option-adjusted spread from the Federal Reserve Bank of St. Louis (FRED), whose latest reading is {day(M['junk'][3], True)}.</div>"
        + "</section>")

    # ===== 8. Bond yields
    # The same periods as the returns tables (owner, 2026-11-15), as changes in basis points.
    # Rows whose latest reading is older than Friday (FRED's lag, weekly
    # mortgage rates): the note under the table gives the dates (no marks, owner 2026-11-15).

    # Inversion (owner, 2026-11-15): a Treasury or TIPS yield below that of any
    # shorter maturity is inverted and its yield shows red; otherwise green. A
    # yield curve row is inverted when its gap is below zero.
    months = lambda r: int(r["n"].split("-")[0]) * (1 if "Month" in r["n"] else 12) if r["n"][:1].isdigit() else 0
    # Same day only (sense check, 2026-11-20): every yield in a group is read
    # on the earliest date the group has, so a yield from one day is never
    # compared with another's from a different day. Since 2.44.3 all Treasury
    # and TIPS yields come from the Treasury's same-day curves, so normally
    # that is Friday. A yield with no reading that day is left out.
    def on(r, d):
        if r["d"] == d:
            return r["last"]
        s_ = r.get("same")
        return s_["last"] if s_ and s_["d"] == d else None

    inverted, over = {}, {}
    for g in ("yld", "tips"):
        rs = sorted(grp(g), key=months)
        if not rs:
            continue
        d0 = min(r["d"] for r in rs)
        top = None
        for r in rs:
            v = on(r, d0)
            inverted[r["t"]] = top is not None and v is not None and v < top[1]
            if inverted[r["t"]]:
                over[r["t"]] = (top[0], v, top[1], d0)
            if v is not None and (top is None or v > top[1]):
                top = (r, v)
    # Real Fed Funds is not a yield gap: below zero it is "Behind" (CPI
    # inflation above the Fed funds rate), not Inverted (owner, 2026-11-15).
    REAL = "FF-CPI"
    for r in grp("curve"):
        inverted[r["t"]] = r["last"] < 0 and r["t"] != REAL

    # Policy, mortgage and inflation rows (owner, 2026-11-15): Status is the
    # direction over the past month, Rising or Falling at 10 bps or more,
    # otherwise Steady. Not colored: higher rates help savers and cost borrowers.
    trend = lambda m: "Rising" if m >= 10 else "Falling" if m <= -10 else "Steady"
    # Status colors (owner, 2026-11-15): Rising red, Falling green, Steady in
    # the normal text color.
    stat = lambda w: f"<td class='{'k-r1' if w == 'Rising' else 'k-g1' if w == 'Falling' else ''}'>{w}</td>"

    def ylabel(n):
        """Short labels (owner, 2026-11-15): 10-Year Treasury -> 10Y, 5-Year TIPS
        -> 5Y TIPS, 30-year mortgage -> 30Y Mortgage, 60-month car loan -> 60M Car Loan."""
        n = re.sub(r"(\d+)-[Yy]ear", r"\1Y", re.sub(r"(\d+)-[Mm]onth", r"\1M", n.replace(" Treasury", "")))
        return " ".join(w[:1].upper() + w[1:] for w in n.split(" "))

    def yrow(r):
        name = ylabel(r["n"])
        level = f"{sg(r['last'], 2)}" if r["g"] == "curve" else "n/a" if r["last"] is None else f"{r['last']:.2f}%"
        # The muni row's changes are MUB's total return in bps (owner,
        # 2026-11-15): a gain means muni prices rose and yields fell, so it is
        # green, and its Status reads the yield direction from the 1M return.
        up = 1 if r.get("ret") else -1
        # Policy and mortgage rates show their reading's month, like CPI and PCE (owner, 2026-11-15).
        when = f" <span class='fn'>{dt.date.fromisoformat(r['d']):%b}</span>" if r["g"] == "rates" else ""
        # Yield curve rows (owner, 2026-11-15): changes are not colored, and
        # Status reads Steepening or Flattening at 10 bps or more over the past
        # month, uncolored; only Inverted (or Behind, for Real Fed Funds)
        # is red. Real Fed Funds keeps Rising and Falling, as it is not a gap.
        curve = r["g"] == "curve"
        cell = lambda v: "" if curve else cl(up * round(v))
        if inverted.get(r["t"]):
            status = "<td class='k-r3'>Inverted</td>"
        elif r["t"] == REAL and r["last"] < 0:
            status = "<td class='k-r2'>Behind</td>"
        elif curve:
            m = r["bps"]["m1"]
            word = ("Rising" if m >= 10 else "Falling" if m <= -10 else "Steady") if r["t"] == REAL else                    ("Steepening" if m >= 10 else "Flattening" if m <= -10 else "Steady")
            status = f"<td>{word}</td>"
        else:
            status = stat(trend(-r['bps']['m1'] if r.get("ret") else r['bps']['m1']))
        return (f"<tr><td><b>{E(name)}</b>{when}</td><td><b>{level}</b></td>"
                + "".join(f"<td class='{cell(r['bps'][k])}'>{sg(r['bps'][k], 0) if round(r['bps'][k]) else '+0'}</td>" for k, _ in SPANS)
                + status + "</tr>")

    # Inflation (owner, 2026-11-15): monthly, so it changes about once a month.
    # Change colors (owner, 2026-11-15): a rise in a yield, spread or rate is red
    # and a fall green, as a rising yield means a falling bond price; inflation
    # follows the same rule, and so do the yield curve gaps (owner, 2026-11-15).
    # A zero change shows as +0.
    # Headline CPI and PCE only (owner, 2026-11-15: no core rows), in the same
    # section as the policy and mortgage rates.
    INF = [r for r in D.get("inflation") or [] if r["t"] in ("CPIAUCSL", "PCEPI")]
    mon = lambda s: f"{dt.date.fromisoformat(s):%b %Y}"
    cpi = next((r for r in INF if r["t"] == "CPIAUCSL"), None)

    def irow(r):
        cells = "".join("<td>+0</td>" if r["bps"][k] is None else f"<td class='{cl(-round(r['bps'][k]))}'>{sg(r['bps'][k], 0) if round(r['bps'][k]) else '+0'}</td>" for k, _ in SPANS)
        return f"<tr><td><b>{E(r['n'])}</b> <span class='fn'>{dt.date.fromisoformat(r['month']):%b}</span></td><td><b>{r['yoy']:.2f}%</b></td>{cells}{stat(trend(r['bps']['m1']))}</tr>"

    # GDP growth and unemployment (owner, 2026-11-22), with the inflation rows.
    # Faster GDP growth is good news, so its rises are green and its Status
    # Rising green; a rise in unemployment is red, like a rate.
    ECO = D.get("econ") or []

    def erow(r):
        up = 1 if r["t"].startswith("A191") else -1
        cells = "".join("<td>+0</td>" if r["bps"][k] is None else f"<td class='{cl(up * round(r['bps'][k]))}'>{sg(r['bps'][k], 0) if round(r['bps'][k]) else '+0'}</td>" for k, _ in SPANS)
        d = dt.date.fromisoformat(r["month"])
        when = f"Q{(d.month - 1) // 3 + 1}" if r["q"] else f"{d:%b}"
        w = trend(r["bps"]["m1"])
        status = f"<td class='{'k-g1' if w == 'Rising' else 'k-r1' if w == 'Falling' else ''}'>{w}</td>" if up > 0 else stat(w)
        if r["t"] == "UNRATE" and U:  # its Status is the unemployment trend (owner, 2026-12-18)
            status = f"<td class='{U['tone']}'>{U['label']}</td>"
        return f"<tr><td><b>{E(r['n'])}</b> <span class='fn'>{when}</span></td><td><b>{r['last']:.2f}%</b></td>{cells}{status}</tr>"

    ycols = "".join(f"<th>{s[1]}</th>" for s in SPANS)
    TP = grp("tips")
    # Each section sorted from the lowest level to the highest (owner,
    # 2026-11-15); ties keep the shorter maturity first.
    def section(g):
        rs = grp(g) + (grp("tips") + grp("muni") if g == "yld" else [])  # TIPS share the Treasury section (owner, 2026-11-15)
        # The yield curve keeps fetch.py's fixed order (owner, 2026-11-15).
        out = [((i if g == "curve" else r["last"] or 0), months(r) if g == "yld" else 0, yrow(r)) for i, r in enumerate(rs)]
        if g == "rates":
            out += [(r["yoy"], 0, irow(r)) for r in INF] + [(r["last"], 0, erow(r)) for r in ECO]
        return "".join(h for _, _, h in sorted(out, key=lambda x: x[:2]))
    yt = f"<tr><th>Treasury, TIPS and munis</th><th>Yield</th>{ycols}<th>Status</th></tr>" + section("yld")
    for g, title, col in (("rates", "Policy, mortgage, inflation and the economy", "Rate"), ("curve", "Yield curve", "Gap")):
        if grp(g) or (g == "rates" and INF):
            yt += f"<tr class='tsub'><th>{title}</th><th>{col}</th>{ycols}<th>Status</th></tr>" + section(g)
    # The full notes stay on the website page; the export leaves them out
    # (owner, 2026-11-15) to make room for the table.
    # Daily rows with no reading for this Friday yet (owner, 2026-11-20: every
    # figure is this week's or named). Mortgage rates are weekly, dated Thursday.
    lag = [r for r in rows if r["g"] in ("yld", "tips", "curve", "rates") and r["d"] != D["friday"] and not r.get("q") and not r["t"].startswith("MORTGAGE")]
    late = sorted({r["d"] for r in lag})
    be = D.get("breakeven")
    yld_note = ("<div class='webonly'><p class='key'>TIPS (Treasury Inflation-Protected Securities) pay a yield on top of inflation, a “real” yield."
                + (f" The 10-year breakeven rate (10-year Treasury minus 10-year TIPS, same day) is {be[0]:.2f}% on {day(be[1], True)}: "
                   "roughly the yearly inflation the bond market expects." if be else "")
                + " Muni (MUB) is the iShares National Muni Bond ETF: its yield as of the fetch, and its total return over each period in bps (+100 bps = +1%), green when its price rose. The yield curve rows are the gap between two yields in points; below zero means inverted. Real Fed Funds is the Fed funds rate minus CPI inflation over 12 months. "
                "Changes are red when a yield or rate rose (a rising yield means a falling bond price) and green when it fell. Status is Inverted (red) when a yield is below a shorter maturity's, or a gap is below zero, and that comes first. "
                "Otherwise it is the move over the past month: Rising (red) or Falling (green) at 10 bps or more, otherwise Steady. "
                "The yield curve rows are not colored: a gap is Steepening when it widened by 10 bps or more over the past month, Flattening when it narrowed by that much, otherwise Steady; "
                "Real Fed Funds is Behind (red) below zero, when CPI inflation is above the Fed funds rate. "
                "GDP Growth is real GDP's growth in its latest quarter at an annual pace; it is the other way round: a rise, and Rising, are green, a fall red. Its 1M column compares it with the quarter before. "
                "Unemployment is the share of the labor force without a job and looking for one, monthly. Its Status is the unemployment trend from the Signals page: Stable, Rising 2+ months or Rising 4+ months, where Rising means 0.3 points or more above its 12-month low. Mortgage rates are Freddie Mac's weekly survey averages; credit card (accounts paying interest) and car loan rates are the Fed's quarterly survey of banks.</p>"
                "<div class='src'>Treasury and TIPS yields are the U.S. Treasury's daily yield curves (home.treasury.gov) at " + wday(D) + "'s close, with their history from FRED; "
                + ("the Fed funds rate from the Federal Reserve Bank of New York, which publishes it the next morning, a day before FRED; " if any(r["t"] == "DFF" and r.get("src") == "NY Fed" for r in rows) else "")
                + "the other rates from FRED, including CPI and unemployment (Bureau of Labor Statistics, UNRATE) and PCE and GDP growth (Bureau of Economic Analysis, A191RL1Q225SBEA). "
                + (f"Not yet published for {wday(D)}: {', '.join(ylabel(r['n']) for r in lag)}, shown at the latest reading ({' or '.join(day(d, True) for d in late)}), with changes measured back from that date." if late else "") + "</div></div>")
    # Inversion callout (owner, 2026-11-15): whenever any yield or gap is
    # inverted, a red callout above the table names each one. It is data, so
    # it stays in the export; the history line is for the website only.
    # Only an inversion among the 2, 10 and 30-year yields raises the alert
    # (owner, 2026-11-22); others still read Inverted in the table.
    KEY = {"DGS2": 2, "DGS10": 10, "DGS30": 30}
    ky = {r["t"]: r for r in grp("yld") if r["t"] in KEY}
    pairs = []
    if len(ky) == 3:
        d0 = min(r["d"] for r in ky.values())
        for lt, st in (("DGS10", "DGS2"), ("DGS30", "DGS2"), ("DGS30", "DGS10")):
            lv, sv = on(ky[lt], d0), on(ky[st], d0)
            if lv is not None and sv is not None and lv < sv:
                pairs.append((ky[lt], lv, ky[st], sv, d0))
    bad = [r for r in grp("curve") if inverted.get(r["t"]) and r["t"] in ("T10Y2Y", "DGS30-DGS10")]
    alert = ""
    if bad or pairs:
        nm_ = lambda r: ylabel(r["n"])
        items = ([f"{r['n']} is {sg(r['last'], 2)} points" for r in bad]
                 + [f"on {day(d0_)}, the {nm_(l)} yield, {lv:.2f}%, was below the {nm_(s_)} yield, {sv:.2f}%" for l, lv, s_, sv, d0_ in pairs])
        alert = ("<div class='alert'><p class='alert-h'>Inverted</p><ul>" + "".join(f"<li>{E(i[0].upper() + i[1:])}.</li>" for i in items) + "</ul>"
                 "<p class='webonly alert-n'>An inverted yield curve, short-term yields above long-term ones, has often, but not always, come before a recession.</p></div>")
    # The same inversions, as short phrases for This Week (owner, 2026-11-22:
    # only the 2, 10 and 30-year yields count, and when they invert, call it out).
    CURVE_PAIR = {"T10Y2Y": ("10Y", "2Y"), "DGS30-DGS10": ("30Y", "10Y")}
    key_inv = list(dict.fromkeys([(ylabel(l["n"]), ylabel(s_["n"])) for l, _, s_, _, _ in pairs] + [CURVE_PAIR[r["t"]] for r in bad]))
    # GDP shrinking two quarters in a row (owner, 2026-11-22: "a massive
    # callout"): a red alert above the table and a bold line in This Week.
    gdp = next((r for r in ECO if r["t"].startswith("A191")), None)
    run = []
    for d_, v_ in reversed((gdp or {}).get("hist") or []):
        if v_ >= 0:
            break
        run.insert(0, (d_, v_))
    qlab = lambda d_: (lambda d: f"Q{(d.month - 1) // 3 + 1} {d.year}")(dt.date.fromisoformat(d_))
    if len(run) >= 2:
        alert = ("<div class='alert'><p class='alert-h'>GDP shrank " + ("two" if len(run) == 2 else str(len(run))) + " quarters in a row</p><ul>"
                 + "<li>Real GDP growth was " + " and ".join(f"{sg(v_, 1, '%')} in {qlab(d_)}" for d_, v_ in run) + ", at an annual pace.</li></ul>"
                 "<p class='webonly alert-n'>Two quarters of shrinking GDP in a row is a common rule of thumb for a recession; the official U.S. call comes later, from the National Bureau of Economic Research.</p></div>"
                 + alert)
    S["yields"] = (
        "<section class='slide dense xdense'>" + head("Rates", "yields")
        + "<p class='lede'>Treasury, TIPS and muni yields, the rates that set borrowing costs, inflation, GDP growth, unemployment and the yield curve. Changes over each period are in basis points (100 bps = 1 percentage point).</p>"
        + alert + f"<div class='card wrap'><table class='tt'>{yt}</table></div>" + yld_note + "</section>")

    # ===== 8b. Inflation (owner, 2026-11-22): CPI, core CPI and the Fed funds
    # rate, monthly over the past 10 years, on one chart. Data files from
    # before 2026-11-22 have no history, so the page is left out for them.
    H10 = D.get("inflation_10y")
    tw_infl = None
    if H10:
        months = [m for m, _ in H10["cpi"]]
        cpi_v, core_v, ff_v = ([v for _, v in H10[k]] for k in ("cpi", "core", "ff"))
        last = lambda vs: max(i for i, v in enumerate(vs) if v is not None)
        kc, kf = last(cpi_v), last(ff_v)
        mlab = lambda i: f"{dt.date.fromisoformat(months[i] + '-01'):%B %Y}"
        hi = lambda vs: (lambda t: (t[0], -t[1]))(max((v, -i) for i, v in enumerate(vs) if v is not None))  # the first month at the high
        lo = lambda vs: min((v, i) for i, v in enumerate(vs) if v is not None)
        yr = lambda vs, k: vs[k] - vs[k - 12] if k >= 12 and vs[k - 12] is not None else None
        gap = ff_v[kc] - cpi_v[kc] if ff_v[kc] is not None else None
        ichart = month_chart(months, [("CPI", cpi_v, "var(--c1)", 1), ("Core CPI", core_v, "var(--c2)", 1), ("Fed funds", ff_v, "var(--c3)", 2)],
                             labels="CPI and core CPI inflation over 12 months and the Fed funds rate, monthly, past 10 years")
        ileg = ("<div class='legend' style='margin:0 0 4px;justify-content:center'>" + "".join(f"<span><i class='sw' style='background:var(--{c})'></i>{n}</span>"
                for c, n in (("c1", "CPI inflation"), ("c2", "Core CPI inflation"), ("c3", "Fed Funds Rate")))
                + "</div>")  # no legend entry for the dotted gap (owner, 2026-11-22)
        # Treasury yields (owner, 2026-11-22): a second chart on the page, the
        # 30, 10 and 2-year yields' monthly averages over the same months.
        ych, y_pts = "", []
        if H10.get("y10"):
            y30, y10, y2 = ([v for _, v in H10[k]] for k in ("y30", "y10", "y2"))
            ky = last(y10)
            # A blank line between the two charts (owner, 2026-11-22).
            ych = ("<h3 class='sub2' style='margin-top:1.6em'>Fed Funds Rate vs Yields</h3>"
                   + "<div class='legend' style='margin:0 0 4px;justify-content:center'>" + "".join(f"<span><i class='sw' style='background:var(--{c})'></i>{n}</span>"
                     for c, n in (("c4", "30-year"), ("c5", "10-year"), ("c6", "2-year"), ("c3", "Fed Funds Rate"))) + "</div>"
                   + month_chart(months, [("30Y", y30, "var(--c4)", 2), ("10Y", y10, "var(--c5)", 2), ("2Y", y2, "var(--c6)", 2), ("Fed funds", ff_v, "var(--c3)", 2)],  # Fed funds added (owner, 2026-11-22)
                                 labels="30, 10 and 2-year Treasury yields and the Fed funds rate, monthly average, past 10 years"))
            (h10, i10), (l10, j10) = hi(y10), lo(y10)
            tops = [n for n, vs in (("30-year", y30), ("10-year", y10), ("2-year", y2)) if hi(vs)[1] == ky]
            y_pts = [f"In {mlab(ky)} the 30-year Treasury yield averaged {y30[ky]:.2f}%, the 10-year {y10[ky]:.2f}% and the 2-year {y2[ky]:.2f}%"
                     + (f"; for the {' and the '.join(tops)}, the highest monthly average of the past 10 years." if tops else "."),
                     f"Over the past 10 years the 10-year yield's monthly average ranged from {l10:.2f}% ({mlab(j10)}) to {h10:.2f}% ({mlab(i10)})."]
        (hc, ic), (hk, ik), (hf, jf), (lf, mf) = hi(cpi_v), hi(core_v), hi(ff_v), lo(ff_v)
        missing = [i for i, v in enumerate(cpi_v) if v is None]
        i_pts = [f"CPI inflation was {cpi_v[kc]:.1f}% over the 12 months to {mlab(kc)} and core CPI {core_v[kc]:.1f}%; the Fed funds rate averaged {ff_v[kf]:.2f}% in {mlab(kf)}.",
                 f"Over the past 10 years CPI inflation peaked at {hc:.1f}% ({mlab(ic)}) and core CPI at {hk:.1f}% ({mlab(ik)}).",
                 f"The Fed funds rate ranged from {lf:.2f}% ({mlab(mf)}) to {hf:.2f}% ({mlab(jf)}).",
                 (f"In {mlab(kc)} the Fed funds rate was {abs(gap):.2f} points {'above' if gap >= 0 else 'below'} CPI inflation." if gap is not None else "")]
        if missing:
            i_pts.append(f"There is no CPI rate for {' or '.join(mlab(i) for i in missing)}: BLS published no October 2025 CPI, after the 2025 lapse in federal funding, "
                         "so that month and the same month a year later have no 12-month rate.")
        S["infl"] = (
            "<section class='slide'>" + head("Inflation", "infl")
            + "<p class='lede'>Consumer price inflation over 12 months, with and without food and energy, against the Fed funds rate the Federal Reserve sets, month by month over the past 10 years. The second chart sets the Fed funds rate against the 30, 10 and 2-year Treasury yields over the same months.</p>"
            + "<div class='card'>" + "<h3 class='sub2' style='margin-top:0'>Fed Funds Rate vs CPI</h3>" + ileg + ichart + ych + ana([rich(p) for p in i_pts + y_pts if p])
            + "<div class='src webonly'>Hover a month for its figures. CPI is the Consumer Price Index for all urban consumers and core CPI the same without food and energy, both seasonally adjusted, "
            "from the Bureau of Labor Statistics; each month's index against the same month a year earlier. The Fed funds rate is the effective rate's monthly average, from the Federal Reserve. "
            "Treasury yields are each month's average of the daily 30, 10 and 2-year yields, from the U.S. Treasury. "
            "All through FRED (CPIAUCSL, CPILFESL, FEDFUNDS, DGS30, DGS10, DGS2).</div>"
            + "</div></section>")
        tw_infl = [f"CPI inflation was {cpi_v[kc]:.1f}% over the 12 months to {mlab(kc)}"
                   + (f", {'up' if yr(cpi_v, kc) >= 0 else 'down'} {B(fv(yr(cpi_v, kc), 2, ' points'))} from a year earlier" if yr(cpi_v, kc) is not None else "")
                   + f", and core CPI {core_v[kc]:.1f}%.",
                   f"The Fed funds rate averaged {ff_v[kf]:.2f}% in {mlab(kf)}."]

    # ===== 9. Other (owner, 2026-11-15): one Returns-style table with
    # Commodities, Currency and Crypto sections, plus price; price change, as
    # none of them pay out.
    COM = [r for r in grp("cmd") if not r["t"].endswith(CRYPTO_SUFFIX)]
    CRY = [r for r in grp("cmd") if r["t"].endswith(CRYPTO_SUFFIX)]
    S["cmd"] = (
        "<section class='slide dense'>" + head("Other Markets", "cmd")
        + "<p class='lede'>Futures for energy and metals, the dollar index and major currencies, and crypto, which trades around the clock. Each shows its price and its change over the same periods as the funds, with the same Status.</p>"
        + returns_table([("Commodities", COM), ("Currency", grp("oth")), ("Crypto", CRY)], named=True)
        + "<div class='src webonly'>Price change from Yahoo Finance: commodities and currencies to " + wday(D) + "'s close, "
        + (f"crypto to {wday(D)}'s daily close (midnight UTC). " if all(r["d"] == D["friday"] for r in CRY) else "crypto to the latest price at fetch time. ")
        + "Each currency is its own index: the PHLX currency indexes for the euro, yen, pound, Canadian dollar and Swiss franc, and the yuan and won built the same way from Yahoo's exchange rates; "
        "each is the currency's value in US cents (the yen and won per 100), so a rise means that currency got stronger."
        "<span> Status, the first that applies: Bear (red) 20% or more below the 52-week closing high; Correction (red) 10% or more below it; Bull (green) 20% or more above the 52-week closing low; otherwise the price against its 200-day average: Rising (green) more than 5% above, Falling (red) more than 5% below, otherwise Steady.</span></div>"
        + "</section>")

    # ===== 1. This week (owner, 2026-11-15): two bullets per page of the report,
    # the page's main takeaway and then added context. Facts only, no advice.
    pct = lambda n, d=1: sg(n, d, "%")
    rose = lambda n: "rose" if n >= 0 else "fell"
    lst = lambda xs: ", ".join(xs[:-1]) + " and " + xs[-1] if len(xs) > 1 else (xs[0] if xs else "")
    CAUSE = [("rsi", "RSI above 70"), ("pos", "top 10% of the 52-week range"), ("ma", "over 2% below the 200-day")]

    def cautions(fs):
        parts = []
        for k, why in CAUSE:
            ts = [r["t"] for r in fs if r["sig"][k] and r["sig"][k][1] == "caution"]
            if ts:
                parts.append(f"{lst(ts)} ({why})")
        return C("down", "Caution") + ": " + "; ".join(parts) + "." if parts else "No Caution readings."

    def strongest(fs, what):
        top = max(r["sig"]["strong"] for r in fs)
        tops = [r["t"] for r in fs if r["sig"]["strong"] == top]
        return f"no {what} has more than {C('up' if top else 'mut', f'{top} of 3')} Strong signals" + (f" ({lst(tops)})" if len(tops) <= 3 else "")

    def pulls(fs):
        pb = [r["t"] for r in fs if r["sig"]["rsi"] and r["sig"]["rsi"][1] == "strong"]
        return f" RSI 45 or below: {lst(pb) if len(pb) <= 4 else f'{len(pb)} of {len(fs)}'}." if pb else " None has RSI at 45 or below."

    # Major indices
    dn1 = [r for r in idx if r["ch"]["m1"] < 0]
    wm1 = min(idx, key=lambda r: r["ch"]["m1"])
    lag = min(gvd, key=lambda r: r["ch"]["ytd"])
    # Sense check (owner, 2026-11-20): when nothing rose, "0 of 12 rose, VBR
    # the most (-6.0%)" read wrong; the wording follows how many rose. When
    # all fell, name the one that fell the most, not the least (owner,
    # 2026-11-20).
    def updown(n_up, n, what, top, name, low, low_name):
        if n_up == 0:
            return f"all {n} {what} fell this week, and {low_name} fell the most ({B(pv(low['ch']['w']))})"
        v = B(pv(top["ch"]["w"]))
        if n_up == n:
            return f"all {n} {what} rose this week, {name} the most ({v})"
        return f"{n_up} of {n} {what} rose this week, {name} the most ({v})"

    def leads(r, k):  # "leads" when it gained, "held up best" when even the leader fell
        return f"leads ({pv(r['ch'][k])})" if r["ch"][k] > 0 else f"held up best ({pv(r['ch'][k])})"

    worst = min(idx, key=lambda r: r["ch"]["w"])
    tw_idx = (updown(ups, len(idx), "major funds", best, best["t"], worst, worst["t"]) + "; "
              + updown(sup, 11, "sectors", srt[0], short(srt[0]).lower(), srt[-1], short(srt[-1]).lower()) + ".",
              (f"Over 1 month all {len(idx)} are lower, {wm1['t']} the most ({pv(wm1['ch']['m1'])})" if len(dn1) == len(idx)
               else f"Over 1 month {len(dn1)} of {len(idx)} are lower, {wm1['t']} the most ({pv(wm1['ch']['m1'])})" if dn1
               else f"All {len(idx)} are higher over the past month")
              + f"; YTD {short(lead['ytd']).lower()} ({lead['ytd']['t']} {pv(lead['ytd']['ch']['ytd'])}) "
              + (f"leads {short(lag).lower()}" if lead["ytd"]["ch"]["ytd"] > lag["ch"]["ytd"] else f"is level with {short(lag).lower()}")
              + f" ({lag['t']} {pv(lag['ch']['ytd'])}), and among sectors {short(ytd_best).lower()} {leads(ytd_best, 'ytd')}.")
    # AAII
    tw_aaii = (f"Bearish sentiment is {bear_s}, in the {B(zn(az, AAII_BANDS))} zone ({arange})"
               + (f", {'up' if d1 >= 0 else 'down'} {B(fv(d1))} points from last week." if d1 is not None else "."),
               (("Bearish topped bullish this week" if bb == 1 and bb_exact else
                 f"Bearish has topped bullish for {atleast(bb_exact)}{plural(bb, 'week')} in a row")
                + (f", and this is {'the first week' if b50 == 1 else f'week {b50}'} above 50%" if b50 else "") if bb else "Bullish is at or above bearish this week")
               + f"; the bull-bear spread of {sg(spread)} is {abs(spread - avg['spread']):.1f} points {'below' if spread < avg['spread'] else 'above'} its long-run average ({sg(avg['spread'])}).")
    # VIX
    tw_vix = (f"The VIX {rose(V['cur'] - V['w1'])} {B(fv(V['cur'] - V['w1']))} points to {V['cur']:.1f}"
              + (f", moving from the {zn(vz1, VIX_BANDS)} zone to the {B(zn(vz, VIX_BANDS))} zone." if vz1 != vz else f", staying in the {B(zn(vz, VIX_BANDS))} zone."),
              (f"Its highest close of the past year (range {V['lo'][0]:.1f} to {V['hi'][0]:.1f}); " if vtop
               else f"Its lowest close of the past year (range {V['lo'][0]:.1f} to {V['hi'][0]:.1f}); " if vbot
               else f"Lower than today on {V['pct']:.0f}% of the past year's trading days (range {V['lo'][0]:.1f} to {V['hi'][0]:.1f}); ")
              + (f"at {V['cur']:.2f}, " if vdp == 2 else "")
              + f"{'above' if ratio >= 1 else 'below'} the 3-month VIX ({v3:.{vdp}f}), {'the reverse of the usual order' if ratio >= 1 else 'the usual order'}.")
    # Timing signals
    tw_timing = (f"AAII and VIX combined: {B(tier_name(T))}; {strongest(idx, 'major fund')}.",
                 cautions(idx) + pulls(idx))
    tw_sectiming = (f"{strongest(sec, 'sector fund')[0].upper()}{strongest(sec, 'sector fund')[1:]}.",
                    cautions(sec) + pulls(sec))
    # Market mood
    mo, br, sh, jk = M["momentum"], M["breadth"], M["safehaven"], M["junk"]
    tw_mood = (f"{br[0]:.0f}% of S&P 500 stocks are above their 200-day average ({'up' if br[0] >= br[1] else 'down'} from {br[1]:.0f}%); "
               f"the index is {C(cl(mo[0]), f'{abs(mo[0]):.1f}% ' + ('above' if mo[0] >= 0 else 'below'))} its 125-day average.",
               f"Over 20 days stocks {'beat' if sh[0] >= 0 else 'trailed'} Treasuries by {C(cl(sh[0]), f'{abs(sh[0]):.1f} points')}; the high-yield spread is {jk[0]:.2f}%, "
               f"{'down' if jk[0] < jk[1] else 'up' if jk[0] > jk[1] else 'unchanged'} from {jk[1]:.2f}% ({jk[2]:.2f}% 1-year average).")
    # Bond yields
    Y = grp("yld")
    c2 = next((r for r in grp("curve") if r["t"] == "T10Y2Y"), None)
    yup = [r for r in Y if r["bps"]["w"] > 0]
    ymax = max(Y, key=lambda r: abs(r["bps"]["w"]))
    tw_yld = (f"The 10-year Treasury yield ended at {tnx['last']:.2f}%, {B(yv(tnx['bps']['w']))} this week and {yv(tnx['bps']['ytd'])} year to date"
              + ("; " + " and ".join(B(C('k-r3', f'the {a} yield is below the {b}')) for a, b in key_inv) + "." if key_inv else "; the 2, 10 and 30-year yields are not inverted."),
              (f"All {len(Y)} maturities rose" if len(yup) == len(Y) else "All maturities fell" if not yup else f"{len(yup)} of {len(Y)} maturities rose")
              + f", and the biggest move was the {ymax['n'].replace(' Treasury', '').lower()} ({yv(ymax['bps']['w'])})"
              + (f"; the 10-year is {abs(c2['last']):.2f} points {'above' if c2['last'] >= 0 else 'below'} the 2-year" if c2 else "")
              # CPI has its own group when the Inflation page is shown (owner, 2026-11-22).
              + (f"; CPI inflation is {cpi['yoy']:.1f}% ({mon(cpi['month'])})." if cpi and not H10 else "."))
    # Commodities and the dollar
    CM = COM + grp("oth")
    wk = lambda r: r["ch"]["w"]
    yt = lambda r: r["ch"]["ytd"]
    cap = lambda s: s[0].upper() + s[1:]
    nm = lambda r: {"CL=F": "WTI oil", "BZ=F": "Brent oil", "DX-Y.NYB": "the US dollar"}.get(r["t"], r["n"] if r["t"].endswith(CRYPTO_SUFFIX) else r["n"].lower())
    big = max(CM, key=lambda r: abs(wk(r)))
    named = [r for r in CM if r["t"] in ("CL=F", "GC=F", "DX-Y.NYB") and r is not big]
    yb, yw = max(COM, key=yt), min(COM, key=yt)  # the commodities only, as the bullet says
    tw_cmd = (f"{cap(nm(big))} {rose(wk(big))} {B(pv(wk(big)))} this week, the biggest commodity move; " + lst([f"{nm(r)} {pv(wk(r))}" for r in named]) + ".",
              f"In commodities, year to date {nm(yb)} {leads(yb, 'ytd')} and {nm(yw)} trails ({pv(yt(yw))}).")
    # Crypto
    btc = next(r for r in CRY if r["t"] == "BTC-USD")
    eth = next((r for r in CRY if r["t"] == "ETH-USD"), None)
    cdown = sum(wk(r) < 0 for r in CRY)
    cyb, cyw = max(CRY, key=yt), min(CRY, key=yt)
    # Lead with whichever side has more coins, and name the biggest move on
    # that side, so "the most" never follows the wrong verb (2026-11-27:
    # "3 of 11 coins fell ... Litecoin the most (+11.2%)").
    cup = len(CRY) - cdown
    cside = [r for r in CRY if (wk(r) < 0) == (cdown > cup)]
    cbig = max(cside, key=lambda r: abs(wk(r)))
    tw_crypto = ((f"All {len(CRY)} coins fell" if cdown == len(CRY) else f"All {len(CRY)} coins rose" if not cdown
                  else f"{cdown} of {len(CRY)} coins fell" if cdown > cup else f"{cup} of {len(CRY)} coins rose")
                 + f" this week: Bitcoin {pv(wk(btc))}" + (f", Ethereum {pv(wk(eth))}" if eth else "")
                 + f", {nm(cbig)} the most ({pv(wk(cbig))}).",
                 f"In crypto, year to date {nm(cyb)} {leads(cyb, 'ytd')} and {nm(cyw)} trails ({pv(yt(cyw))}).")

    order = ["summary", "indices", "aaii", "vix", "timing", "yields"] + (["infl"] if tw_infl else []) + ["cmd"]
    # 2 to 4 bullets per page (owner, 2026-11-15): clauses joined by "; " become
    # their own bullets, and a section with more than 4 joins its last ones.
    semis = lambda *xs: [p.rstrip(".") for x in xs for p in x.split("; ")]

    def bullets(parts):
        parts = parts[:3] + ["; ".join(parts[3:])] if len(parts) > 4 else parts
        return [capf(p) + ("" if p.endswith(".") else ".") for p in parts]

    TW = [("Returns", bullets(semis(*tw_idx))),
          ("Sentiment", bullets([tw_aaii[0], tw_aaii[1], tw_mood[0], tw_mood[1]])),
          ("VIX", bullets([tw_vix[0]] + semis(tw_vix[1]))),
          ("Signals", bullets([tw_timing[0] + " " + tw_sectiming[0]]
                              + ([f"Unemployment trend: {B(C(U['tone'], U['label']))} ({U['rate']:.1f}% in {month_name(U['month'])}, {U['rate'] - U['low']:.1f} points above its 12-month low)"] if U else [])
                              + ["Major funds: " + tw_timing[1], "Sectors: " + tw_sectiming[1]])),
          ("Rates", bullets(([f"{B(C('k-r3', 'GDP shrank ' + ('two' if len(run) == 2 else str(len(run))) + ' quarters in a row'))}: real GDP growth was "
                              + " and ".join(f"{C('down', sg(v_, 1, '%'))} in {qlab(d_)}" for d_, v_ in run) + "."] if len(run) >= 2 else [])
                             + semis(*tw_yld))),
          *([("Inflation", bullets(tw_infl))] if tw_infl else []),
          ("Other Markets", bullets([tw_cmd[0], tw_crypto[0], tw_cmd[1], tw_crypto[1]]))]
    assert all(2 <= len(b) <= 4 for _, b in TW)
    # Executive summary (owner, 2026-11-15): four lines across the report,
    # facts only, before the page-by-page summaries.
    spy = next(r for r in idx if r["t"] == "SPY")
    s_best, s_worst = max(sec, key=lambda r: r["ch"]["w"]), min(sec, key=lambda r: r["ch"]["w"])
    EXEC = [
        # A change that rounds to 0.0% is flat, not a fall (sense check, 2026-12-04).
        f"The S&P 500 (SPY) {'was flat at' if round(spy['ch']['w'], 1) == 0 else rose(spy['ch']['w'])} {pv(spy['ch']['w'])} this week and is {pv(spy['ch']['ytd'])} year to date; "
        + ("none of the" if not ups else "all" if ups == len(idx) else f"{ups} of the") + f" {len(idx)} major funds rose.",
        f"Among sectors, {short(s_best)} ({s_best['t']}) {'led at' if s_best['ch']['w'] > 0 else 'fell the least,'} {pv(s_best['ch']['w'])} and {short(s_worst)} ({s_worst['t']}) {'trailed at' if s_worst['ch']['w'] > 0 else 'fell the most,'} {pv(s_worst['ch']['w'])}.",
        f"The VIX is {V['cur']:.1f} ({zn(vz, VIX_BANDS)}) and AAII bearish sentiment is {bear_s} ({zn(az, AAII_BANDS)}); combined, {tier_name(T)}.",
        f"The 10-year Treasury yield is {tnx['last']:.2f}% ({yv(tnx['bps']['w'])} this week)"
        + ("; " + " and ".join(f"the {a} yield is below the {b}" for a, b in key_inv) + "." if key_inv else "; the 2, 10 and 30-year yields are not inverted."),
    ]
    # The week's written summary (owner, 2026-11-15): Claude Code writes
    # data/summary/<friday>.json, 2 to 5 parts shown as one paragraph, with each weekly
    # update. Without it the factual bullets above are used.
    # Significant market events are bold (owner, 2026-11-20): the summary file
    # marks them **like this**, at most 3 phrases a week, only for events that
    # cross a recognized line (see PRD item 23). Each is colored by what it means
    # for the market (owner, 2026-11-20): **r:...** red for losses or rising
    # fear, **g:...** green for gains or easing fear; plain **...** is uncolored.
    sf = HERE / "data" / "summary" / f"{D['friday']}.json"
    if sf.exists():
        EXEC = json.loads(sf.read_text(encoding="utf-8"))
        assert 2 <= len(EXEC) <= 5, "the executive summary takes 2 to 5 parts"
    S["summary"] = (
        "<section class='slide'>" + head("This Week", "summary")
        + "<p class='lede'>The week at a glance: a short summary of what stood out, then the main facts from each page of the report. Each heading links to its page for the full figures.</p>"
        + "<div class='card tw'><div class='twg exec'><p class='twh'>Executive Summary</p>" + f"<p class='para'>{rich(' '.join(EXEC))}</p>" + "</div>" + "".join(
            f"<div class='twg'><p class='twh'><a class='twl' href='#p-{k}'>{E(t)} <span>page {i}</span></a></p><ul class='facts'>" + "".join(f"<li>{rich(x)}</li>" for x in bs) + "</ul></div>"
            for i, ((t, bs), k) in enumerate(zip(TW, order[1:]), 2))
        + "</div></section>")
    # Each page gets an id so the This Week headings can link to it (owner,
    # 2026-11-15); the export carries the ids onto its pages.
    return "\n".join(S[k].replace("<section class='slide", f"<section id='p-{k}' class='slide", 1) for k in order)


SITE = "https://azqato.com/invests/"
DEMO_NOTE = ("<p style='margin:0 0 14px;padding:8px 12px;border:1px dashed var(--muted);border-radius:8px;font-size:0.85rem;color:var(--muted)'>"
             "<b>Demo</b>: proposed changes, not yet on azqato.com.</p>")


ARCHIVE = OUT.parent
DATED = re.compile(r"\d{8}")


def slug(friday):
    """A report's folder and address: the Friday as YYYYMMDD, no dashes (owner,
    2026-11-30), year first so the folders sort by date. Pages show the date in
    US format ("November 27, 2026")."""
    return friday.replace("-", "")


def nice(friday):
    s = slug(friday)
    d = dt.date(int(s[:4]), int(s[4:6]), int(s[6:]))
    return f"{d:%B} {d.day}, {d.year}"


def dated(page, friday):
    """A report as its permanent copy at invests/weekly/<YYYYMMDD>/ (owner,
    2026-11-30: every report keeps its own address, the date as the link).
    One folder deeper, so the site's relative links climb one more level; the
    canonical address, title and breadcrumb name the week, and a note links to
    the latest report. Also used once to archive the 2026-11-13 and 2026-11-20
    reports from git, so it works on pages from earlier templates too."""
    label = nice(friday)
    page = page.replace('href="../', 'href="../../').replace("href='../", "href='../../")
    page = page.replace("href='archive/", "href='../archive/").replace('href="archive/', 'href="../archive/')
    page = re.sub(r'<link rel="canonical" href="[^"]*">',
                  f'<link rel="canonical" href="{SITE}weekly/{slug(friday)}/">', page, count=1)
    page = re.sub(r"<title>Weekly Investing Report[^<]*</title>",
                  # the date within the first 30 characters, which check.py keeps unique
                  f"<title>Weekly Report, {dt.date.fromisoformat(friday):%b} {int(friday[8:])}, {friday[:4]} - Azqato Invests</title>", page, count=1)
    # Breadcrumb (owner, 2026-11-30, 2.51.0): ... / Weekly Report / Past Reports /
    # the date. Reports from before 2.51.0 have no Past Reports step.
    sep = '<span aria-hidden="true">/</span>'
    tail = '<span aria-current="page">Weekly Report</span>' + sep + '<a href="../archive/index.html">Past Reports</a>'
    if tail in page:
        page = page.replace(tail, '<a href="../index.html">Weekly Report</a>' + sep + '<a href="../archive/index.html">Past Reports</a>'
                            + sep + f'<span aria-current="page">{label}</span>', 1)
    else:
        page = page.replace('<span aria-current="page">Weekly Report</span>',
                            '<a href="../index.html">Weekly Report</a>' + sep + f'<span aria-current="page">{label}</span>', 1)
    note = (f"<p style='margin:0 0 14px;font-size:0.85rem;color:var(--muted)'>The report for the week ending {label}, "
            "kept as it was published. <a href='../index.html'>See the latest report</a>.</p>")
    return page.replace('<div class="head">', note + '<div class="head">', 1)



def archive_page(demo=None):
    """Past Reports (titled Past Weekly Reports until 2026-12-26), invests/weekly/archive/index.html (owner, 2026-11-30,
    2.51.0; columns 2.52.0): every dated report, newest first, one row a week:
    the date, a Headline (data/headlines.json, or the start of the week's
    Executive Summary), then SPY, QQQ, VXUS, the VIX, the 2, 10 and 30-year
    yields, Fed funds, CPI, the 30-year mortgage rate, oil, gold, the US dollar
    and Bitcoin, colored as in the report and without labels. The page itself
    scrolls (owner, 2026-12-26: no box with its own scrollbar): the header row
    sticks to the window on a wide screen, and narrower screens scroll the table
    sideways with the date column fixed (on a phone the date is short,
    11/27/2026, and the headline wraps). It shows 52 rows and adds 52 more each
    time the page nears its bottom. Each yearly recap is a "<year> Full Year"
    row at the year's end (roadmap item 34). Rewritten by every live build; listed in the
    Invests sidebar under Weekly Report (EXTRA_PAGES in scripts/invests/site.py).
    With demo, writes a standalone copy there instead (absolute links, and the
    weeks repeated to 120 rows so the scrolling can be tried)."""
    tpl = (HERE / "template.html").read_text(encoding="utf-8")
    head = tpl[:tpl.index("</head>")]
    head = re.sub(r"<!--.*?-->\n", "", head, flags=re.S)
    head = re.sub(r"<title>[^<]*</title>", "<title>Past Reports - Azqato Invests</title>", head, count=1)
    head = re.sub(r'<meta name="description" content="[^"]*">',
                  '<meta name="description" content="Every Weekly Investing Report and Full Year report from Azqato Invests, newest first, each kept as it was published, with its headline and key figures, to filter and sort.">', head, count=1)
    head = re.sub(r'<link rel="canonical" href="[^"]*">', f'<link rel="canonical" href="{SITE}weekly/archive/">', head, count=1)
    head += ("<style>"
             "main { max-width:1480px; }"  # wider than the report's 960px, so all columns fit on a wide screen (owner, 2026-11-30)
             " .scroll { overflow-x:auto; padding:0; }"  # no box of its own: the page scrolls (owner, 2026-12-26)
             " @media (min-width:1200px) { .scroll { overflow:visible; } }"  # so the header row sticks to the window
             " .past td, .past th { white-space:nowrap; }"
             " .past td.hd, .past th.hd { text-align:left; } .past td.hd { color:var(--muted); font-size:0.85rem; }"
             " .past thead th { position:sticky; top:0; z-index:2; background:var(--card); box-shadow:inset 0 -1px var(--line); }"
             " .past tr > :first-child { position:sticky; left:0; z-index:1; background:var(--card); box-shadow:inset -1px 0 var(--line); }"
             " .past thead th:first-child { z-index:3; box-shadow:inset -1px -1px var(--line); }"
             " .past .latest { display:block; font-size:0.75rem; }"
             " .shown { margin:8px 2px 0; font-size:0.8rem; color:var(--muted); }"
             " .past .sd { display:none; }"
             " :root { color-scheme:light dark; }"
             " .filt { display:flex; flex-wrap:wrap; gap:8px; margin:0 0 12px; }"
             " .filt .btn[aria-pressed='true'] { background:var(--text); color:var(--bg); border-color:var(--text); }"
             " .past th button { font:inherit; color:inherit; background:none; border:0; padding:0; cursor:pointer; white-space:nowrap; }"
             " .past th[aria-sort] button { color:var(--text); }"
             " .past th[aria-sort='descending'] button::after { content:' \\25BC'; font-size:0.7em; }"
             " .past th[aria-sort='ascending'] button::after { content:' \\25B2'; font-size:0.7em; }"  # dark scrollbars in dark mode (2026-12-26)
             " @media print { .scroll { max-height:none; overflow:visible; } .past tr[hidden] { display:table-row; } .shown { display:none; } }"
             " @media (max-width:640px) { .past td, .past th { padding:7px 8px; } .past td { font-size:0.85rem; }"
             " .past .ld { display:none; } .past .sd { display:inline; } .past td.hd { white-space:normal; min-width:150px; max-width:170px; } }"
             "</style>\n")
    weeks = sorted((p.parent.name for p in ARCHIVE.glob("*/index.html") if DATED.fullmatch(p.parent.name)), reverse=True)
    NA = C("mut", "n/a")
    PAGE = 52  # weeks shown at a time (owner, 2026-11-30)
    HEADLINE_MAX = 42  # characters (owner, 2026-11-30)
    hf = HERE / "data" / "headlines.json"
    HEADLINES = json.loads(hf.read_text(encoding="utf-8")) if hf.exists() else {}
    for k, v in HEADLINES.items():
        assert len(v) <= HEADLINE_MAX, f"the {k} headline is {len(v)} characters (max {HEADLINE_MAX})"

    def headline(iso):
        """The week's headline (owner, 2026-11-30: written by Claude Code each
        week in data/headlines.json, at most 42 characters). Without one, the
        first sentence of the week's Executive Summary, without its asides in
        parentheses, cut at a word."""
        if iso in HEADLINES:
            return HEADLINES[iso]
        sm = HERE / "data" / "summary" / f"{iso}.json"
        if not sm.exists():
            return ""
        s = re.split(r"(?<=\.)\s", json.loads(sm.read_text(encoding="utf-8"))[0], maxsplit=1)[0]
        s = re.sub(r"\*\*(?:\w[\w-]*:)?(.+?)\*\*|\{\w[\w-]*:(.+?)\}", lambda m: m.group(1) or m.group(2), s)  # plain text
        s = re.sub(r"\s*\([^)]*\)", "", s).strip()
        if len(s) > HEADLINE_MAX:
            s = s[:HEADLINE_MAX - 3].rsplit(" ", 1)[0].rstrip(",;:") + "..."
        return s

    # CPI by today's method for every week (owner, 2026-11-30): the newest
    # week's 10-year CPI series, which compares each month with the same
    # calendar month a year earlier (the 2026-11-22 fix). Reports fetched before
    # the fix kept a rate for October 2026 against September 2025 (BLS published
    # no October 2025 CPI); the table shows the latest month with a rate instead.
    newest_data = max((p for p in (HERE / "data").glob("*.json") if re.fullmatch(r"\d{4}-\d{2}-\d{2}", p.stem)), default=None)
    CPI_SERIES, NEWEST_UNRATE = [], []
    if newest_data:
        nd = json.loads(newest_data.read_text(encoding="utf-8"))
        CPI_SERIES = [(m, v) for m, v in (nd.get("inflation_10y") or {}).get("cpi", []) if v is not None]
        NEWEST_UNRATE = nd.get("unrate") or []

    def ret(t):
        return lambda D, by: pv(by[t]["ch"]["w"]) if t in by else None

    def yld(*ts):
        # The level, colored by its weekly change as in the Rates table (red
        # up, green down); no label (owner, 2026-11-30). The first ticker the
        # week's data has (the 10 and 30-year were ^TNX and ^TYX before 2.44.3).
        def f(D, by):
            r = next((by[t] for t in ts if by.get(t, {}).get("bps")), None)
            return C(cl(-round(r["bps"]["w"])), f"{r['last']:.2f}%") if r else None
        return f

    def vix(D, by):
        v = (D.get("vix") or {}).get("cur")
        return None if v is None else C(fear_class(band(v, VIX_BANDS)[1], VIX_BANDS), f"{v:.1f}")  # its zone's color, no label

    def cpi(D, by):
        # The latest CPI month published by that Friday, its change over a
        # year, red if it rose from the month before and green if it fell.
        r = next((r for r in D.get("inflation") or [] if r["t"] == "CPIAUCSL"), None)
        if not r:
            return None
        known = [x for x in CPI_SERIES if x[0] <= r["month"][:7]]
        if len(known) < 2:
            return C(cl(-round(r["yoy"] - r["prev"], 1)), f"{r['yoy']:.1f}%")
        (_, prev), (_, last) = known[-2], known[-1]
        return C(cl(-round(last - prev, 1)), f"{last:.1f}%")

    def unemp(D, by):
        # The unemployment rate in its trend step's color (roadmap item 26).
        # Weeks fetched before 2.54.0 have no history of their own, so they use
        # the newest week's, cut at the months BLS had released by that Friday
        # (each month comes out on the first Friday of the next).
        h = D.get("unrate")
        if not h:
            fri = dt.date.fromisoformat(D["friday"])

            def out_by(m):
                y, mo = int(m[:4]), int(m[5:7])
                nxt = dt.date(y + mo // 12, mo % 12 + 1, 1)
                return nxt + dt.timedelta(days=(4 - nxt.weekday()) % 7) <= fri
            h = [x for x in NEWEST_UNRATE if out_by(x[0])]
        if not [v for _, v in h if v is not None]:
            return None
        u = unemp_trend(h)
        return C(u["tone"], f"{u['rate']:.1f}%")

    # (header, value), in the owner's order (2026-11-30). The yields are the
    # three the inversion alert compares (2, 10 and 30-year).
    COLS = [("SPY", ret("SPY")), ("QQQ", ret("QQQ")), ("VXUS", ret("VXUS")), ("VIX", vix),
            ("2Y", yld("DGS2")), ("10Y", yld("DGS10", "^TNX")), ("30Y", yld("DGS30", "^TYX")), ("Fed Funds", yld("DFF")),
            ("CPI", cpi), ("Unemployment", unemp), ("30Y Mortgage", yld("MORTGAGE30US")),
            ("Oil", ret("CL=F")), ("Gold", ret("GC=F")), ("USD", ret("DX-Y.NYB")), ("BTC", ret("BTC-USD"))]
    rows = []
    for n, w in enumerate(weeks):
        iso = f"{w[:4]}-{w[4:6]}-{w[6:]}"
        f = HERE / "data" / f"{iso}.json"
        D = json.loads(f.read_text(encoding="utf-8")) if f.exists() else None
        by = {r["t"]: r for r in D["rows"]} if D else {}
        rows.append(f"<tr><td data-v='{w}'><a href='../{w}/index.html'><span class='ld'>{nice(w)}</span><span class='sd'>{w[4:6]}/{w[6:]}/{w[:4]}</span></a>" + (" <span class='mut latest'>Latest</span>" if n == 0 else "") + "</td>"
                    + f"<td class='hd'>{E(headline(iso)) or rich(NA)}</td>"
                    + "".join(f"<td>{rich((fn(D, by) if D else None) or NA)}</td>" for _, fn in COLS) + "</tr>")
    # Yearly recaps (roadmap item 34, owner 2026-12-26): a "<year> Full Year"
    # row among the weeks, placed at the year's last day, with the same columns
    # but for the full year: returns and price changes over the year, and the
    # year-end levels colored by their change over the year (yields, Fed funds
    # and the mortgage rate red up, green down; CPI and unemployment the same).
    years = sorted((p.parent.name for p in ARCHIVE.glob("*/index.html") if re.fullmatch(r"\d{4}", p.parent.name)), reverse=True)

    def year_row(y):
        R = json.loads((HERE / "data" / "recap" / f"{y}.json").read_text(encoding="utf-8"))
        S = json.loads((HERE / "data" / "summary" / f"recap-{y}.json").read_text(encoding="utf-8"))
        by = {r["t"]: r for r in R["rows"]}
        rt = {r["t"]: r for r in R["rates"]}

        def ytd(t):
            return pv(by[t]["ytd"]) if t in by else None

        def lvl(t):
            r = rt.get(t)
            return C(cl(-round((r["last"] - r["base"]) * 100)), f"{r['last']:.2f}%") if r else None

        def econ(t):
            e = R["econ"].get(t)
            if not e:
                return None
            last = next((v for _, v in reversed(e["months"]) if v is not None), None)
            return None if last is None else C(cl(-round(last - e["base"], 1)), f"{last:.1f}%")
        v = R["vix"]["last"]
        cells = [ytd("SPY"), ytd("QQQ"), ytd("VXUS"), C(fear_class(band(v, VIX_BANDS)[1], VIX_BANDS), f"{v:.1f}"),
                 lvl("DGS2"), lvl("DGS10"), lvl("DGS30"), lvl("DFF"), econ("CPIAUCSL"), econ("UNRATE"), lvl("MORTGAGE30US"),
                 ytd("CL=F"), ytd("GC=F"), ytd("DX-Y.NYB"), ytd("BTC-USD")]
        return (f"<tr class='year'><td data-v='{y}1231'><a href='../{y}/index.html'>{y} Full Year</a></td><td class='hd'>{E(S.get('headline', ''))}</td>"
                + "".join(f"<td>{rich(c or NA)}</td>" for c in cells) + "</tr>")
    year_rows = {f"{y}1231": year_row(y) for y in years}
    for key, row in year_rows.items():  # newest first: before the first week older than the year's end
        at = next((i for i, w in enumerate(weeks) if w < key), len(weeks))
        rows.insert(at + sum(1 for k in year_rows if k > key), row)
    if demo and rows:
        # Demo only: the real weeks repeated, marked, to fill 120 rows.
        real = list(rows)
        while len(rows) < 120:
            rows.append(real[len(rows) % len(real)].replace(" <span class='mut latest'>Latest</span>", "")
                        .replace("</a></td>", "</a> <span class='mut latest'>Demo copy</span></td>", 1))
    heads = ("<th aria-sort='descending'><button type='button'>Report</button></th><th class='hd'><button type='button'>Headline</button></th>"
             + "".join(f"<th><button type='button'>{h}</button></th>" for h, _ in COLS))
    total = len(rows)
    # 52 weeks at a time: the rest are in the page (search engines and readers
    # without JavaScript get them all) and are shown 52 more each time the page
    # nears its bottom.
    # Filters and sorting (owner, 2026-12-26): All Reports, Weekly Reports or
    # Full Year Reports, and every column header sorts (click again to flip;
    # numbers start highest first, headlines A to Z, n/a always last). The
    # 52-at-a-time loading applies to whatever is shown.
    script = ("<script>(function(){var b=document.querySelector('.scroll.wk'),tb=b.querySelector('tbody'),r=[].slice.call(tb.rows),"
              f"s=document.querySelector('.shown.wks'),k={PAGE},n=k,f='all',col=0,dir=-1,"
              "hs=[].slice.call(b.querySelectorAll('thead th'));"
              "function val(x,c){var t=x.cells[c];if(c===0)return t.getAttribute('data-v');var v=t.textContent.trim();"
              "if(c===1)return v.toLowerCase();var m=parseFloat(v.replace(/[^0-9.\\-]/g,''));return isNaN(m)?null:m;}"
              "function list(){return r.filter(function(x){return f==='all'||(f==='year')===x.classList.contains('year');});}"
              "function show(){var L=list();r.forEach(function(x){x.hidden=true;});L.forEach(function(x,i){x.hidden=i>=n;});"
              "s.textContent=n>=L.length?'All '+L.length+' reports shown.':'Showing '+n+' of '+L.length+' reports. Scroll down for more.';}"
              "function sort(){r.sort(function(a,c){var x=val(a,col),y=val(c,col);if(x===y)return 0;if(x===null)return 1;if(y===null)return -1;return (x<y?-1:1)*dir;});"
              "r.forEach(function(x){tb.appendChild(x);});hs.forEach(function(h,i){if(i===col)h.setAttribute('aria-sort',dir<0?'descending':'ascending');else h.removeAttribute('aria-sort');});}"
              "hs.forEach(function(h,i){h.querySelector('button').addEventListener('click',function(){if(col===i)dir=-dir;else{col=i;dir=i===1?1:-1;}sort();n=k;show();});});"
              "[].forEach.call(document.querySelectorAll('.filt button'),function(btn,_,all){btn.addEventListener('click',function(){f=btn.getAttribute('data-f');"
              "[].forEach.call(document.querySelectorAll('.filt button'),function(o){o.setAttribute('aria-pressed',o===btn?'true':'false');});n=k;show();});});"
              "show();window.addEventListener('scroll',function(){if(list().length>n&&window.innerHeight+window.scrollY>=document.documentElement.scrollHeight-600){n+=k;show();}});})();</script>\n")
    body = ("<body>\n<main>\n"
            '<nav class="crumbs" aria-label="Breadcrumb"><a href="../../index.html">Azqato Invests</a><span aria-hidden="true">/</span>'
            '<a href="../../indices/index.html">Indices &amp; ETFs</a><span aria-hidden="true">/</span>'
            '<a href="../index.html">Weekly Report</a><span aria-hidden="true">/</span><span aria-current="page">Past Reports</span></nav>\n'
            '<div class="head"><div><h1>Past Reports</h1></div></div>\n'
            # No subtitle or intro text (owner, 2026-11-30).
            "<div class='filt' role='group' aria-label='Show'><button type='button' class='btn' data-f='all' aria-pressed='true'>All Reports</button>"
            "<button type='button' class='btn' data-f='week' aria-pressed='false'>Weekly Reports</button>"
            "<button type='button' class='btn' data-f='year' aria-pressed='false'>Full Year Reports</button></div>\n"
            "<div class='card scroll wk' tabindex='0' role='region' aria-label='Past Reports table'><table class='past'><thead><tr>" + heads + "</tr></thead><tbody>"
            + "".join(rows) + "</tbody></table></div>\n"
            f"<p class='shown wks'>{total} reports.</p>\n" + script +
            '<footer>Information only, not advice. <a href="../index.html">Latest Weekly Report</a> · <a href="../../index.html">Azqato Invests</a> · '
            '<a href="../../indices/method.html">Index &amp; ETF Method</a></footer>\n</main>\n</body>\n</html>\n')
    page = head + "</head>\n" + body
    if demo:
        for rel, url in (("../../indices/method.html", SITE + "indices/method"), ("../../indices/index.html", SITE + "indices/"),
                         ("../../index.html", SITE), ("../index.html", SITE + "weekly/")):
            page = page.replace(f'href="{rel}', f'href="{url}').replace(f"href='{rel}", f"href='{url}")
        page = re.sub(r"href='\.\./(\d{8}|\d{4})/index\.html'", lambda m: f"href='{SITE}weekly/{m.group(1)}/'", page)
        assert 'href="../' not in page and "href='../" not in page, "a relative site link is left in the demo"
        page = page.replace('<nav class="crumbs"', DEMO_NOTE + '<nav class="crumbs"', 1)
        pathlib.Path(demo).write_text(page, encoding="utf-8", newline="\n")
        print("wrote demo", demo, "with", len(weeks), "reports")
        return
    out = ARCHIVE / "archive" / "index.html"
    out.parent.mkdir(exist_ok=True)
    out.write_text(page, encoding="utf-8", newline="\n")
    print("wrote", out.relative_to(ROOT), "with", len(weeks), "reports")


def sitemap_add(friday):
    """Lists the dated address in invests/sitemap.xml, newest first after the
    Weekly Report and Past Weekly Reports entries, where scripts/invests/site.py
    (weekly_archive()) puts them when it rewrites the sitemap."""
    sm = ROOT / "invests" / "sitemap.xml"
    s = sm.read_text(encoding="utf-8")
    url = f"{SITE}weekly/{slug(friday)}/"
    if f"<loc>{url}</loc>" in s:
        return
    lines = list(re.finditer(rf"  <url><loc>{re.escape(SITE)}weekly/([^<]*)</loc>.*?</url>" + "\n", s))
    assert lines, "the Weekly Report is missing from invests/sitemap.xml"
    first_dated = next((m for m in lines if DATED.fullmatch(m.group(1).rstrip("/"))), None)
    at = first_dated.start() if first_dated else lines[-1].end()
    s = s[:at] + f"  <url><loc>{url}</loc></url>" + "\n" + s[at:]
    sm.write_text(s, encoding="utf-8", newline="\n")


def main(friday, demo=None):
    D = json.loads((HERE / "data" / f"{friday}.json").read_text(encoding="utf-8"))
    if os.environ.get("WEEKLY_MOCK_UNEMP"):
        # Demo only: a made-up rise in unemployment over the last six months,
        # to preview the Rising steps (roadmap item 26). Never used live.
        assert demo, "the mock unemployment rise is for demos only"
        known = [i for i, (m, v) in enumerate(D["unrate"]) if v is not None]
        for i, v in zip(known[-6:], (4.0, 4.1, 4.3, 4.4, 4.4, 4.5)):
            D["unrate"][i][1] = v
    if os.environ.get("WEEKLY_MOCK_INVERT"):
        # Demo only (demo.py --mock-invert): a made-up inversion to preview the
        # callout. Never used for the live page.
        assert demo, "the mock inversion is for demos only"
        for r in D["rows"]:
            if r["t"] == "DGS10":
                r["last"] = 4.60
            if r["t"] == "T10Y2Y":
                r["last"] = -0.26
        # and two made-up quarters of shrinking GDP (owner, 2026-11-22)
        for e in D.get("econ") or []:
            if e["t"].startswith("A191") and e.get("hist"):
                e["hist"][-2][1], e["hist"][-1][1] = -0.6, -1.2
                e["last"] = -1.2
    d = dt.date.fromisoformat(friday)
    # The weekday from the date: a holiday week ends on Thursday (2026-12-24).
    week = f"Week ending {d:%A}, {d:%B} {d.day}, {d.year}"
    page = (HERE / "template.html").read_text(encoding="utf-8")
    fill = {"__SECTIONS__": build(D), "__EXPLAIN__": (HERE / "explain.html").read_text(encoding="utf-8").strip(),
            # Subtitle (owner, 2026-11-15): the same as the export header, a
            # link to the Discord and the Friday's date.
            # Past Reports link (owner, 2026-11-30, 2.51.0).
            "__SUB__": "<a class='discord' href='https://discord.com/invite/6bnZFtNd5p'>Discord</a> · " + E(f"{d:%B} {d.day}, {d.year}")
            + " · <a class='discord' href='archive/index.html'>Past Reports</a>", "__WEEK__": week, "__FETCHED__": D["fetched"]}
    for k, v in fill.items():
        assert page.count(k) == 1, k
        page = page.replace(k, v)
    if demo:
        for rel, url in (("../indices/method.html", SITE + "indices/method"), ("../indices/index.html", SITE + "indices/"),
                         ("../index.html", SITE)):
            page = page.replace(f'href="{rel}', f'href="{url}').replace(f"href='{rel}", f"href='{url}")
        page = page.replace("href='archive/index.html'", f"href='{SITE}weekly/archive/'").replace('href="archive/index.html"', f'href="{SITE}weekly/archive/"')
        assert 'href="../' not in page and "href='../" not in page, "a relative site link is left in the demo"
        page = page.replace('<nav class="crumbs"', DEMO_NOTE + '<nav class="crumbs"', 1)
        pathlib.Path(demo).write_text(page, encoding="utf-8", newline="\n")
        print("wrote demo", demo, "for", week)
        return
    copy = ARCHIVE / slug(friday) / "index.html"
    copy.parent.mkdir(exist_ok=True)
    copy.write_text(dated(page, friday), encoding="utf-8", newline="\n")
    print("wrote", copy.relative_to(ROOT), "for", week)
    sitemap_add(friday)
    archive_page()
    newest = max(p.parent.name for p in ARCHIVE.glob("*/index.html") if DATED.fullmatch(p.parent.name))
    if slug(friday) < newest:
        print("left", OUT.relative_to(ROOT), "alone: the latest report is", newest)
        return
    OUT.write_text(page, encoding="utf-8", newline="\n")
    print("wrote", OUT.relative_to(ROOT), "for", week)


if __name__ == "__main__":
    args = sys.argv[1:]
    if len(args) == 2 and args[0] == "--archive-demo":
        archive_page(args[1])
    elif len(args) == 3 and args[1] == "--demo":
        main(args[0], args[2])
    elif len(args) == 1:
        main(args[0])
    else:
        sys.exit(__doc__)
