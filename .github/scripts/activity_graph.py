"""Draws assets/activity.svg: the last 31 days of contributions, from GitHub's own data.

Run by .github/workflows/activity-graph.yml once a day.
Uses GitHub's GraphQL API when GITHUB_TOKEN is set, otherwise (or if that fails)
the public contributions page. If no data can be read, the old graph is kept.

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


def from_page():
    page = fetch(f"https://github.com/users/{USER}/contributions",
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


if __name__ == "__main__":
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    graph, first, last, total = activity_svg()
    (out / "activity.svg").write_text(graph, encoding="utf-8")
    print(f"activity graph: {first} to {last}, {total} contributions")
