#!/usr/bin/env python3
"""Site upkeep that needs no person. Run by .github/workflows/upkeep.yml.

1. sitemap.xml: each <lastmod> is the date of the last commit that changed that page.
2. .well-known/security.txt: when Expires is under 60 days away, move it to one year from today.

Prints what it changed. Changes files only; the workflow commits them.
Run locally from the repo root: python3 _tools/upkeep/upkeep.py
"""
import datetime as dt
import pathlib
import re
import subprocess

ROOT = pathlib.Path(__file__).resolve().parents[2]
TODAY = dt.datetime.now(dt.timezone.utc).date()


def last_changed(path):
    out = subprocess.run(["git", "log", "-1", "--format=%cs", "--", path],
                         cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()
    return out or None


def sitemap():
    p = ROOT / "sitemap.xml"
    s = p.read_text()

    def fix(m):
        block = m.group(0)
        loc = re.search(r"<loc>https://iskostudio\.com/([^<]*)</loc>", block).group(1)
        page = loc or "index.html"
        if not (ROOT / page).exists():
            return block
        date = last_changed(page)
        if not date:
            return block
        new = re.sub(r"<lastmod>[^<]*</lastmod>", f"<lastmod>{date}</lastmod>", block)
        if new != block:
            print(f"sitemap: {page} -> {date}")
        return new

    new = re.sub(r"<url>.*?</url>", fix, s, flags=re.S)
    if new != s:
        p.write_text(new)


def security_txt():
    p = ROOT / ".well-known" / "security.txt"
    s = p.read_text()
    m = re.search(r"^Expires: (\d{4}-\d{2}-\d{2})", s, flags=re.M)
    if not m:
        return
    expires = dt.date.fromisoformat(m.group(1))
    if (expires - TODAY).days >= 60:
        return
    new_date = TODAY.replace(year=TODAY.year + 1) if not (TODAY.month == 2 and TODAY.day == 29) \
        else TODAY + dt.timedelta(days=365)
    s = re.sub(r"^Expires: .*$", f"Expires: {new_date.isoformat()}T23:59:59Z", s, flags=re.M)
    p.write_text(s)
    print(f"security.txt: Expires -> {new_date}")


if __name__ == "__main__":
    sitemap()
    security_txt()
