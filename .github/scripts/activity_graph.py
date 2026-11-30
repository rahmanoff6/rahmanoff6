"""Draws assets/activity.svg (last 31 days) and assets/streak.svg (totals and streaks)
from GitHub's own contribution data.

Run by .github/workflows/activity-graph.yml every 2 hours and when the push relay asks.
Uses GitHub's GraphQL API when GITHUB_TOKEN is set, otherwise (or if that fails)
the public contributions page. If no data can be read, the old pictures are kept.

Usage:  python activity_graph.py <output dir>
"""
import datetime as dt
import json
import os
import re
import sys
import urllib.request
from pathlib import Path

USER = "rahmanoff6"
NAME = "Akbar Abdurahmonov"
SANS = "-apple-system,BlinkMacSystemFont,'Segoe UI',Helvetica,Arial,sans-serif"


def fetch(url, headers=None, data=None):
    req = urllib.request.Request(url, headers={"User-Agent": "profile-build", **(headers or {})}, data=data)
    with urllib.request.urlopen(req, timeout=40) as r:
        return r.read()


def from_api(token):
    q = ("query($u:String!){user(login:$u){contributionsCollection{contributionCalendar{"
         "weeks{contributionDays{date contributionCount}}}}}}")
    body = json.dumps({"query": q, "variables": {"u": USER}}).encode()
    res = json.loads(fetch("https://api.github.com/graphql", {"Authorization": f"bearer {token}"}, body))
    weeks = res["data"]["user"]["contributionsCollection"]["contributionCalendar"]["weeks"]
    return {d["date"]: d["contributionCount"] for w in weeks for d in w["contributionDays"]}


def from_page(query=""):
    page = fetch(f"https://github.com/users/{USER}/contributions{query}",
                 {"X-Requested-With": "XMLHttpRequest"}).decode()
    ids = {}
    for td in re.findall(r"<td[^>]*data-date=[^>]*>", page):
        ids[re.search(r'id="([^"]+)"', td).group(1)] = re.search(r'data-date="([^"]+)"', td).group(1)
    out = {}
    for key, text in re.findall(r'<tool-tip[^>]*for="([^"]+)"[^>]*>([^<]*)</tool-tip>', page):
        if key in ids:
            m = re.match(r"\s*([\d,]+)\s+contribution", text)
            out[ids[key]] = int(m.group(1).replace(",", "")) if m else 0
    return out


def contributions():
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        try:
            data = from_api(token)
            if data:
                print("source: GraphQL API")
                return data
        except Exception as e:  # fall back to the public page
            print(f"API failed ({type(e).__name__}: {e})")
    data = from_page()
    if not data:
        raise SystemExit("no contribution data found; keeping the old graph")
    print("source: public contributions page")
    return data


def smooth_path(pts):
    """Monotone cubic curve through the points (never dips below the data)."""
    n = len(pts)
    slopes = [(pts[i + 1][1] - pts[i][1]) / (pts[i + 1][0] - pts[i][0]) for i in range(n - 1)]
    tan = [slopes[0]] + [0 if slopes[i - 1] * slopes[i] <= 0 else
                         2 / (1 / slopes[i - 1] + 1 / slopes[i]) for i in range(1, n - 1)] + [slopes[-1]]
    d = f"M{pts[0][0]:.1f} {pts[0][1]:.1f}"
    for i in range(n - 1):
        (x0, y0), (x1, y1) = pts[i], pts[i + 1]
        h = (x1 - x0) / 3
        d += f"C{x0 + h:.1f} {y0 + tan[i] * h:.1f} {x1 - h:.1f} {y1 - tan[i + 1] * h:.1f} {x1:.1f} {y1:.1f}"
    return d


