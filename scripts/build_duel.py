#!/usr/bin/env python3
"""
The Daily Case: builds the animated profile cards from real GitHub activity.

Baker Street has seven houses, one for each of the last seven days.
  * a day with contributions -> case solved: lights on, chimney smoking (taller = more)
  * a day with none          -> Moriarty takes the house: lights out, cobwebs up
Light mode is narrated by the detective, dark mode by Professor Moriarty.
The sky follows the score: fireworks when every house is lit, a London
storm when the Professor is ahead.

Sherlock Holmes and Professor Moriarty are Arthur Conan Doyle's characters.
The pixel art here is original.

Usage
  python3 scripts/build_duel.py                 # live data, needs GITHUB_TOKEN
  python3 scripts/build_duel.py --demo losing   # preview a state, no token needed
  python3 scripts/build_duel.py --data my.json  # {"total": n, "days": [["2026-01-01", 3], ...]}

Standard library only. Python 3.8+.
"""
import argparse
import datetime as dt
import html
import json
import math
import os
import random
import re
import sys
import urllib.request
from string import Template

# --------------------------------------------------------------------------
# Things you may want to change
# --------------------------------------------------------------------------
LOGIN = os.environ.get("GH_LOGIN") or os.environ.get("GITHUB_REPOSITORY_OWNER") or "ManeeshJupalle"
HERO_NAME = "MANEESH HOLMES"
VILLAIN_NAME = "PROF. MORIARTY"
# What the detective says, one line at a time (22 characters max per line).
HERO_LINES = ["hi, i'm maneesh", "i build ai tools", "open to swe/ml roles"]

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSETS = os.path.join(ROOT, "assets")
README = os.path.join(ROOT, "README.md")

FONT = 'ui-monospace,SFMono-Regular,"SF Mono",Menlo,Consolas,"Liberation Mono",monospace'
W, H = 840, 420
SX, SY, SW, SH = 16, 52, 524, 272     # the scene box
GROUND = 300                          # y of the street
PANEL_X, PANEL_W = 556, 268
HOUSE_W, HOUSE_GAP, HOUSE_X0 = 32, 6, 148
PX = 5                                # size of one sprite pixel

THEMES = {
    "dark": dict(                     # London by night, as the Professor sees it
        bg="#0b0d17", border="#2b3150", sky_top="#070a16", sky_bot="#1d2748",
        text="#f1ece0", mute="#9a9fb8", panel="#10131f", line="#272c45",
        ground="#161a2b", ground_hi="#2f3654", cobble="#0d101c",
        far="#111830", mid="#18203c", halo="#10152a",
        hero="#fbbf24", hero_hi="#fef3c7", hero_lo="#b45309",
        bug="#a78bfa", bug_hi="#ddd6fe", bug_lo="#5b21b6",
        warn="#5eead4", outline="#05060d", white="#ffffff",
        house="#4a3545", house_hi="#5d4456", roof="#252a44", lit="#fbbf24", unlit="#1c1f33", door="#2a2030",
        lair="#2b2442", lair_roof="#191428", lair_win="#7c3aed", web="#d8dcf0",
        skin="#f1c9a5", tweed="#b08d57", tweed_lo="#86683a", cape="#a47a3c", cape_hi="#c79d5a",
        cape_lo="#6d4d21", pipe="#5b3a1e", ember="#fb923c", glass="#cbd5e1", lens="#bfe3ff",
        boot="#2a2118", shirt="#f4f1ea",
        m_skin="#ead9c5", m_shade="#c4ab94", m_mouth="#6b3f3a", m_hat="#2c2342", m_coat="#3a2f55", m_coat_hi="#52457a", m_hair="#b9b9c9",
        m_red="#e11d48", m_cane="#8c93ad", m_knob="#e5e7eb",
        bubble="#f8f6ee", bubble_text="#0b0d17", star="#c7d2fe",
        orb="#eef0ff", orb_lo="#bcc2e6", storm="#2a304f", rain="#9aa3c7", puff="#cfd3e6", fog="#cfd6f5",
        lamp="#0a0c16", flame="#f97316", flame_hi="#fde047",
    ),
    "light": dict(                    # Baker Street on a foggy morning, from the casebook
        bg="#fbf8f1", border="#dcd3bf", sky_top="#dce6ee", sky_bot="#f8ecd4",
        text="#231f1a", mute="#6b6458", panel="#fffdf8", line="#e4dccb",
        ground="#e3dccb", ground_hi="#c4b99f", cobble="#cfc5ad",
        far="#dfe2e2", mid="#d0d4d2", halo="#f7f0e0",
        hero="#b45309", hero_hi="#f59e0b", hero_lo="#78350f",
        bug="#6d28d9", bug_hi="#a78bfa", bug_lo="#4c1d95",
        warn="#0f766e", outline="#231f1a", white="#ffffff",
        house="#b9745a", house_hi="#cf8a70", roof="#5b5f73", lit="#fcd34d", unlit="#7b8194", door="#4a3328",
        lair="#6b5f78", lair_roof="#3b3442", lair_win="#c4b5fd", web="#ffffff",
        skin="#f1c9a5", tweed="#b08d57", tweed_lo="#86683a", cape="#a47a3c", cape_hi="#c79d5a",
        cape_lo="#6d4d21", pipe="#5b3a1e", ember="#ea580c", glass="#94a3b8", lens="#bfe3ff",
        boot="#2a2118", shirt="#ffffff",
        m_skin="#ead9c5", m_shade="#c4ab94", m_mouth="#6b3f3a", m_hat="#2a2233", m_coat="#3a3046", m_coat_hi="#57496a", m_hair="#b9b9c9",
        m_red="#be123c", m_cane="#4b4658", m_knob="#cbd5e1",
        bubble="#ffffff", bubble_text="#231f1a", star="#ffffff",
        orb="#fcd34d", orb_lo="#f59e0b", storm="#9aa0ad", rain="#7f8a9c", puff="#a8a39a", fog="#ffffff",
        lamp="#2b2722", flame="#ea580c", flame_hi="#facc15",
    ),
}

# --------------------------------------------------------------------------
# Pixel art. One character per pixel, '.' is empty.
# --------------------------------------------------------------------------
HOLMES = [                   # deerstalker, pipe, cape and magnifying glass
    ".....ooooo.......",
    "....occCcco......",
    "...occcCccco.....",
    "..oCcCcCcCcCo....",
    ".ooooooooooooo...",
    "...okkkkkkko.....",
    "...okekkkeko.....",
    ".q.okkkkkkko.....",
    ".Pppppkkkkko.....",
    "....okkkkko...gg.",
    "...ooowwwooo.gllg",
    "..oTttttttttogLlg",
    ".oTttttttttttogg.",
    ".ooootttttoooog..",
    "....oTttdttokg...",
    "....oTttdtto.....",
    "....oooooooo.....",
    ".....obo.obo.....",
    "....oooo.oooo....",
]
MORIARTY = [                 # top hat, high forehead, frock coat and cane
    ".....ooooooo.....",
    ".....ohhhhho.....",
    ".....ohhhhho.....",
    ".....oHHHHHo.....",
    "...ooooooooooo...",
    "....gkkkkkkkg....",
    "....oksskssko....",
    "....okekkkeko....",
    "....okkkskkko....",
    ".....okmmmko.....",
    "....oowwvwwoo....",
    "...occcwvwccco.N.",
    "...oCcccvcccco.n.",
    "...oCcccccccckkn.",
    "...oCcccccccco.n.",
    "...oCcccccccco.n.",
    "...ooooooooooo.n.",
    ".....obo.obo...n.",
    "....oooo.oooo..n.",
]
SPIDER = [                   # one of the Professor's agents
    "o..ooo..o",
    ".oobbboo.",
    "oobpbpboo",
    ".oobbboo.",
    "o..o.o..o",
    "o.......o",
]
MINI_HOLMES = [
    "..ccc..",
    ".cCcCc.",
    "ooooooo",
    ".kekek.",
    ".ttttt.",
    ".tTtTt.",
    ".b...b.",
]
FLAME = [
    "..f..",
    ".ff..",
    ".fff.",
    "ffyff",
    "fyyyf",
    ".fyf.",
]


def holmes_rows(mood):
    rows = list(HOLMES)
    if mood == "worried":                   # raised brows
        rows[5] = "...okokkkoko....."
    return rows


