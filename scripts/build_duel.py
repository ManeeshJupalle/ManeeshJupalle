#!/usr/bin/env python3
"""
The Daily Duel: builds the animated profile cards from real GitHub activity.

Repo City has seven towers, one for each of the last seven days.
  * a day with contributions -> the builder holds that tower (taller = more)
  * a day with none          -> King Bug takes it
Light mode is narrated by the builder, dark mode by King Bug.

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
HERO_NAME = "MANEESH"
VILLAIN_NAME = "KING BUG"
# What the builder says, one line at a time (22 characters max per line).
HERO_LINES = ["hi, i'm maneesh", "i build ai tools", "open to swe/ml roles"]

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSETS = os.path.join(ROOT, "assets")
README = os.path.join(ROOT, "README.md")

FONT = 'ui-monospace,SFMono-Regular,"SF Mono",Menlo,Consolas,"Liberation Mono",monospace'
W, H = 840, 388
GROUND = 268          # y of the street
TOWER_W, TOWER_GAP, TOWER_X0 = 32, 6, 148
PX = 5                # size of one sprite pixel

THEMES = {
    "dark": dict(
        bg="#0a0c1c", border="#2a2e63", sky_top="#0a0c1c", sky_bot="#1b1d57",
        text="#e8eaff", mute="#9097cc", panel="#0f1130", line="#262a5c",
        ground="#141840", ground_hi="#2b3075",
        hero="#22d3ee", hero_hi="#cffafe", hero_lo="#0e7490",
        bug="#e879f9", bug_hi="#fae8ff", bug_lo="#a21caf",
        crown="#fbbf24", crown_lo="#d97706", jewel="#22d3ee",
        outline="#05061a", visor="#0c1030", metal="#cbd5e1", white="#ffffff",
        tower_hero="#1c2260", tower_hero_cap="#2c3590",
        tower_bug="#3a1552", tower_bug_cap="#5b1f80",
        warn="#fbbf24", bubble="#f8f9ff", bubble_text="#0a0c1c", star="#c7d2fe",
    ),
    "light": dict(
        bg="#fbfcff", border="#cfd6ee", sky_top="#dff1ff", sky_bot="#f6f1ff",
        text="#141a3c", mute="#56608f", panel="#ffffff", line="#d5dbf0",
        ground="#dde4f7", ground_hi="#bcc6e6",
        hero="#0891b2", hero_hi="#67e8f9", hero_lo="#155e75",
        bug="#c026d3", bug_hi="#f0abfc", bug_lo="#86198f",
        crown="#f59e0b", crown_lo="#b45309", jewel="#0891b2",
        outline="#141a3c", visor="#1b2553", metal="#94a3b8", white="#ffffff",
        tower_hero="#c3cff2", tower_hero_cap="#9fb0e6",
        tower_bug="#eccbf5", tower_bug_cap="#d59be6",
        warn="#b45309", bubble="#ffffff", bubble_text="#141a3c", star="#ffffff",
    ),
}

# --------------------------------------------------------------------------
# Pixel art (original characters). One character per pixel, '.' is empty.
# --------------------------------------------------------------------------
HERO = [
    "........a........",
    "........o........",
    "...ooooooooooo...",
    "..oHHhhhhhhhhho..",
    "..ohvvvvvvvvvho..",
    ".mohveevvveevhom.",
    ".mohveevvveevhom.",
    "..ohvvvvvvvvvho..",
    "..ohhhhhhhhhsso..",
    "...ooooooooooo...",
    "......osssso..m.m",
    "...oooooooooo.mmm",
    ".ooohHhhhhhsooom.",
    "ohhohHhaahhsohhm.",
    "ohhohhhaahssohhm.",
    ".ooohhhhhsssooo..",
    "...oooooooooo....",
    "....oso..oso.....",
    "...oooo..oooo....",
]
HERO_EYES = "e"

BUG_BODY = [
    ".....c...c...c.....",
    ".....cc.ccc.cc.....",
    ".....ccccccccc.....",
    ".....CcjcjcjcC.....",
    "....ooooooooooo....",
    "...oBBbbbbbbbbdo...",
    "..oBooobbbbboooddo.",
    "..obwwobbbbbowwdo..",
    "..obwpwbbbbbwpwdo..",
    "..obbbbbbbbbbbbdo..",
    "..obboooooooooddo..",
    "..obbbfobbbofbddo..",
    "...obbbbbbbbdddo...",
    "....ooooooooooo....",
]
BUG_LEGS_A = [
    "...................",
    "...................",
    "...................",
    "...................",
    "...................",
    "...................",
    "l.................l",
    ".l...............l.",
    "...................",
    "ll...............ll",
    "...................",
    ".l...............l.",
    "l.................l",
    "...................",
]
BUG_LEGS_B = [
    "...................",
    "...................",
    "...................",
    "...................",
    "...................",
    "...................",
    "...................",
    "ll...............ll",
    "...................",
    ".l...............l.",
    "l.................l",
    ".l...............l.",
    ".l...............l.",
    "...................",
]
MINI_BUG = [
    ".o.....o.",
    "..ooooo..",
    ".obbbbbo.",
    "obpbbbpbo",
    ".obbbbbo.",
    "o.o.o.o.o",
]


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


def esc(s):
    return html.escape(str(s), quote=True)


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
    today_n = counts[-1]
    last7 = days[-7:]
    today_open = today_n == 0                      # today can still be won
    decided = last7[:-1] if today_open else last7
    hero_days = sum(1 for _, n in decided if n > 0)
    bug_days = len(decided) - hero_days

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

    return dict(
        today=dt.date.fromisoformat(days[-1][0]), last7=last7, today_open=today_open,
        hero_days=hero_days, bug_days=bug_days, decided=len(decided),
        ratio=hero_days / len(decided) if decided else 0.5,
        week=sum(n for _, n in last7), streak=streak, best=best,
        total=int(cal.get("total") or sum(counts)), yesterday=counts[-2],
    )


# --------------------------------------------------------------------------
# Words. Light mode is the builder talking, dark mode is King Bug.
# --------------------------------------------------------------------------
def level(ratio):
    return 3 if ratio >= 0.85 else 2 if ratio >= 0.5 else 1 if ratio >= 0.2 else 0


def plural(n, word):
    return f"{n:,} {word}" + ("" if n == 1 else "s")


def copy(stats, mode):
    lv = level(stats["ratio"])
    pick = random.Random(stats["today"].toordinal())
    y, streak = stats["yesterday"], stats["streak"]
    held = f"{stats['hero_days']} / {stats['decided']}"
    lost = f"{stats['bug_days']} / {stats['decided']}"
    if mode == "light":
        report = pick.choice([
            f"Yesterday: {plural(y, 'contribution')} shipped. King Bug went back to the backlog.",
            f"Yesterday: {plural(y, 'contribution')} landed. That tower is staying mine.",
            f"Yesterday: {plural(y, 'contribution')}. King Bug has filed a formal complaint.",
        ] if y > 0 else [
            "Yesterday: nothing shipped. King Bug took a tower.",
            "Yesterday: a quiet day. King Bug repainted a tower magenta.",
        ])
        return dict(
            title="REPO CITY", panel="FIELD REPORT", chip="DISPATCH", report=report,
            status=["CITY OVERRUN", "UNDER SIEGE", "HOLDING THE LINE", "CITY SECURE"][lv],
            rows=[("THIS WEEK", plural(stats["week"], "contribution")),
                  ("STREAK", plural(streak, "day")),
                  ("BEST RUN", plural(stats["best"], "day")),
                  ("LAST 365", f"{stats['total']:,}"),
                  ("TOWERS HELD", held)],
            bar="CITY POWER", bar_share=stats["ratio"], bar_side="hero",
            legend=["tower held: I shipped that day (taller = more)",
                    "tower lost: a zero-commit day", "today, still open"],
            hint="psst: switch GitHub to dark mode and King Bug tells it his way.",
        )
    report = pick.choice([
        f"Yesterday he shipped {plural(y, 'contribution')}. My null pointers were... refactored.",
        f"Yesterday: {plural(y, 'contribution')}. I lost another tower. This is fine.",
        f"Yesterday he shipped {plural(y, 'contribution')}. I am filing that under 'rude'.",
    ] if y > 0 else [
        "Yesterday: silence. One more tower wears my colours.",
        "Yesterday he rested. I did not.",
    ])
    return dict(
        title="KING BUG'S WAR ROOM", panel="INVASION LOG", chip="DECREE", report=report,
        status=["THE CITY IS MINE", "GAINING GROUND", "STALEMATE", "INVASION FAILING"][lv],
        rows=[("HIS OUTPUT", plural(stats["week"], "contribution")),
              ("HIS STREAK", plural(streak, "day")),
              ("HIS BEST", plural(stats["best"], "day")),
              ("LAST 365", f"{stats['total']:,}"),
              ("MY TOWERS", lost)],
        bar="MY POWER", bar_share=1 - stats["ratio"], bar_side="bug",
        legend=["his tower: he shipped that day (taller = more)",
                "my tower: he skipped a day", "today, still open"],
        hint="psst: switch GitHub to light mode for the builder's side of the story.",
    )


def bug_lines(stats):
    lv = level(stats["ratio"])
    if lv == 3:
        return [f"curses. {stats['streak']}-day streak", "my bugs got patched", "i'll be back"]
    if lv == 2:
        return ["one tower at a time", "skip a day. i dare you", "nice streak. shame."]
    if lv == 1:
        return ["the towers are falling", "skip a day. i dare you", "soon. very soon."]
    return ["the city is mine", "no commits? delightful", "mwahaha"]


# --------------------------------------------------------------------------
# Drawing
# --------------------------------------------------------------------------
CSS = Template("""
text{font-family:$font;fill:$text}
.m{fill:$mute}.b{font-weight:700}.sp{letter-spacing:1.5px}
.bob{animation:bob 1.2s steps(1) infinite}
.bob2{animation:bob 1.6s steps(1) infinite .4s}
.blink{animation:blink 4.2s steps(1) infinite}
.ant{animation:onoff 1s steps(1) infinite}
.la{animation:onoff .5s steps(1) infinite}
.lb{opacity:0;animation:offon .5s steps(1) infinite}
.tw{animation:tw 3s ease-in-out infinite}
.fl{animation:flag .9s steps(1) infinite}
.wn{animation:onoff 2.6s steps(1) infinite}
.pend{animation:onoff 1.4s steps(1) infinite}
.live{animation:onoff 1.6s steps(1) infinite}
.cl{animation:drift 60s linear infinite}
.l1{animation:l1 9s infinite}.l2{opacity:0;animation:l2 9s infinite}.l3{opacity:0;animation:l3 9s infinite}
.seg{animation:seg .5s steps(1) backwards}
.shot{opacity:0}
.sh{animation:shoth 4s linear infinite}
.sb{animation:shotb 4s linear infinite $bugdelay}
.hith{animation:hit 4s linear infinite $bugdelay}
.hitb{animation:hit 4s linear infinite}
@keyframes bob{0%,49%{transform:translateY(0)}50%,100%{transform:translateY(-3px)}}
@keyframes blink{0%,93%{opacity:1}94%,100%{opacity:0}}
@keyframes onoff{0%,49%{opacity:1}50%,100%{opacity:.15}}
@keyframes offon{0%,49%{opacity:0}50%,100%{opacity:1}}
@keyframes tw{0%,100%{opacity:.9}50%{opacity:.2}}
@keyframes flag{0%,49%{transform:translateY(0)}50%,100%{transform:translateY(2px)}}
@keyframes drift{from{transform:translateX(-90px)}to{transform:translateX(560px)}}
@keyframes l1{0%,30%{opacity:1}33.3%,96.6%{opacity:0}100%{opacity:1}}
@keyframes l2{0%,30%{opacity:0}33.3%,63.3%{opacity:1}66.6%,100%{opacity:0}}
@keyframes l3{0%,63.3%{opacity:0}66.6%,96.6%{opacity:1}100%{opacity:0}}
@keyframes seg{from{opacity:.12}to{opacity:1}}
@keyframes shoth{0%{transform:translate(0,0);opacity:0}2%{opacity:1}9%{transform:translate(82px,-60px)}18%{transform:translate(166px,-82px)}27%{transform:translate(250px,-60px)}34%{transform:translate(326px,-14px);opacity:1}36%,100%{transform:translate(334px,-10px);opacity:0}}
@keyframes shotb{0%{transform:translate(0,0);opacity:0}2%{opacity:1}9%{transform:translate(-82px,-56px)}18%{transform:translate(-166px,-78px)}27%{transform:translate(-250px,-56px)}34%{transform:translate(-326px,-6px);opacity:1}36%,100%{transform:translate(-334px,-2px);opacity:0}}
@keyframes hit{0%,34%{transform:translateX(0)}36%{transform:translateX(4px)}38%{transform:translateX(-3px)}40%{transform:translateX(2px)}42%,100%{transform:translateX(0)}}
@media (prefers-reduced-motion:reduce){*{animation:none!important}}
""")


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


def tower(index, day, n, x, t, state, height):
    """One day of the week as a building. state: hero | bug | open."""
    top = GROUND - height
    mid = x + TOWER_W / 2
    rnd = random.Random(f"{day}-{index}")
    out = []
    if state == "open":
        out.append(f'<rect class="pend" x="{x + 1}" y="{top + 1}" width="{TOWER_W - 2}" '
                   f'height="{height - 1}" fill="none" stroke="{t["warn"]}" stroke-width="2" '
                   f'stroke-dasharray="4 4"/>')
        out.append(f'<text class="b pend" x="{mid}" y="{top - 8}" font-size="12" '
                   f'text-anchor="middle" style="fill:{t["warn"]}">?</text>')
        return "".join(out)

    side = "hero" if state == "hero" else "bug"
    body, cap, glow = t[f"tower_{side}"], t[f"tower_{side}_cap"], t[side]
    if state == "hero":
        out.append(f'<rect x="{x}" y="{top}" width="{TOWER_W}" height="{height}" fill="{body}"/>')
        out.append(f'<rect x="{x - 2}" y="{top}" width="{TOWER_W + 4}" height="4" fill="{cap}"/>')
    else:  # a chewed-up ruin: three uneven columns
        for dx, w, cut in ((0, 12, 0), (12, 10, 8), (22, 10, 3)):
            out.append(f'<rect x="{x + dx}" y="{top + cut}" width="{w}" height="{height - cut}" fill="{body}"/>')
            out.append(f'<rect x="{x + dx}" y="{top + cut}" width="{w}" height="3" fill="{cap}"/>')
    # windows: 3 columns, lit ones glow in the owner's colour
    rows = max(0, (height - 18) // 10)
    for r in range(rows):
        for c in range(3):
            lit = rnd.random() < (0.72 if state == "hero" else 0.4)
            cls = ' class="wn"' if lit and rnd.random() < 0.18 else ""
            style = "" if not cls else f' style="animation-delay:{rnd.random() * 2:.1f}s"'
            dim = "" if lit else ' opacity=".6"'
            out.append(f'<rect{cls}{style} x="{x + 5 + c * 9}" y="{top + 12 + r * 10}" width="4" height="4" '
                       f'fill="{glow if lit else cap}"{dim}/>')
    # flag
    fx, fy = x + 4, top - (12 if state == "hero" else 4)
    out.append(f'<rect x="{fx}" y="{fy}" width="2" height="12" fill="{t["mute"]}"/>')
    out.append(f'<rect class="fl" style="animation-delay:{index * .13:.2f}s" x="{fx + 2}" y="{fy}" '
               f'width="9" height="6" fill="{glow}"/>')
    out.append(f'<text class="b" x="{mid + 3}" y="{fy - 6}" font-size="11" text-anchor="middle" '
               f'style="fill:{glow}">{n}</text>')
    return "".join(out)


def card(stats, mode):
    t = THEMES[mode]
    words = copy(stats, mode)
    lv = level(stats["ratio"])
    hero_shoots = stats["ratio"] >= 0.45
    bug_shoots = stats["ratio"] <= 0.55
    css = CSS.substitute(font=FONT, text=t["text"], mute=t["mute"],
                         bugdelay="2s" if hero_shoots and bug_shoots else "0s")
    hero_pal = dict(o=t["outline"], h=t["hero"], H=t["hero_hi"], s=t["hero_lo"], v=t["visor"],
                    e=t["hero_hi"], a=t["warn"], m=t["metal"])
    bug_pal = dict(o=t["outline"], b=t["bug"], B=t["bug_hi"], d=t["bug_lo"], w=t["white"],
                   p=t["outline"], f=t["white"], c=t["crown"], C=t["crown_lo"], j=t["jewel"],
                   l=t["bug_lo"] if mode == "dark" else t["outline"])
    date_txt = stats["today"].strftime("%b %d, %Y").replace(" 0", " ")
    status_col = [t["bug"], t["bug"], t["warn"], t["hero"]][lv]

    o = []
    o.append(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" '
             f'role="img" aria-labelledby="dt dd">')
    o.append(f'<title id="dt">The Daily Duel: {esc(HERO_NAME.title())} vs {esc(VILLAIN_NAME.title())}</title>')
    o.append(f'<desc id="dd">Pixel-art card built from real GitHub activity. Status: {esc(words["status"].lower())}. '
             f'{plural(stats["week"], "contribution")} in the last 7 days, a {stats["streak"]}-day streak, '
             f'{stats["total"]:,} contributions in the last year. Updated {date_txt}.</desc>')
    o.append(f"<style>{css}</style>")
    o.append(f'<defs><linearGradient id="sky" x1="0" y1="0" x2="0" y2="1">'
             f'<stop offset="0" stop-color="{t["sky_top"]}"/><stop offset="1" stop-color="{t["sky_bot"]}"/>'
             f'</linearGradient><clipPath id="sc"><rect x="16" y="52" width="524" height="240" rx="8"/></clipPath>'
             f'<pattern id="scan" width="4" height="4" patternUnits="userSpaceOnUse">'
             f'<rect width="4" height="1" fill="{t["text"]}" opacity=".035"/></pattern></defs>')
    o.append(f'<rect x=".5" y=".5" width="{W - 1}" height="{H - 1}" rx="12" fill="{t["bg"]}" stroke="{t["border"]}"/>')

    # header
    o.append(f'<rect class="live" x="18" y="22" width="8" height="8" fill="{t["hero"] if mode == "light" else t["bug"]}"/>')
    o.append(f'<text class="b sp" x="34" y="31" font-size="13">{esc(words["title"])}'
             f'<tspan class="m" font-weight="400" dx="10">// THE DAILY DUEL</tspan></text>')
    o.append(f'<text class="m" x="{W - 18}" y="31" font-size="11" text-anchor="end">'
             f'@{esc(LOGIN)} · live from GitHub · {date_txt}</text>')

    # ---- scene ---------------------------------------------------------
    o.append('<g clip-path="url(#sc)" shape-rendering="crispEdges">')
    o.append('<rect x="16" y="52" width="524" height="240" fill="url(#sky)"/>')
    rnd = random.Random(11)
    if mode == "dark":
        for _ in range(26):
            s = rnd.choice([2, 2, 3])
            o.append(f'<rect class="tw" style="animation-delay:{rnd.random() * 3:.1f}s" x="{rnd.randint(22, 530)}" '
                     f'y="{rnd.randint(58, 200)}" width="{s}" height="{s}" fill="{t["star"]}"/>')
    else:
        for cx, cy, d in ((60, 150, 0), (300, 66, -24), (430, 140, -41)):
            o.append(f'<g class="cl" style="animation-delay:{d}s" fill="{t["star"]}">'
                     f'<rect x="{cx - 60}" y="{cy}" width="54" height="8"/>'
                     f'<rect x="{cx - 50}" y="{cy - 8}" width="30" height="8"/>'
                     f'<rect x="{cx - 66}" y="{cy + 8}" width="66" height="6"/></g>')
    # street
    o.append(f'<rect x="16" y="{GROUND}" width="524" height="24" fill="{t["ground"]}"/>')
    o.append(f'<rect x="16" y="{GROUND}" width="524" height="2" fill="{t["ground_hi"]}"/>')

    # towers: one per day
    last7 = stats["last7"]
    top_n = max([n for _, n in last7] + [1])
    for i, (day, n) in enumerate(last7):
        x = TOWER_X0 + i * (TOWER_W + TOWER_GAP)
        is_today = i == len(last7) - 1
        if is_today and stats["today_open"]:
            state, hgt = "open", 40
        elif n > 0:
            state, hgt = "hero", round(40 + 52 * math.log1p(n) / math.log1p(top_n))
        else:
            state, hgt = "bug", 30
        o.append(tower(i, day, n, x, t, state, hgt))
        wd = "MTWTFSS"[dt.date.fromisoformat(day).weekday()]
        o.append(f'<text class="{"b" if is_today else "m"}" x="{x + TOWER_W / 2}" y="{GROUND + 16}" '
                 f'font-size="10" text-anchor="middle">{wd}</text>')
        if is_today:
            o.append(f'<rect x="{x + 8}" y="{GROUND + 19}" width="{TOWER_W - 16}" height="2" fill="{t["text"]}"/>')

    # the builder
    hx, hy = 34, GROUND - len(HERO) * PX
    o.append(f'<g class="{"hith" if bug_shoots else ""}"><g class="bob">')
    o.append(sprite(HERO, dict(hero_pal, e=t["visor"], a=t["outline"]), PX, hx, hy))
    o.append(f'<g class="blink">{sprite(HERO, hero_pal, PX, hx, hy, only=HERO_EYES)}</g>')
    o.append(f'<g class="ant">{sprite(HERO, hero_pal, PX, hx, hy, only="a")}</g>')
    o.append('</g></g>')
    o.append(f'<text class="m b" x="{hx + 40}" y="{GROUND + 16}" font-size="10" text-anchor="middle">{esc(HERO_NAME)}</text>')

    # King Bug on his throne tower
    bx, by = 436, 232 - len(BUG_BODY) * PX
    o.append(f'<rect x="442" y="232" width="82" height="{GROUND - 232}" fill="{t["tower_bug"]}"/>')
    o.append(f'<rect x="438" y="232" width="90" height="5" fill="{t["tower_bug_cap"]}"/>')
    for c in range(6):
        o.append(f'<rect x="{450 + c * 12}" y="246" width="5" height="8" fill="{t["bug"]}" opacity="{.9 if c % 2 else .45}"/>')
    o.append(f'<g class="{"hitb" if hero_shoots else ""}"><g class="bob2">')
    o.append(f'<g class="la">{sprite(BUG_LEGS_A, bug_pal, PX, bx, by)}</g>')
    o.append(f'<g class="lb">{sprite(BUG_LEGS_B, bug_pal, PX, bx, by)}</g>')
    o.append(sprite(BUG_BODY, bug_pal, PX, bx, by))
    o.append('</g></g>')
    o.append(f'<text class="m b" x="483" y="{GROUND + 16}" font-size="10" text-anchor="middle">{esc(VILLAIN_NAME)}</text>')

    # things being thrown
    if hero_shoots:
        o.append(f'<g class="shot sh"><rect x="112" y="200" width="8" height="8" fill="{t["hero"]}"/>'
                 f'<rect x="114" y="202" width="4" height="4" fill="{t["hero_hi"]}"/></g>')
    if bug_shoots:
        o.append(f'<g class="shot sb"><rect x="440" y="196" width="8" height="8" fill="{t["bug"]}"/>'
                 f'<rect x="442" y="198" width="4" height="4" fill="{t["bug_hi"]}"/></g>')
    o.append('</g>')  # end scene clip

    # speech bubbles sit above the pixel layer so their text stays smooth
    o.append(bubble(26, 86, 164, 40, 70, HERO_LINES, t))
    o.append(bubble(368, 86, 164, 40, 476, bug_lines(stats), t))
    if mode == "dark":
        o.append('<rect x="16" y="52" width="524" height="240" rx="8" fill="url(#scan)"/>')
    o.append(f'<rect x="16.5" y="52.5" width="523" height="239" rx="8" fill="none" stroke="{t["line"]}"/>')

    # ---- report panel --------------------------------------------------
    px0, pw = 556, 268
    o.append(f'<rect x="{px0}.5" y="52.5" width="{pw - 1}" height="239" rx="8" fill="{t["panel"]}" stroke="{t["line"]}"/>')
    o.append(f'<text class="b sp" x="{px0 + 16}" y="77" font-size="11">{esc(words["panel"])}</text>')
    o.append(f'<rect class="live" x="{px0 + pw - 54}" y="69" width="7" height="7" fill="{status_col}"/>')
    o.append(f'<text class="m" x="{px0 + pw - 16}" y="77" font-size="10" text-anchor="end">LIVE</text>')
    o.append(f'<rect x="{px0 + 16}" y="88" width="{pw - 32}" height="1" fill="{t["line"]}"/>')
    o.append(f'<text class="m" x="{px0 + 16}" y="110" font-size="11">STATUS</text>')
    o.append(f'<text class="b" x="{px0 + pw - 16}" y="110" font-size="12" text-anchor="end" '
             f'style="fill:{status_col}">{esc(words["status"])}</text>')
    for i, (label, value) in enumerate(words["rows"]):
        y = 134 + i * 22
        o.append(f'<text class="m" x="{px0 + 16}" y="{y}" font-size="11">{esc(label)}</text>')
        o.append(f'<text class="b" x="{px0 + pw - 16}" y="{y}" font-size="12" text-anchor="end">{esc(value)}</text>')
    o.append(f'<text class="m" x="{px0 + 16}" y="250" font-size="11">{esc(words["bar"])}</text>')
    share = words["bar_share"]
    filled = max(1 if share > 0 else 0, round(share * 10))
    o.append(f'<text class="b" x="{px0 + pw - 16}" y="250" font-size="11" text-anchor="end">{round(share * 100)}%</text>')
    bar_col = t[words["bar_side"]]
    for i in range(10):
        on = i < filled
        anim = f'class="seg" style="animation-delay:{.6 + i * .08:.2f}s" ' if on else ""
        o.append(f'<rect {anim}x="{px0 + 16 + i * 24}" y="260" width="20" height="14" '
                 f'fill="{bar_col if on else t["line"]}"/>')

    # ---- bottom strip --------------------------------------------------
    chip_w = len(words["chip"]) * 7.4 + 16
    o.append(f'<rect x="16" y="304" width="{chip_w:.0f}" height="20" rx="3" fill="{t["text"]}"/>')
    o.append(f'<text class="b sp" x="{16 + chip_w / 2:.1f}" y="318" font-size="10.5" text-anchor="middle" '
             f'style="fill:{t["bg"]}">{esc(words["chip"])}</text>')
    o.append(f'<text x="{16 + chip_w + 12:.0f}" y="319" font-size="12.5">{esc(words["report"])}</text>')
    lx = 16
    swatches = [("fill", t["hero"]), ("fill", t["bug"]), ("open", t["warn"])]
    for (kind, col), label in zip(swatches, words["legend"]):
        if kind == "fill":
            o.append(f'<rect x="{lx}" y="337" width="10" height="10" fill="{col}"/>')
        else:
            o.append(f'<rect x="{lx + 1}" y="338" width="8" height="8" fill="none" stroke="{col}" '
                     f'stroke-width="2" stroke-dasharray="2 2"/>')
        o.append(f'<text class="m" x="{lx + 16}" y="346" font-size="11">{esc(label)}</text>')
        lx += 16 + len(label) * 6.62 + 26
    o.append(f'<text class="m" x="16" y="370" font-size="11" font-style="italic">{esc(words["hint"])}</text>')
    o.append(f'<text class="m" x="{W - 18}" y="370" font-size="10" text-anchor="end">rebuilt every 6h by a GitHub Action</text>')
    o.append("</svg>")
    return "".join(o)


def footer(mode):
    """A thin strip for the bottom of the README. Nothing in it depends on data."""
    t = THEMES[mode]
    w, h, base = 840, 64, 46
    rnd = random.Random(3)
    pal = dict(o=t["outline"] if mode == "light" else t["bug_lo"], b=t["bug"], p=t["outline"])
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" '
         f'aria-label="Repo City skyline. Come back tomorrow, it changes every day.">',
         f'<style>text{{font-family:{FONT};fill:{t["mute"]}}}'
         '.run{animation:run 26s linear infinite}.a{animation:a .4s steps(1) infinite}'
         '.w{animation:w 3s steps(1) infinite}'
         '@keyframes run{from{transform:translateX(860px)}to{transform:translateX(-40px)}}'
         '@keyframes a{0%,49%{transform:translateY(0)}50%,100%{transform:translateY(-2px)}}'
         '@keyframes w{0%,49%{opacity:1}50%,100%{opacity:.2}}'
         '@media (prefers-reduced-motion:reduce){*{animation:none!important}}</style>',
         '<g shape-rendering="crispEdges">']
    x = 0
    while x < w:
        bw = rnd.choice([18, 24, 30, 36])
        bh = rnd.randint(8, 30)
        o.append(f'<rect x="{x}" y="{base - bh}" width="{bw}" height="{bh}" fill="{t["tower_hero"]}"/>')
        for wy in range(base - bh + 5, base - 5, 8):
            for wx in range(x + 4, x + bw - 5, 8):
                if rnd.random() < 0.45:
                    cls = ' class="w"' if rnd.random() < 0.2 else ""
                    o.append(f'<rect{cls} style="animation-delay:{rnd.random() * 3:.1f}s" x="{wx}" y="{wy}" '
                             f'width="3" height="3" fill="{t["hero"]}"/>')
        x += bw + rnd.choice([0, 0, 4])
    o.append(f'<rect x="0" y="{base}" width="{w}" height="2" fill="{t["ground_hi"]}"/>')
    o.append(f'<g class="run"><g class="a">{sprite(MINI_BUG, pal, 3, 0, base - 18)}</g></g>')
    o.append("</g>")
    o.append(f'<text x="{w / 2}" y="60" font-size="10.5" text-anchor="middle">'
             'come back tomorrow. the skyline changes every day.</text></svg>')
    return "".join(o)


# --------------------------------------------------------------------------
# README line (plain text so the numbers are readable without the image)
# --------------------------------------------------------------------------
def readme_line(stats):
    status = copy(stats, "light")["status"].lower()
    return (f'<p align="center"><sub><b>Today in Repo City:</b> {status} · '
            f'{plural(stats["week"], "contribution")} this week · '
            f'{stats["streak"]}-day streak · towers held {stats["hero_days"]}/{stats["decided"]}'
            f'<br>Rebuilt every 6 hours from my real GitHub activity. '
            f'Light mode tells my side. Dark mode tells King Bug&#39;s.</sub></p>')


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
          f"towers {stats['hero_days']}/{stats['decided']}, total {stats['total']}")


if __name__ == "__main__":
    main()