def activity_svg():
    data = contributions()
    today = dt.datetime.now(dt.timezone.utc).date() + dt.timedelta(days=1)
    days = sorted(d for d in data if d <= today.isoformat())[-31:]
    values = [data[d] for d in days]
    W, H, L, R, T, B = 1200, 420, 90, 40, 80, 75
    top = max(max(values), 5)
    step = max(1, -(-top // 5))
    top = step * -(-top // step)
    x = lambda i: L + i * (W - L - R) / (len(days) - 1)
    y = lambda v: H - B - v * (H - T - B) / top
    pts = [(x(i), y(v)) for i, v in enumerate(values)]
    line = smooth_path(pts)
    p = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">',
         f"<style>text{{font-family:{SANS};fill:#00D9F5}}.t{{font-size:24px;font-weight:600;fill:#fff}}"
         ".a{font-size:14px}.l{font-size:15px}</style>",
         f'<rect width="{W}" height="{H}" rx="8" fill="#0d1117"/>',
         f'<text class="t" x="{W / 2}" y="42" text-anchor="middle">{NAME}\'s Contribution Graph</text>']
    for v in range(0, top + 1, step):
        p.append(f'<line x1="{L}" y1="{y(v):.1f}" x2="{W - R}" y2="{y(v):.1f}" stroke="#00D9F5" stroke-opacity=".16" stroke-dasharray="3 3"/>')
        p.append(f'<text class="a" x="{L - 14}" y="{y(v) + 5:.1f}" text-anchor="end">{v}</text>')
    for i, d in enumerate(days):
        p.append(f'<line x1="{x(i):.1f}" y1="{T}" x2="{x(i):.1f}" y2="{H - B}" stroke="#00D9F5" stroke-opacity=".10" stroke-dasharray="3 3"/>')
        p.append(f'<text class="a" x="{x(i):.1f}" y="{H - B + 24}" text-anchor="middle">{int(d[-2:])}</text>')
    p.append(f'<path d="{line}L{pts[-1][0]:.1f} {H - B}L{pts[0][0]:.1f} {H - B}Z" fill="#7F00FF" fill-opacity=".18"/>')
    p.append(f'<path d="{line}" fill="none" stroke="#00F5A0" stroke-width="4" stroke-linecap="round" stroke-linejoin="round"/>')
    for (px, py), v, d in zip(pts, values, days):
        p.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="5" fill="#fff"><title>{d}: {v}</title></circle>')
    p.append(f'<text class="l" x="{W / 2}" y="{H - 18}" text-anchor="middle">Days</text>')
    p.append(f'<text class="l" transform="translate(28 {(T + H - B) / 2}) rotate(-90)" text-anchor="middle">Contributions</text></svg>')
    return "".join(p), days[0], days[-1], sum(values)


# ---------------------------------------------------------------- streak card
def years_from_api(token):
    auth = {"Authorization": f"bearer {token}"}

    def ask(query, **variables):
        body = json.dumps({"query": query, "variables": variables}).encode()
        return json.loads(fetch("https://api.github.com/graphql", auth, body))["data"]["user"]

    years = ask("query($u:String!){user(login:$u){contributionsCollection{contributionYears}}}",
                u=USER)["contributionsCollection"]["contributionYears"]
    out = {}
    for year in years:
        weeks = ask("query($u:String!,$a:DateTime!,$b:DateTime!){user(login:$u){contributionsCollection(from:$a,to:$b)"
                    "{contributionCalendar{weeks{contributionDays{date contributionCount}}}}}}",
                    u=USER, a=f"{year}-01-01T00:00:00Z", b=f"{year}-12-31T23:59:59Z"
                    )["contributionsCollection"]["contributionCalendar"]["weeks"]
        out.update({d["date"]: d["contributionCount"] for w in weeks for d in w["contributionDays"]})
    return out


def years_from_page():
    created = json.loads(fetch(f"https://api.github.com/users/{USER}"))["created_at"]
    out = {}
    for year in range(int(created[:4]), local_today().year + 1):
        out.update(from_page(f"?from={year}-01-01&to={year}-12-31"))
    return out


def all_contributions():
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        try:
            data = years_from_api(token)
            if data:
                return data
        except Exception as e:  # fall back to the public pages
            print(f"API failed for the streak card ({type(e).__name__}: {e})")
    data = years_from_page()
    if not data:
        raise SystemExit("no contribution data found; keeping the old pictures")
    return data


def local_today():
    return (dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=5)).date()  # Dushanbe


def streaks(data, today):
    """Total, first day with a contribution, current streak and longest streak (length, start, end)."""
    days = sorted((dt.date.fromisoformat(d), n) for d, n in data.items() if d <= today.isoformat())
    total = sum(n for _, n in days)
    first = next((d for d, n in days if n), today)
    run, start, longest = 0, today, (0, today, today)
    current = (0, today, today)
    for day, n in days:
        if n:
            start = start if run else day
            run += 1
            if run > longest[0]:
                longest = (run, start, day)
            current = (run, start, day)
        else:
            run = 0
            if day != today:  # a day that is not over yet does not break the streak
                current = (0, today, today)
    return total, first, current, longest


def short(day, today):
    return f"{day:%b} {day.day}" + ("" if day.year == today.year else f", {day.year}")


def span(streak, today):
    _, start, end = streak
    return short(start, today) if start == end else f"{short(start, today)} - {short(end, today)}"


def streak_svg(data=None):
    """Same layout and colours as the card the profile used before (github-readme-streak-stats)."""
    today = local_today()
    total, first, current, longest = streaks(data or all_contributions(), today)
    font = "'Segoe UI',Ubuntu,sans-serif"

    def text(x, y, dy, value, fill, size, delay, bold=False, style=None):
        style = style or f"opacity:0;animation:fadein .5s linear forwards {delay}s"
        return (f'<text transform="translate({x} {y})" y="{dy}" text-anchor="middle" fill="{fill}" font-family="{font}" '
                f'font-weight="{700 if bold else 400}" font-size="{size}px" style="{style}">{value}</text>')

    fire = ("M 1.5 0.67 C 1.5 0.67 2.24 3.32 2.24 5.47 C 2.24 7.53 0.89 9.2 -1.17 9.2 C -3.23 9.2 -4.79 7.53 -4.79 5.47 "
            "L -4.76 5.11 C -6.78 7.51 -8 10.62 -8 13.99 C -8 18.41 -4.42 22 0 22 C 4.42 22 8 18.41 8 13.99 C 8 8.6 5.41 3.79 1.5 0.67 Z "
            "M -0.29 19 C -2.07 19 -3.51 17.6 -3.51 15.86 C -3.51 14.24 -2.46 13.1 -0.7 12.74 C 1.07 12.38 2.9 11.53 3.92 10.16 "
            "C 4.31 11.45 4.51 12.81 4.51 14.2 C 4.51 16.85 2.36 19 -0.29 19 Z")
    since = f"{first:%b} {first.day}, {first.year} - Present"
    svg = "".join((
        '<svg xmlns="http://www.w3.org/2000/svg" width="495" height="195" viewBox="0 0 495 195">',
        "<style>@keyframes currstreak{0%{font-size:3px;opacity:.2}80%{font-size:34px;opacity:1}100%{font-size:28px;opacity:1}}"
        "@keyframes fadein{0%{opacity:0}100%{opacity:1}}</style>",
        '<mask id="ring"><rect width="495" height="195" fill="white"/><ellipse cx="247.5" cy="32" rx="13" ry="18" fill="black"/></mask>',
        '<rect x="0.5" y="0.5" width="494" height="194" rx="4.5" fill="#0d1117"/>',
        '<path d="M165 28V170M330 28V170" stroke="#E4E2E2"/>',
        text(82.5, 48, 32, f"{total:,}", "#ffffff", 28, 0.6, True),
        text(82.5, 84, 32, "Total Contributions", "#7f00ff", 14, 0.7),
        text(82.5, 114, 32, since, "#9ca3af", 12, 0.8),
        text(247.5, 108, 32, "Current Streak", "#00d9f5", 14, 0.9, True),
        text(247.5, 145, 21, span(current, today), "#9ca3af", 12, 0.9),
        '<g mask="url(#ring)"><circle cx="247.5" cy="71" r="40" fill="none" stroke="#00d9f5" stroke-width="5" '
        'style="opacity:0;animation:fadein .5s linear forwards .4s"/></g>',
        f'<g transform="translate(247.5 19.5)" style="opacity:0;animation:fadein .5s linear forwards .6s"><path d="{fire}" fill="#00f5a0"/></g>',
        text(247.5, 48, 32, current[0], "#ffffff", 28, 0, True, "animation:currstreak .6s linear forwards"),
        text(412.5, 48, 32, longest[0], "#ffffff", 28, 1.2, True),
        text(412.5, 84, 32, "Longest Streak", "#7f00ff", 14, 1.3),
        text(412.5, 114, 32, span(longest, today), "#9ca3af", 12, 1.4),
        "</svg>"))
    return svg, f"total {total}, current {current[0]} ({span(current, today)}), longest {longest[0]} ({span(longest, today)})"


if __name__ == "__main__":
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    graph, first, last, total = activity_svg()
    card, summary = streak_svg()  # build both before writing, so a failure keeps both old pictures
    (out / "activity.svg").write_text(graph, encoding="utf-8")
    (out / "streak.svg").write_text(card, encoding="utf-8")
    print(f"streak card: {summary}")
    print(f"activity graph: {first} to {last}, {total} contributions")