def moriarty_rows(mood):
    rows = list(MORIARTY)
    if mood == "grin":                      # he is winning: a thin smile, a glint in the eye
        rows[7] = "....okrkkkrko...."
        rows[8] = "....okmkskmko...."
    elif mood == "sulk":                    # he is losing: a heavy scowl
        rows[6] = "....okookooko...."
    return rows


def sprite(rows, colors, px, x=0, y=0, only=None, skip=None):
    """Turn a pixel grid into a few compact <path> elements, one per colour."""
    width = len(rows[0])
    assert all(len(r) == width for r in rows), "sprite rows must be the same width"
    paths = {}
    for r, row in enumerate(rows):
        c = 0
        while c < width:
            ch = row[c]
            if ch == "." or (only and ch not in only) or (skip and ch in skip):
                c += 1
                continue
            run = 1
            while c + run < width and row[c + run] == ch:
                run += 1
            paths.setdefault(ch, []).append(
                f"M{x + c * px} {y + r * px}h{run * px}v{px}h-{run * px}z")
            c += run
    return "".join(f'<path fill="{colors[ch]}" d="{"".join(d)}"/>' for ch, d in paths.items())


def silhouette(rows, color, px, x, y):
    return sprite(rows, {ch: color for row in rows for ch in row}, px, x, y)


def esc(s):
    return html.escape(str(s), quote=True)


def R(x, y, w, h, fill, extra=""):
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{fill}"{extra}/>'


# --------------------------------------------------------------------------
# Data
# --------------------------------------------------------------------------
QUERY = """
query($login: String!) {
  user(login: $login) {
    contributionsCollection {
      contributionCalendar {
        totalContributions
        weeks { contributionDays { date contributionCount } }
      }
    }
  }
}
"""


def fetch_calendar(login, token):
    body = json.dumps({"query": QUERY, "variables": {"login": login}}).encode()
    req = urllib.request.Request(
        "https://api.github.com/graphql", data=body,
        headers={"Authorization": f"bearer {token}", "Content-Type": "application/json",
                 "User-Agent": "daily-duel-card"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        payload = json.load(resp)
    if payload.get("errors"):
        raise RuntimeError(f"GitHub API error: {payload['errors']}")
    user = payload["data"]["user"]
    if not user:
        raise RuntimeError(f"GitHub user not found: {login}")
    cal = user["contributionsCollection"]["contributionCalendar"]
    days = [[d["date"], d["contributionCount"]] for w in cal["weeks"] for d in w["contributionDays"]]
    return {"total": cal["totalContributions"], "days": days}


def demo_calendar(kind):
    """Made-up data so each state of the card can be previewed without a token."""
    rnd = random.Random(7)
    today = dt.date.today()
    days = []
    for i in range(370, -1, -1):
        days.append([(today - dt.timedelta(days=i)).isoformat(),
                     rnd.choice([0, 0, 1, 2, 3, 5, 8, 13])])
    week = {"winning": [6, 14, 9, 22, 4, 11, 7],
            "even": [5, 0, 9, 0, 0, 12, 0],
            "losing": [0, 0, 3, 0, 0, 0, 0]}[kind]
    for i, n in enumerate(week):
        days[-7 + i][1] = n
    return {"total": sum(n for _, n in days), "days": days}


def compute(cal):
    days = sorted((d, int(n)) for d, n in cal["days"])
    if len(days) < 2:
        raise RuntimeError("not enough contribution data to draw the card")
    counts = [n for _, n in days]
    last7 = days[-7:]
    today_open = counts[-1] == 0                   # today can still be won
    decided = last7[:-1] if today_open else last7
    hero_days = sum(1 for _, n in decided if n > 0)

    i = len(counts) - 1
    if counts[i] == 0:
        i -= 1
    streak = 0
    while i >= 0 and counts[i] > 0:
        streak += 1
        i -= 1
    best = run = 0
    for n in counts:
        run = run + 1 if n > 0 else 0
        best = max(best, run)

    last30 = days[-30:]
    decided30 = last30[:-1] if today_open else last30
    return dict(
        today=dt.date.fromisoformat(days[-1][0]), last7=last7, last30=last30, today_open=today_open,
        hero_days=hero_days, bug_days=len(decided) - hero_days, decided=len(decided),
        ratio=hero_days / len(decided) if decided else 0.5,
        week=sum(n for _, n in last7), streak=streak, best=best,
        won30=sum(1 for _, n in decided30 if n > 0), lost30=sum(1 for _, n in decided30 if n == 0),
        total=int(cal.get("total") or sum(counts)), yesterday=counts[-2],
    )


# --------------------------------------------------------------------------
# Words. Light mode is the detective talking, dark mode is the Professor.
# --------------------------------------------------------------------------
def level(ratio):
    """3 = the detective holds the street ... 0 = Moriarty does."""
    return 3 if ratio >= 0.85 else 2 if ratio >= 0.5 else 1 if ratio >= 0.2 else 0


def plural(n, word):
    return f"{n:,} {word}" + ("" if n == 1 else "s")


def copy(stats, mode):
    lv = level(stats["ratio"])
    pick = random.Random(stats["today"].toordinal())
    y, streak = stats["yesterday"], stats["streak"]
    if mode == "light":
        report = pick.choice([
            f"Yesterday: {plural(y, 'contribution')}. Another case closed. Moriarty slipped away again.",
            f"Yesterday: {plural(y, 'contribution')} shipped. Elementary.",
            f"Yesterday: {plural(y, 'contribution')}. One more thread cut from the Professor's web.",
        ] if y > 0 else [
            "Yesterday: no commits. The trail went cold and Moriarty took a house.",
            "Yesterday: a quiet day at Baker Street. The Professor did not rest.",
        ])
        return dict(
            title="221B BAKER STREET", panel="CASEBOOK", chip="CASE NOTES", report=report,
            status=["MORIARTY AT LARGE", "TRAIL GOING COLD", "THE GAME IS AFOOT", "LONDON IS SAFE"][lv],
            rows=[("THIS WEEK", plural(stats["week"], "contribution")),
                  ("STREAK", plural(streak, "day")),
                  ("BEST RUN", plural(stats["best"], "day")),
                  ("LAST 365", f"{stats['total']:,}")],
            strip=f"{stats['won30']} solved",
            bar="CASES SOLVED", bar_share=stats["ratio"], bar_side="hero",
            legend=["solved: I shipped that day (taller = more)",
                    "Moriarty's: a zero-commit day", "today, still open"],
            hint="psst: switch GitHub to dark mode and Moriarty tells it his way.",
        )
    report = pick.choice([
        f"Yesterday he shipped {plural(y, 'contribution')}. An irritating display of competence.",
        f"Yesterday: {plural(y, 'contribution')}. One more thread of my web, cut.",
        f"Yesterday he closed another case: {plural(y, 'contribution')}. I remain patient.",
    ] if y > 0 else [
        "Yesterday: nothing. The detective rests. My web grows.",
        "Yesterday he was idle. I was not.",
    ])
    return dict(
        title="MORIARTY'S WEB", panel="PROFESSOR'S LEDGER", chip="MEMORANDUM", report=report,
        status=["LONDON IS MINE", "THE WEB TIGHTENS", "A WORTHY GAME", "MY WEB UNRAVELS"][lv],
        rows=[("HIS OUTPUT", plural(stats["week"], "contribution")),
              ("HIS STREAK", plural(streak, "day")),
              ("HIS BEST", plural(stats["best"], "day")),
              ("LAST 365", f"{stats['total']:,}")],
        strip=f"{stats['lost30']} mine",
        bar="MY GRIP ON LONDON", bar_share=1 - stats["ratio"], bar_side="bug",
        legend=["his: he shipped that day (taller = more)",
                "mine: he skipped a day", "today, still open"],
        hint="psst: switch GitHub to light mode for the detective's account.",
    )


def villain_lines(stats):
    lv = level(stats["ratio"])
    if lv == 3:
        return [f"{stats['streak']}-day streak. vexing.", "my web has holes now", "we shall meet again"]
    if lv == 2:
        return ["one house at a time", "skip a day, detective", "a worthy opponent"]
    if lv == 1:
        return ["the web tightens", "skip a day, detective", "soon, mr. holmes"]
    return ["london is mine", "no commits? splendid", "checkmate, detective"]


# --------------------------------------------------------------------------
# Motion
# --------------------------------------------------------------------------
CSS = Template("""
text{font-family:$font;fill:$text}
.m{fill:$mute}.b{font-weight:700}.sp{letter-spacing:1.5px}
.bob{animation:bob 1.2s steps(1) infinite}
.swy{animation:swy 3.2s steps(1) infinite}
.ant{animation:onoff 1s steps(1) infinite}
.la{animation:onoff2 .5s steps(1) infinite}
.lb{opacity:0;animation:offon .5s steps(1) infinite}
.tw{animation:tw 3s ease-in-out infinite}
.fk{animation:flag .3s steps(1) infinite}
.wn{animation:onoff 2.6s steps(1) infinite}
.gas{animation:gas 2.2s steps(1) infinite}
.pend{animation:onoff 1.4s steps(1) infinite}
.live{animation:onoff 1.6s steps(1) infinite}
.pulse{animation:pulse 4s ease-in-out infinite}
.cl{animation:drift 70s linear infinite}
.cl3{animation:sway 7s ease-in-out infinite alternate}
.fog{animation:sway2 16s ease-in-out infinite alternate}
.bird{animation:fly 38s linear infinite}
.sst{opacity:0;animation:sst 9s linear infinite 2s}
.scan{animation:scan 7s linear infinite}
.gl{opacity:0;animation:gl 5s steps(1) infinite}
.orb{animation:orb 9s linear infinite}
.l1{animation:l1 9s steps(1) infinite}.l2{opacity:0;animation:l2 9s steps(1) infinite}.l3{opacity:0;animation:l3 9s steps(1) infinite}
.grow{animation:grow .6s steps(8) backwards}
.pop{animation:pop .3s steps(3) backwards}
.row{animation:rowin .45s ease-out backwards}
.seg{animation:seg .5s steps(1) backwards}
.ty{animation:ty .01s steps(1) backwards}
.cur{animation:ty .01s steps(1) backwards,onoff 1s steps(1) infinite}
.sheen{animation:sheen 5s linear infinite 1.5s}
.shine{animation:shine 3.6s linear infinite 1.8s}
.ping{animation:ping 1.8s ease-out infinite}
.shot{opacity:0}
.sh{animation:shoth 4s linear infinite}
.sb{animation:shotb 4s linear infinite}
.hit{animation:hit 4s linear infinite}
.fx{opacity:0;animation:fx 4s linear infinite}
.wf{opacity:0;animation:wf 4s steps(1) infinite}
.fwr{opacity:0;animation:fwr 4.5s linear infinite}
.fwp{opacity:0;animation:fwp 4.5s linear infinite}
.fwq{opacity:0;animation:fwq 4.5s linear infinite}
.bolt{opacity:0;animation:bolt 5s steps(1) infinite}
.flash{opacity:0;animation:flash 5s steps(1) infinite}
.rn{animation:rn .8s linear infinite}
.puff{opacity:0;animation:puff 2.4s linear infinite}
.smk{opacity:0;animation:smk 3.6s linear infinite}
.ha{opacity:0;animation:ha 1.8s steps(1) infinite}
.sweat{opacity:0;animation:sweat 1.8s linear infinite}
@keyframes bob{0%,49%{transform:translateY(0)}50%,100%{transform:translateY(-3px)}}
@keyframes swy{0%,24%{transform:translateX(0)}25%,49%{transform:translateX(2px)}50%,74%{transform:translateX(0)}75%,100%{transform:translateX(-2px)}}
@keyframes onoff{0%,49%{opacity:1}50%,100%{opacity:.15}}
@keyframes onoff2{0%,49%{opacity:1}50%,100%{opacity:0}}
@keyframes offon{0%,49%{opacity:0}50%,100%{opacity:1}}
@keyframes gas{0%,61%{opacity:1}62%,66%{opacity:.6}67%,84%{opacity:1}85%,88%{opacity:.75}89%,100%{opacity:1}}
@keyframes tw{0%,100%{opacity:.9}50%{opacity:.2}}
@keyframes flag{0%,49%{transform:translateY(0)}50%,100%{transform:translateY(2px)}}
@keyframes pulse{0%,100%{opacity:1}50%{opacity:.5}}
@keyframes drift{from{transform:translateX(-90px)}to{transform:translateX(560px)}}
@keyframes sway{from{transform:translateX(-10px)}to{transform:translateX(10px)}}
@keyframes sway2{from{transform:translateX(-40px)}to{transform:translateX(40px)}}
@keyframes fly{from{transform:translateX(-40px)}to{transform:translateX(580px)}}
@keyframes sst{0%,86%{opacity:0;transform:translate(0,0)}87%{opacity:1}96%{opacity:1;transform:translate(-120px,56px)}97%,100%{opacity:0;transform:translate(-120px,56px)}}
@keyframes scan{from{transform:translateY(-50px)}to{transform:translateY(290px)}}
@keyframes gl{0%,91%{opacity:0}92%{opacity:.85;transform:translate(2px,0)}94%{opacity:0}96%{opacity:.85;transform:translate(-2px,1px)}98%,100%{opacity:0}}
@keyframes orb{to{stroke-dashoffset:-$perim}}
@keyframes l1{0%{opacity:1}33.3%,100%{opacity:0}}
@keyframes l2{0%{opacity:0}33.3%{opacity:1}66.6%,100%{opacity:0}}
@keyframes l3{0%{opacity:0}66.6%,100%{opacity:1}}
@keyframes grow{from{transform:scaleY(0)}to{transform:scaleY(1)}}
@keyframes pop{from{opacity:0;transform:translateY(6px)}to{opacity:1;transform:translateY(0)}}
@keyframes rowin{from{opacity:0;transform:translateX(-10px)}to{opacity:1;transform:translateX(0)}}
@keyframes seg{from{opacity:.12}to{opacity:1}}
@keyframes ty{from{opacity:0}to{opacity:1}}
@keyframes sheen{0%{transform:translateX(0)}35%,100%{transform:translateX(360px)}}
@keyframes shine{0%{transform:translateX(0)}40%,100%{transform:translateX(300px)}}
@keyframes ping{0%{transform:scale(1);opacity:.7}100%{transform:scale(3.2);opacity:0}}
@keyframes shoth{0%{transform:translate(0,0);opacity:0}2%{opacity:1}9%{transform:translate(84px,-40px)}18%{transform:translate(170px,-56px)}27%{transform:translate(256px,-46px)}34%{transform:translate(334px,-16px);opacity:1}36%,100%{transform:translate(342px,-12px);opacity:0}}
@keyframes shotb{0%{transform:translate(0,0);opacity:0}2%{opacity:1}9%{transform:translate(-82px,-40px)}18%{transform:translate(-166px,-56px)}27%{transform:translate(-250px,-40px)}34%{transform:translate(-322px,6px);opacity:1}36%,100%{transform:translate(-330px,12px);opacity:0}}
@keyframes hit{0%,34%{transform:translateX(0)}36%{transform:translateX(4px)}38%{transform:translateX(-3px)}40%{transform:translateX(2px)}42%,100%{transform:translateX(0)}}
@keyframes fx{0%,33%{opacity:0;transform:translateX(0)}34%{opacity:1}42%{opacity:1;transform:translateX(15px)}46%,100%{opacity:0;transform:translateX(18px)}}
@keyframes wf{0%,34%{opacity:0}35%{opacity:.85}37%,100%{opacity:0}}
@keyframes fwr{0%{opacity:1;transform:translateY(70px)}11%{opacity:1;transform:translateY(0)}12%,100%{opacity:0;transform:translateY(0)}}
@keyframes fwp{0%,11%{opacity:0;transform:translateX(0)}12%{opacity:1}34%{opacity:1;transform:translateX(22px)}48%,100%{opacity:0;transform:translateX(27px)}}
@keyframes fwq{0%,11%{opacity:0;transform:translateX(0)}12%{opacity:1}30%{opacity:1;transform:translateX(11px)}42%,100%{opacity:0;transform:translateX(14px)}}
@keyframes bolt{0%,60%{opacity:0}61%{opacity:1}63%{opacity:0}65%{opacity:1}68%,100%{opacity:0}}
@keyframes flash{0%,60%{opacity:0}61%{opacity:.2}63%{opacity:0}65%{opacity:.12}68%,100%{opacity:0}}
@keyframes rn{from{transform:translate(0,-20px)}to{transform:translate(-36px,260px)}}
@keyframes puff{0%{opacity:0;transform:translateY(0)}15%{opacity:.9}100%{opacity:0;transform:translateY(-16px)}}
@keyframes smk{0%{opacity:0;transform:translate(0,0)}12%{opacity:.6}100%{opacity:0;transform:translate(-8px,-20px)}}
@keyframes ha{0%,10%{opacity:0}11%,55%{opacity:1}56%,100%{opacity:0}}
@keyframes sweat{0%{opacity:0;transform:translateY(0)}20%{opacity:1}100%{opacity:0;transform:translateY(12px)}}
@media (prefers-reduced-motion:reduce){*{animation:none!important}}
""")


def delay(seconds):
    return f' style="animation-delay:{seconds:.2f}s"'


# --------------------------------------------------------------------------
# Scene pieces
# --------------------------------------------------------------------------
def disc(cx, cy, r, fill, step=2):
    """A circle made of pixel rows."""
    d = []
    for dy in range(-r, r, step):
        half = int(math.sqrt(max(0, r * r - (dy + step / 2) ** 2)) // step * step)
        if half:
            d.append(f"M{cx - half} {cy + dy}h{2 * half}v{step}h-{2 * half}z")
    return f'<path fill="{fill}" d="{"".join(d)}"/>'


def rooftops(seed, hmin, hmax, fill, glow=None):
    """A row of distant London rooftops with chimney pots."""
    rnd = random.Random(seed)
    x, shapes, windows = SX - 6, [], []
    while x < SX + SW:
        w = rnd.choice([16, 20, 24, 28, 34])
        h = rnd.randint(hmin, hmax)
        shapes.append(f"M{x} {GROUND}v-{h}h{w}v{h}z")
        if rnd.random() < 0.55:                              # a chimney stack
            cx = x + rnd.choice([3, w - 8])
            shapes.append(f"M{cx} {GROUND - h}v-7h5v7z")
        if glow:
            for _ in range(rnd.randint(0, 3)):
                windows.append(f"M{x + rnd.randrange(3, w - 4)} {GROUND - rnd.randrange(8, h - 4)}h2v3h-2z")
        x += w + rnd.choice([0, 0, 2])
    out = f'<path fill="{fill}" d="{"".join(shapes)}"/>'
    if windows:
        out += f'<path fill="{glow}" opacity=".45" d="{"".join(windows)}"/>'
    return out


def landmarks(t, mode):
    """A clock tower and a great dome on the horizon."""
    g, c = GROUND, t["mid"]
    tower = (f'<path fill="{c}" d="M258 {g}v-150h20v150zM255 {g - 158}h26v8h-26zM259 {g - 168}h18v10h-18z'
             f'M262 {g - 178}h12v10h-12zM266 {g - 194}h4v16h-4z"/>')
    face = (f'<g opacity=".3"><circle class="pulse" cx="268" cy="{g - 140}" r="13" fill="{t["lit"]}" shape-rendering="auto"/></g>'
            f'<rect x="262" y="{g - 146}" width="12" height="12" fill="{t["lit"]}"/>'
            f'<path fill="{t["outline"]}" d="M267 {g - 144}h2v5h3v2h-5z"/>')
    dome = (f'<path fill="{t["far"]}" d="M322 {g}v-98h36v98zM325 {g - 106}h30v8h-30zM329 {g - 113}h22v7h-22z'
            f'M334 {g - 119}h12v6h-12zM337 {g - 131}h6v12h-6zM339 {g - 141}h2v10h-2z"/>')
    return dome + tower + face


def sky(t, mode):
    o = [R(SX, SY, SW, SH, "url(#sky)")]
    rnd = random.Random(11)
    if mode == "dark":
        for _ in range(30):
            s = rnd.choice([2, 2, 3])
            x, y = rnd.randint(SX + 6, SX + SW - 60), rnd.randint(SY + 6, 200)
            o.append(f'<rect class="tw"{delay(rnd.random() * 3)} x="{x}" y="{y}" width="{s}" height="{s}" fill="{t["star"]}"/>')
        o.append(f'<g opacity=".13"><circle class="pulse" cx="498" cy="90" r="27" fill="{t["orb"]}"/></g>')
        o.append(disc(498, 90, 14, t["orb"]))
        o.append(f'<path fill="{t["orb_lo"]}" d="M490 82h6v4h-6zM500 92h4v4h-4zM492 96h4v2h-4z"/>')
        o.append(f'<g class="sst"><rect x="430" y="64" width="3" height="3" fill="{t["white"]}"/>'
                 f'<rect x="434" y="62" width="4" height="2" fill="{t["white"]}" opacity=".6"/>'
                 f'<rect x="439" y="60" width="5" height="2" fill="{t["white"]}" opacity=".3"/></g>')
        for cx, cy, d in ((470, 100, -8), (250, 74, -40)):      # thin cloud across the moon
            o.append(f'<g class="cl"{delay(d)} fill="{t["storm"]}" opacity=".7">'
                     f'<rect x="{cx - 60}" y="{cy}" width="58" height="5"/><rect x="{cx - 48}" y="{cy - 4}" width="30" height="4"/></g>')
    else:
        o.append(f'<g opacity=".3"><circle class="pulse" cx="60" cy="92" r="28" fill="{t["orb"]}"/></g>')
        o.append(disc(60, 92, 13, t["orb"]))
        for cx, cy, d in ((60, 124, 0), (300, 70, -26), (430, 104, -47)):
            o.append(f'<g class="cl"{delay(d)} fill="{t["star"]}">'
                     f'<rect x="{cx - 60}" y="{cy}" width="54" height="8"/>'
                     f'<rect x="{cx - 50}" y="{cy - 8}" width="30" height="8"/>'
                     f'<rect x="{cx - 66}" y="{cy + 8}" width="66" height="6"/></g>')
        for by, d in ((78, -6), (112, -21)):
            o.append(f'<g class="bird"{delay(d)} fill="none" stroke="{t["mute"]}" stroke-width="2" shape-rendering="auto">'
                     f'<path class="la" d="M0 {by}l4 3l4-3"/><path class="lb" d="M0 {by + 3}l4-3l4 3"/></g>')
    return "".join(o)


def firework(cx, cy, col, col2, wait):
    st = delay(wait)
    o = [f'<rect class="fwr"{st} x="{cx - 1}" y="{cy}" width="3" height="8" fill="{col2}"/>']
    for k in range(10):
        o.append(f'<g transform="rotate({k * 36} {cx} {cy})"><rect class="fwp"{st} x="{cx}" y="{cy - 2}" '
                 f'width="4" height="4" fill="{col}"/></g>')
    for k in range(6):
        o.append(f'<g transform="rotate({k * 60 + 30} {cx} {cy})"><rect class="fwq"{st} x="{cx}" y="{cy - 1}" '
                 f'width="3" height="3" fill="{col2}"/></g>')
    return "".join(o)


def storm(t, raining):
    rnd = random.Random(5)
    o = []
    for i in range(9):
        x, y = SX - 24 + i * 62 + rnd.randint(-8, 8), SY + rnd.randint(-2, 8)
        o.append(f'<g class="cl3"{delay(-i * 1.3)} fill="{t["storm"]}"><rect x="{x}" y="{y}" width="74" height="16"/>'
                 f'<rect x="{x + 12}" y="{y + 16}" width="44" height="8"/></g>')
    for (x, y), wait in (((214, 82), 0), ((408, 78), 2.3)):
        o.append(f'<path class="bolt"{delay(wait)} fill="{t["hero_hi"]}" '
                 f'd="M{x} {y}h10l-7 18h10l-21 32l6-22h-9z"/>')
        o.append(f'<rect class="flash"{delay(wait)} x="{SX}" y="{SY}" width="{SW}" height="{SH}" fill="#fff"/>')
    if raining:
        for _ in range(40):
            x = rnd.randint(SX, SX + SW + 30)
            o.append(f'<rect class="rn" style="animation-delay:-{rnd.random():.2f}s;animation-duration:{.6 + rnd.random() * .4:.2f}s" '
                     f'x="{x}" y="{SY}" width="2" height="9" fill="{t["rain"]}" opacity=".55"/>')
    return "".join(o)


def fog(t, mode, lv):
    """Low fog drifting along the street; it thickens when the Professor is ahead."""
    bands = [(60, 268, 230, 0), (300, 278, 260, -6), (180, 288, 300, -11)]
    if lv <= 1:
        bands += [(40, 246, 280, -3), (320, 234, 220, -9)]
    op = (".12" if mode == "dark" else ".34")
    return "".join(f'<g opacity="{op}"><rect class="fog"{delay(d)} x="{x}" y="{y}" width="{w}" height="9" rx="4.5" '
                   f'fill="{t["fog"]}" shape-rendering="auto"/></g>' for x, y, w, d in bands)


def gas_lamp(x, t):
    g = GROUND
    return (f'<g opacity=".2"><circle class="pulse" cx="{x + 1.5}" cy="{g - 50}" r="17" fill="{t["lit"]}" shape-rendering="auto"/></g>'
            + R(x, g - 44, 3, 44, t["lamp"]) + R(x - 2, g - 3, 7, 3, t["lamp"])
            + R(x - 3, g - 57, 9, 13, t["lamp"]) + R(x - 4, g - 59, 11, 3, t["lamp"])
            + f'<rect class="gas"{delay(x % 7 * .3)} x="{x - 1}" y="{g - 54}" width="5" height="8" fill="{t["lit"]}"/>')


def bubble(x, y, w, h, tail_x, lines, t):
    """A speech bubble with stepped pixel corners; its lines take turns."""
    out = [f'<path d="M{x + 4} {y}h{w - 8}v4h4v{h - 8}h-4v4h-{w - 8}v-4h-4v-{h - 8}h4z" '
           f'fill="{t["bubble"]}" stroke="{t["outline"]}" stroke-width="2"/>',
           f'<path d="M{tail_x} {y + h}h12v4h-4v4h-4v-4h-4z" fill="{t["bubble"]}" '
           f'stroke="{t["outline"]}" stroke-width="2"/>',
           f'<rect x="{tail_x + 1}" y="{y + h - 2}" width="10" height="3" fill="{t["bubble"]}"/>']
    for i, line in enumerate(lines[:3]):
        out.append(f'<text class="b l{i + 1}" x="{x + w / 2}" y="{y + h / 2 + 4}" font-size="11" '
                   f'text-anchor="middle" style="fill:{t["bubble_text"]}">{esc(line)}</text>')
    return "".join(out)


def house(index, day, n, x, t, state, height):
    """One day of the week as a townhouse. state: hero | bug | open."""
    top = GROUND - height
    mid = x + HOUSE_W / 2
    rnd = random.Random(f"{day}-{index}")
    wait = 0.25 + index * 0.12
    halo = f'paint-order:stroke;stroke:{t["halo"]};stroke-width:3px'
    if state == "open":
        return (f'<g class="pop"{delay(wait + .4)}>'
                f'<rect class="pend" x="{x + 1}" y="{top + 1}" width="{HOUSE_W - 2}" height="{height - 1}" '
                f'fill="none" stroke="{t["warn"]}" stroke-width="2" stroke-dasharray="4 4"/>'
                f'<text class="b pend" x="{mid}" y="{top - 8}" font-size="12" text-anchor="middle" '
                f'style="fill:{t["warn"]};{halo}">?</text></g>')

    solved = state == "hero"
    b = []
    if solved:
        b.append(R(x + 4, top - 19, 6, 12, t["roof"]))                           # chimney
        b.append(R(x + 3, top - 21, 8, 3, t["house_hi"]))
        b.append(R(x, top, HOUSE_W, height, t["house"]))
        b.append(R(x, top, 3, height, t["house_hi"]))                            # light on the left edge
        for step, (dx, w) in enumerate(((-2, 36), (4, 24), (10, 12))):           # pitched roof
            b.append(R(x + dx, top - 4 * (step + 1), w, 4, t["roof"]))
        for wy in range(top + 8, GROUND - 26, 14):                               # sash windows
            for wx in (x + 5, x + 19):
                lit = rnd.random() < 0.8
                cls = ' class="gas"' + delay(rnd.random() * 2) if lit and rnd.random() < 0.3 else ""
                b.append(R(wx - 1, wy - 1, 10, 11, t["roof"]))
                b.append(f'<rect{cls} x="{wx}" y="{wy}" width="8" height="9" fill="{t["lit"] if lit else t["unlit"]}"/>')
                b.append(R(wx + 3, wy, 2, 9, t["roof"]) + R(wx, wy + 4, 8, 1, t["roof"]))
        b.append(R(x + 11, GROUND - 16, 10, 16, t["roof"]))                      # front door with a fanlight
        b.append(R(x + 12, GROUND - 11, 8, 11, t["door"]) + R(x + 12, GROUND - 15, 8, 3, t["lit"]))
        b.append(R(x + 17, GROUND - 6, 2, 2, t["lit"]))
    else:                                                                        # taken by the Professor
        b.append(R(x, top, HOUSE_W, height, t["lair"]))
        b.append(R(x - 2, top - 4, 36, 4, t["lair_roof"]) + R(x + 4, top - 8, 14, 4, t["lair_roof"]))
        for wx in (x + 5, x + 19):
            b.append(R(wx - 1, top + 6, 10, 11, t["lair_roof"]))
            b.append(f'<rect class="wn"{delay(rnd.random() * 2)} x="{wx}" y="{top + 7}" width="8" height="9" fill="{t["lair_win"]}"/>')
        b.append(R(x + 11, GROUND - 14, 10, 14, t["lair_roof"]))
        b.append(f'<path d="M{x + 12} {GROUND - 12}l8 10M{x + 20} {GROUND - 12}l-8 10" stroke="{t["lair_win"]}" '
                 f'stroke-width="1.5" fill="none" shape-rendering="auto"/>')     # boarded door
        b.append(f'<path d="M{x} {top}l15 15M{x} {top}h17M{x} {top}v17M{x + 6} {top}q1 5 -6 6M{x + 12} {top}q1 11 -12 12" '
                 f'stroke="{t["web"]}" stroke-width="1" fill="none" opacity=".55" shape-rendering="auto"/>')   # cobweb
    out = [f'<g class="grow" style="transform-origin:{x}px {GROUND}px;animation-delay:{wait:.2f}s">{"".join(b)}</g>']

    d = [f'<g class="pop"{delay(wait + .55)}>']
    if solved:
        label_x, label_y = x + 21, top - 24
    else:
        pal = dict(o=t["outline"] if t["web"] == "#ffffff" else t["bug_lo"], b=t["bug"], p=t["outline"])
        d.append(f'<g class="bob"{delay(index * .2)}>{sprite(SPIDER, pal, 2, x + 14, top - 20)}</g>')
        label_x, label_y = mid, top - 26
    d.append(f'<text class="b" x="{label_x}" y="{label_y}" font-size="11" text-anchor="middle" '
             f'style="fill:{t["hero"] if solved else t["bug"]};{halo}">{n}</text></g>')
    out += d
    if solved:                                                                   # chimney smoke
        for k in range(2):
            out.append(f'<rect class="smk"{delay(wait + 1 + k * 1.8 + index * .37)} x="{x + 5}" y="{top - 26}" '
                       f'width="4" height="4" fill="{t["puff"]}"/>')
    return "".join(out)


def burst(cx, cy, col, wait):
    """Little sparks where a shot lands."""
    return "".join(f'<g transform="rotate({k * 60 + 15} {cx} {cy})"><rect class="fx"{delay(wait)} x="{cx + 4}" '
                   f'y="{cy - 2}" width="4" height="4" fill="{col}"/></g>' for k in range(6))


def typed(text, x, y, size, start):
    """Text that types itself out once, then leaves a blinking cursor."""
    spans = "".join(f'<tspan class="ty"{delay(start + i * 0.028)}>{esc(ch)}</tspan>' for i, ch in enumerate(text))
    end = start + len(text) * 0.028
    return (f'<text x="{x}" y="{y}" font-size="{size}" xml:space="preserve" style="white-space:pre">{spans}'
            f'<tspan class="cur" style="animation-delay:{end:.2f}s,{end:.2f}s">_</tspan></text>')


# --------------------------------------------------------------------------
# The card
# --------------------------------------------------------------------------
def card(stats, mode):
    t = THEMES[mode]
    words = copy(stats, mode)
    lv = level(stats["ratio"])
    hero_shoots = stats["ratio"] >= 0.45
    bug_shoots = stats["ratio"] <= 0.55
    bug_wait = 2.0 if hero_shoots and bug_shoots else 0.0
    lead = t["hero"] if lv >= 2 else t["bug"]
    status_col = [t["bug"], t["bug"], t["warn"], t["hero"]][lv]
    perim = 2 * (W - 1 + H - 1) - 8 * 12 + 2 * math.pi * 12
    css = CSS.substitute(font=FONT, text=t["text"], mute=t["mute"], perim=f"{perim:.1f}")
    h_pal = dict(o=t["outline"], c=t["tweed"], C=t["tweed_lo"], k=t["skin"], e=t["outline"], p=t["pipe"],
                 P=t["pipe"], q=t["ember"], w=t["shirt"], t=t["cape"], T=t["cape_hi"], d=t["cape_lo"],
                 g=t["glass"], l=t["lens"], L=t["white"], b=t["boot"])
    m_pal = dict(o=t["outline"], h=t["m_hat"], H=t["m_red"], g=t["m_hair"], k=t["m_skin"], e=t["outline"],
                 r=t["m_red"], m=t["m_mouth"], s=t["m_shade"], w=t["shirt"], v=t["m_red"], c=t["m_coat"], C=t["m_coat_hi"],
                 N=t["m_knob"], n=t["m_cane"], b=t["boot"])
    date_txt = stats["today"].strftime("%b %d, %Y").replace(" 0", " ")
    hero_mood = "happy" if lv == 3 else "worried" if lv <= 1 else "normal"
    villain_mood = "sulk" if lv == 3 else "grin" if lv <= 1 else "menace"

    o = []
    o.append(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" '
             f'role="img" aria-labelledby="dt dd">')
    o.append('<title id="dt">The Daily Case: Maneesh as Sherlock Holmes vs Professor Moriarty</title>')
    o.append(f'<desc id="dd">Pixel-art card built from real GitHub activity. Status: {esc(words["status"].lower())}. '
             f'{plural(stats["week"], "contribution")} in the last 7 days, a {stats["streak"]}-day streak, '
             f'{stats["total"]:,} contributions in the last year. Updated {date_txt}.</desc>')
    o.append(f"<style>{css}</style>")
    o.append(f'<defs><linearGradient id="sky" x1="0" y1="0" x2="0" y2="1">'
             f'<stop offset="0" stop-color="{t["sky_top"]}"/><stop offset="1" stop-color="{t["sky_bot"]}"/></linearGradient>'
             f'<linearGradient id="hz" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{lead}" stop-opacity="0"/>'
             f'<stop offset="1" stop-color="{lead}" stop-opacity="{".26" if mode == "dark" else ".2"}"/></linearGradient>'
             f'<linearGradient id="sb" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff" stop-opacity="0"/>'
             f'<stop offset=".5" stop-color="#fff" stop-opacity=".06"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>'
             f'<clipPath id="sc"><rect x="{SX}" y="{SY}" width="{SW}" height="{SH}" rx="8"/></clipPath>'
             f'<pattern id="scan" width="4" height="4" patternUnits="userSpaceOnUse">'
             f'<rect width="4" height="1" fill="{t["text"]}" opacity=".03"/></pattern>'
             f'<pattern id="cob" width="14" height="8" patternUnits="userSpaceOnUse">'
             f'<rect x="1" y="1" width="5" height="2" fill="{t["cobble"]}"/><rect x="8" y="5" width="5" height="2" fill="{t["cobble"]}"/></pattern></defs>')
    o.append(f'<rect x=".5" y=".5" width="{W - 1}" height="{H - 1}" rx="12" fill="{t["bg"]}" stroke="{t["border"]}"/>')

    # two comets chase each other round the border; the longer one is whoever is ahead
    for col, share, wait in ((t["hero"], stats["ratio"], 0), (t["bug"], 1 - stats["ratio"], -4.5)):
        length = 50 + 170 * share
        o.append(f'<rect class="orb"{delay(wait)} x=".5" y=".5" width="{W - 1}" height="{H - 1}" rx="12" fill="none" '
                 f'stroke="{col}" stroke-width="2" stroke-linecap="round" '
                 f'stroke-dasharray="{length:.0f} {perim - length:.1f}"/>')

    # header
    o.append(f'<rect class="live" x="18" y="22" width="8" height="8" fill="{t["hero"] if mode == "light" else t["bug"]}"/>')
    if mode == "dark":
        o.append(f'<text class="b sp gl" x="34" y="31" font-size="13" style="fill:{t["bug"]}">{esc(words["title"])}</text>')
    o.append(f'<text class="b sp" x="34" y="31" font-size="13">{esc(words["title"])}'
             f'<tspan class="m" font-weight="400" dx="10">// THE DAILY CASE</tspan></text>')
    o.append(f'<text class="m" x="{W - 18}" y="31" font-size="11" text-anchor="end">'
             f'@{esc(LOGIN)} · live from GitHub · {date_txt}</text>')

    # ---- scene ---------------------------------------------------------
    o.append('<g clip-path="url(#sc)" shape-rendering="crispEdges">')
    o.append(sky(t, mode))
    o.append(rooftops(21, 56, 104, t["far"], t["lit"] if mode == "dark" else None))
    o.append(landmarks(t, mode))
    o.append(rooftops(22, 26, 56, t["mid"], t["lit"] if mode == "dark" else None))
    o.append(f'<g class="pulse">{R(SX, GROUND - 120, SW, 120, "url(#hz)")}</g>')

    # the sky follows the score
    if lv == 3:
        o.append(firework(150, 96, t["hero"], t["hero_hi"], 0))
        o.append(firework(214, 76, t["warn"], t["white"] if mode == "dark" else t["hero_hi"], 1.4))
        o.append(firework(404, 104, t["hero_hi"] if mode == "dark" else t["hero_lo"], t["hero"], 2.7))
    elif lv <= 1:
        o.append(storm(t, raining=lv == 0))

    # the street
    o.append(R(SX, GROUND, SW, 24, t["ground"]))
    o.append(R(SX, GROUND, SW, 24, "url(#cob)", ' opacity=".5"'))
    o.append(R(SX, GROUND, SW, 2, t["ground_hi"]))

    # houses: one per day
    last7 = stats["last7"]
    top_n = max([n for _, n in last7] + [1])
    held = []
    for i, (day, n) in enumerate(last7):
        x = HOUSE_X0 + i * (HOUSE_W + HOUSE_GAP)
        is_today = i == len(last7) - 1
        if is_today and stats["today_open"]:
            state, hgt = "open", 40
        elif n > 0:
            state, hgt = "hero", round(44 + 34 * math.log1p(n) / math.log1p(top_n))
            held.append(R(x, GROUND - hgt, HOUSE_W, hgt, "#fff"))
        else:
            state, hgt = "bug", 34
        o.append(house(i, day, n, x, t, state, hgt))
        wd = "TODAY" if is_today else "MTWTFSS"[dt.date.fromisoformat(day).weekday()]
        o.append(f'<text class="{"b" if is_today else "m"}" x="{x + HOUSE_W / 2}" y="{GROUND + 16}" '
                 f'font-size="10" text-anchor="middle">{wd}</text>')
    if held:                                               # lamplight glints across the houses he holds
        o.append(f'<clipPath id="tw">{"".join(held)}</clipPath><g clip-path="url(#tw)"><g transform="skewX(-20)">'
                 f'<rect class="sheen" x="190" y="{GROUND - 100}" width="14" height="104" fill="#fff" '
                 f'opacity="{".14" if mode == "dark" else ".35"}"/></g></g>')
    o.append(gas_lamp(128, t))
    o.append(gas_lamp(425, t))
    o.append(fog(t, mode, lv))

    # the detective
    hx, hy = 34, GROUND - len(HOLMES) * PX
    rows = holmes_rows(hero_mood)
    o.append(f'<ellipse cx="{hx + 40}" cy="{GROUND + 1}" rx="28" ry="3" fill="{t["outline"]}" opacity=".3" shape-rendering="auto"/>')
    o.append(f'<g class="{"hit" if bug_shoots else ""}"{delay(bug_wait)}><g class="bob">')
    o.append(sprite(rows, dict(h_pal, q=t["hero_lo"]), PX, hx, hy))
    o.append(f'<g class="gas">{sprite(rows, h_pal, PX, hx, hy, only="q")}</g>')           # the pipe glows
    if bug_shoots:
        o.append(f'<g class="wf"{delay(bug_wait)}>{silhouette(rows, t["white"], PX, hx, hy)}</g>')
    o.append('</g></g>')
    for k in range(2):                                     # pipe smoke
        o.append(f'<rect class="smk"{delay(k * 1.8)} x="{hx + 5}" y="{hy + 26}" width="5" height="5" fill="{t["puff"]}"/>')
    if hero_mood == "happy":                               # a glint on the magnifying glass
        sx, sy = hx + 86, hy + 44
        o.append(f'<path class="ant"{delay(.3)} fill="{t["white"] if mode == "dark" else t["hero_hi"]}" '
                 f'd="M{sx} {sy - 5}h2v4h4v2h-4v4h-2v-4h-4v-2h4z"/>')
    elif hero_mood == "worried":                           # a drop of sweat
        o.append(f'<rect class="sweat" x="{hx + 62}" y="{hy + 26}" width="3" height="5" fill="{t["lens"]}"/>')
    o.append(f'<text class="m b" x="{hx + 40}" y="{GROUND + 16}" font-size="10" text-anchor="middle">{esc(HERO_NAME)}</text>')

    # the Professor on his doorstep
    step = 10
    bx, by = 441, GROUND - step - len(MORIARTY) * PX
    mrows = moriarty_rows(villain_mood)
    o.append(R(436, GROUND - step, 96, step, t["lair"]) + R(434, GROUND - step, 100, 3, t["lair_roof"]))
    o.append(f'<path d="M532 {GROUND - step}l-16 -16M532 {GROUND - step}v-20M532 {GROUND - step - 7}q-6 0 -7 7M532 {GROUND - step - 14}q-12 1 -14 14" '
             f'stroke="{t["web"]}" stroke-width="1" fill="none" opacity=".5" shape-rendering="auto"/>')
    o.append(f'<g class="{"hit" if hero_shoots else ""}"><g class="swy">')
    o.append(sprite(mrows, m_pal, PX, bx, by))
    if villain_mood == "grin":
        o.append(f'<g class="tw">{sprite(mrows, dict(m_pal, r=t["bug_hi"]), PX, bx, by, only="r")}</g>')
    if hero_shoots:
        o.append(f'<g class="wf">{silhouette(mrows, t["white"], PX, bx, by)}</g>')
    o.append('</g></g>')
    if villain_mood == "sulk":                             # fuming
        for px_, wait in ((bx + 10, 0), (bx + 62, 1.2)):
            o.append(f'<g class="puff"{delay(wait)} fill="{t["puff"]}"><rect x="{px_}" y="{by + 8}" width="8" height="4"/>'
                     f'<rect x="{px_ + 2}" y="{by + 4}" width="4" height="4"/></g>')
    elif villain_mood == "grin":                           # gloating
        o.append(f'<text class="b ha" x="{bx - 4}" y="{by + 30}" font-size="10" style="fill:{t["bug"]}">HEH</text>')
        o.append(f'<text class="b ha" x="{bx + 66}" y="{by + 14}" font-size="10" '
                 f'style="fill:{t["bug"]};animation-delay:.9s">HEH</text>')
    o.append(f'<text class="m b" x="484" y="{GROUND + 16}" font-size="10" text-anchor="middle">{esc(VILLAIN_NAME)}</text>')

    # deductions and schemes fly across the street, with a short trail and sparks where they land
    if hero_shoots:
        for k, (size, op) in enumerate(((8, 1), (6, .55), (4, .3))):
            o.append(f'<g class="shot sh"{delay(k * .05)} opacity="{op}"><rect x="{114 + (8 - size) / 2}" '
                     f'y="{248 + (8 - size) / 2}" width="{size}" height="{size}" fill="{t["hero"]}"/></g>')
        o.append(f'<g class="shot sh"><rect x="116" y="250" width="4" height="4" fill="{t["hero_hi"]}"/></g>')
        o.append(burst(460, 238, t["hero_hi"] if mode == "dark" else t["hero"], 0))
    if bug_shoots:
        for k, (size, op) in enumerate(((8, 1), (6, .55), (4, .3))):
            o.append(f'<g class="shot sb"{delay(bug_wait + k * .05)} opacity="{op}"><rect x="{448 + (8 - size) / 2}" '
                     f'y="{232 + (8 - size) / 2}" width="{size}" height="{size}" fill="{t["bug"]}"/></g>')
        o.append(f'<g class="shot sb"{delay(bug_wait)}><rect x="450" y="234" width="4" height="4" fill="{t["bug_hi"]}"/></g>')
        o.append(burst(116, 246, t["bug_hi"] if mode == "dark" else t["bug"], bug_wait))
    if mode == "dark":
        o.append(f'<rect class="scan" x="{SX}" y="{SY}" width="{SW}" height="50" fill="url(#sb)"/>')
    o.append('</g>')  # end scene clip

    # speech bubbles sit above the pixel layer so their text stays smooth
    o.append(bubble(26, 142, 164, 40, 70, HERO_LINES, t))
    o.append(bubble(368, 142, 164, 40, 476, villain_lines(stats), t))
    if mode == "dark":
        o.append(f'<rect x="{SX}" y="{SY}" width="{SW}" height="{SH}" rx="8" fill="url(#scan)"/>')
    o.append(f'<rect x="{SX}.5" y="{SY}.5" width="{SW - 1}" height="{SH - 1}" rx="8" fill="none" stroke="{t["line"]}"/>')

    # ---- report panel --------------------------------------------------
    xl, xr = PANEL_X + 14, PANEL_X + PANEL_W - 14
    o.append(f'<rect x="{PANEL_X}.5" y="{SY}.5" width="{PANEL_W - 1}" height="{SH - 1}" rx="8" fill="{t["panel"]}" stroke="{t["line"]}"/>')
    o.append(f'<text class="b sp" x="{xl}" y="77" font-size="11">{esc(words["panel"])}</text>')
    o.append(f'<circle class="ping" style="transform-origin:{xr - 37}px 73px" cx="{xr - 37}" cy="73" r="4" fill="{status_col}"/>')
    o.append(f'<circle cx="{xr - 37}" cy="73" r="4" fill="{status_col}"/>')
    o.append(f'<text class="m" x="{xr}" y="77" font-size="10" text-anchor="end">LIVE</text>')
    o.append(R(xl, 88, PANEL_W - 28, 1, t["line"]))
    o.append(f'<g class="row"{delay(.2)}><text class="m" x="{xl}" y="112" font-size="11">STATUS</text>'
             f'<text class="b pulse" x="{xr}" y="112" font-size="12.5" text-anchor="end" '
             f'style="fill:{status_col}">{esc(words["status"])}</text></g>')
    for i, (label, value) in enumerate(words["rows"]):
        y = 138 + i * 24
        extra = ""
        if "STREAK" in label:                              # longer streak, more flames
            flames = sum(stats["streak"] >= n for n in (3, 7, 14, 30))
            fpal = dict(f=t["flame"], y=t["flame_hi"])
            for k in range(flames):
                fx = xl + len(label) * 6.7 + 8 + k * 13
                extra += f'<g class="fk"{delay(k * .1)}>{sprite(FLAME, fpal, 2, round(fx), y - 11)}</g>'
        o.append(f'<g class="row"{delay(.3 + i * .1)}><text class="m" x="{xl}" y="{y}" font-size="11">{esc(label)}</text>'
                 f'{extra}<text class="b" x="{xr}" y="{y}" font-size="12" text-anchor="end">{esc(value)}</text></g>')

    # the last 30 days at a glance
    o.append(f'<g class="row"{delay(.7)}><text class="m" x="{xl}" y="242" font-size="11">LAST 30 DAYS</text>'
             f'<text class="b" x="{xr}" y="242" font-size="11" text-anchor="end">{esc(words["strip"])}</text></g>')
    last30 = stats["last30"]
    for i, (_, n) in enumerate(last30):
        x = xl + i * 8
        if i == len(last30) - 1 and stats["today_open"]:
            o.append(f'<rect class="pend" x="{x + .5}" y="250.5" width="5" height="7" fill="none" stroke="{t["warn"]}"/>')
        else:
            o.append(f'<rect class="seg"{delay(.9 + i * .03)} x="{x}" y="250" width="6" height="8" '
                     f'fill="{t["hero"] if n > 0 else t["bug"]}"/>')

    share = words["bar_share"]
    filled = max(1 if share > 0 else 0, round(share * 10))
    bar_col = t[words["bar_side"]]
    o.append(f'<g class="row"{delay(.8)}><text class="m" x="{xl}" y="284" font-size="11">{esc(words["bar"])}</text>'
             f'<text class="b" x="{xr}" y="284" font-size="11" text-anchor="end">{round(share * 100)}%</text></g>')
    lit = []
    for i in range(10):
        on = i < filled
        anim = f'class="seg"{delay(1.2 + i * .08)} ' if on else ""
        seg = f'x="{xl + i * 24}" y="292" width="20" height="14"'
        o.append(f'<rect {anim}{seg} fill="{bar_col if on else t["line"]}"/>')
        if on:
            lit.append(f"<rect {seg}/>")
    if lit:
        o.append(f'<clipPath id="bs">{"".join(lit)}</clipPath><g clip-path="url(#bs)">'
                 f'<rect class="shine" x="{xl - 40}" y="290" width="22" height="18" fill="#fff" opacity=".4"/></g>')

    # ---- bottom strip --------------------------------------------------
    chip_w = len(words["chip"]) * 7.4 + 16
    o.append(f'<rect x="16" y="336" width="{chip_w:.0f}" height="20" rx="3" fill="{t["text"]}"/>')
    o.append(f'<text class="b sp" x="{16 + chip_w / 2:.1f}" y="350" font-size="10.5" text-anchor="middle" '
             f'style="fill:{t["bg"]}">{esc(words["chip"])}</text>')
    o.append(typed(words["report"], round(16 + chip_w + 12), 351, 12.5, 1.0))
    lx = 16
    swatches = [("fill", t["hero"]), ("fill", t["bug"]), ("open", t["warn"])]
    for (kind, col), label in zip(swatches, words["legend"]):
        if kind == "fill":
            o.append(f'<rect x="{lx}" y="369" width="10" height="10" fill="{col}"/>')
        else:
            o.append(f'<rect x="{lx + 1}" y="370" width="8" height="8" fill="none" stroke="{col}" '
                     f'stroke-width="2" stroke-dasharray="2 2"/>')
        o.append(f'<text class="m" x="{lx + 16}" y="378" font-size="11">{esc(label)}</text>')
        lx += 16 + len(label) * 6.62 + 26
    o.append(f'<text class="m" x="16" y="402" font-size="11" font-style="italic">{esc(words["hint"])}</text>')
    o.append(f'<text class="m" x="{W - 18}" y="402" font-size="10" text-anchor="end">rebuilt every 6h by a GitHub Action</text>')
    o.append("</svg>")
    return "".join(o)


def footer(mode):
    """A thin strip for the bottom of the README. Nothing in it depends on data."""
    t = THEMES[mode]
    w, h, base = 840, 64, 46
    rnd = random.Random(3)
    spider_pal = dict(o=t["outline"] if mode == "light" else t["bug_lo"], b=t["bug"], p=t["outline"])
    holmes_pal = dict(c=t["tweed"], C=t["tweed_lo"], o=t["outline"] if mode == "light" else t["tweed_lo"],
                      k=t["skin"], e=t["outline"], t=t["cape"], T=t["cape_hi"], b=t["boot"] if mode == "light" else t["cape_lo"])
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" '
         f'aria-label="Baker Street rooftops. Come back tomorrow, the street changes every day.">',
         f'<style>text{{font-family:{FONT};fill:{t["mute"]}}}'
         '.run{animation:run 22s linear infinite}.a{animation:a .4s steps(1) infinite}'
         '.c{animation:a .3s steps(1) infinite .15s}.w{animation:w 3s steps(1) infinite}'
         '@keyframes run{from{transform:translateX(900px)}to{transform:translateX(-120px)}}'
         '@keyframes a{0%,49%{transform:translateY(0)}50%,100%{transform:translateY(-2px)}}'
         '@keyframes w{0%,49%{opacity:1}50%,100%{opacity:.25}}'
         '@media (prefers-reduced-motion:reduce){*{animation:none!important}}</style>',
         '<g shape-rendering="crispEdges">']
    x = 0
    while x < w:
        bw = rnd.choice([18, 24, 30, 36])
        bh = rnd.randint(10, 30)
        o.append(R(x, base - bh, bw, bh, t["mid"] if mode == "light" else t["house"]))
        if rnd.random() < 0.6:
            o.append(R(x + rnd.choice([3, bw - 8]), base - bh - 6, 5, 6, t["mid"] if mode == "light" else t["house"]))
        for wy in range(base - bh + 5, base - 6, 9):
            for wx in range(x + 4, x + bw - 6, 9):
                if rnd.random() < 0.5:
                    cls = ' class="w"' if rnd.random() < 0.2 else ""
                    o.append(f'<rect{cls}{delay(rnd.random() * 3)} x="{wx}" y="{wy}" width="3" height="4" fill="{t["lit"] if mode == "dark" else t["hero"]}"/>')
        x += bw + rnd.choice([0, 0, 4])
    o.append(R(0, base, w, 2, t["ground_hi"]))
    # the detective chases one of the Professor's agents along the street, for ever
    o.append(f'<g class="run"><g class="a">{sprite(SPIDER, spider_pal, 3, 0, base - 18)}</g>'
             f'<g class="c">{sprite(MINI_HOLMES, holmes_pal, 3, 62, base - 21)}</g></g>')
    o.append("</g>")
    o.append(f'<text x="{w / 2}" y="60" font-size="10.5" text-anchor="middle">'
             'come back tomorrow. the street changes every day.</text></svg>')
    return "".join(o)


# --------------------------------------------------------------------------
# README line (plain text so the numbers are readable without the image)
# --------------------------------------------------------------------------
def readme_line(stats):
    status = copy(stats, "light")["status"].lower()
    return (f'<p align="center"><sub><b>Today at Baker Street:</b> {status} · '
            f'{plural(stats["week"], "contribution")} this week · '
            f'{stats["streak"]}-day streak · houses held {stats["hero_days"]}/{stats["decided"]}'
            f'<br>Rebuilt every 6 hours from my real GitHub activity. '
            f'Light mode tells my side. Dark mode tells Moriarty&#39;s.</sub></p>')


def update_readme(stats):
    if not os.path.exists(README):
        return False
    text = open(README, encoding="utf-8").read()
    block = f"<!--DUEL:START-->\n{readme_line(stats)}\n<!--DUEL:END-->"
    new, n = re.subn(r"<!--DUEL:START-->.*?<!--DUEL:END-->", lambda _: block, text, flags=re.S)
    if n and new != text:
        open(README, "w", encoding="utf-8").write(new)
    return bool(n)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--demo", choices=["winning", "even", "losing"], help="use made-up data")
    ap.add_argument("--data", help="read contribution days from a JSON file")
    ap.add_argument("--out", default=ASSETS, help="folder for the SVG files")
    ap.add_argument("--no-readme", action="store_true", help="leave README.md alone")
    args = ap.parse_args()

    if args.demo:
        cal = demo_calendar(args.demo)
    elif args.data:
        cal = json.load(open(args.data, encoding="utf-8"))
    else:
        token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
        if not token:
            sys.exit("GITHUB_TOKEN is not set. Use --demo winning to preview without one.")
        cal = fetch_calendar(LOGIN, token)

    stats = compute(cal)
    os.makedirs(args.out, exist_ok=True)
    for mode in ("dark", "light"):
        for name, svg in ((f"duel-{mode}.svg", card(stats, mode)), (f"footer-{mode}.svg", footer(mode))):
            with open(os.path.join(args.out, name), "w", encoding="utf-8") as fh:
                fh.write(svg + "\n")
    if not args.no_readme and not args.demo:
        update_readme(stats)
    print(f"{LOGIN}: {stats['week']} this week, streak {stats['streak']}, best {stats['best']}, "
          f"houses {stats['hero_days']}/{stats['decided']}, total {stats['total']}")


if __name__ == "__main__":
    main()
