#!/usr/bin/env python3
"""Monthly health check for the things only the owner can fix. Run by
.github/workflows/health.yml. Prints a report; exits 1 if anything needs action,
so GitHub emails the owner and the workflow opens an issue.

Checks: domain expiry, the HTTPS certificate (iskostudio.com and www), security.txt,
the DMARC email record, every page on the live site, and every outside link.
Standard library only. Run locally from the repo root: python3 _tools/upkeep/health.py
"""
import datetime as dt
import json
import pathlib
import re
import socket
import ssl
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[2]
NOW = dt.datetime.now(dt.timezone.utc)
UA = {"User-Agent": "Mozilla/5.0 (site health check)"}
problems, fine = [], []


def get(url, timeout=25):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.status, r.read()


def check(name, fn):
    try:
        fn()
    except Exception as e:  # a check that cannot run is itself worth a look
        problems.append(f"{name}: could not check ({e.__class__.__name__}: {e})")


def domain():
    _, body = get("https://rdap.verisign.com/com/v1/domain/iskostudio.com")
    ev = {e["eventAction"]: e["eventDate"] for e in json.loads(body)["events"]}
    exp = dt.datetime.fromisoformat(ev["expiration"].replace("Z", "+00:00"))
    days = (exp - NOW).days
    msg = f"Domain iskostudio.com expires {exp:%d %b %Y} ({days} days)."
    (problems if days < 45 else fine).append(
        msg + (" Renew it at Namecheap, or check auto-renew is on." if days < 45 else ""))


def cert(host):
    ctx = ssl.create_default_context()
    with socket.create_connection((host, 443), timeout=20) as sock:
        with ctx.wrap_socket(sock, server_hostname=host) as s:
            c = s.getpeercert()
    exp = dt.datetime.strptime(c["notAfter"], "%b %d %H:%M:%S %Y %Z").replace(tzinfo=dt.timezone.utc)
    days = (exp - NOW).days
    msg = f"Certificate for {host} valid until {exp:%d %b %Y} ({days} days)."
    # GitHub renews about 30 days before expiry; under 14 means renewal has stalled.
    (problems if days < 14 else fine).append(
        msg + (" Renewal seems stuck: GitHub, repo Settings, Pages, untick and re-tick Enforce HTTPS." if days < 14 else ""))


def security_txt():
    _, body = get("https://iskostudio.com/.well-known/security.txt")
    m = re.search(rb"Expires: (\d{4}-\d{2}-\d{2})", body)
    exp = dt.datetime.fromisoformat(m.group(1).decode()).replace(tzinfo=dt.timezone.utc)
    days = (exp - NOW).days
    msg = f"security.txt expires {exp:%d %b %Y} ({days} days)."
    (problems if days < 30 else fine).append(
        msg + (" The upkeep workflow should have renewed it: check it ran." if days < 30 else ""))


def dmarc():
    _, body = get("https://dns.google/resolve?name=_dmarc.iskostudio.com&type=TXT")
    answers = [a["data"] for a in json.loads(body).get("Answer", [])]
    if any("v=DMARC1" in a for a in answers):
        fine.append("DMARC email record is in place.")
    else:
        problems.append("No DMARC email record (stops others faking email from iskostudio.com). "
                        "At Namecheap add TXT host _dmarc, value: v=DMARC1; p=none; rua=mailto:<your ISKO inbox>")


def pages_and_links():
    pages = sorted(p.name for p in ROOT.glob("*.html"))
    outside = set()
    for page in pages:
        url = "https://iskostudio.com/" + ("" if page == "index.html" else page)
        if page == "404.html":
            continue
        status, body = get(url)
        if status != 200:
            problems.append(f"Page {url} returned {status}.")
    for page in pages:
        for u in re.findall(r'<a[^>]+href="(https?://[^"#]+)', (ROOT / page).read_text()):
            if "iskostudio.com" not in u:
                outside.add(u)
    bad = []
    for u in sorted(outside):
        try:
            get(u)
        except urllib.error.HTTPError as e:
            if e.code in (404, 410):
                bad.append(f"{u} ({e.code})")
        except Exception:
            pass  # sites that block checkers or time out are not broken links
    if bad:
        problems.append("Broken outside links: " + ", ".join(bad))
    else:
        fine.append(f"All {len(pages) - 1} pages load; {len(outside)} outside links checked.")


check("domain", domain)
check("certificate", lambda: cert("iskostudio.com"))
check("certificate www", lambda: cert("www.iskostudio.com"))
check("security.txt", security_txt)
check("DMARC", dmarc)
check("pages", pages_and_links)

report = ["## Needs action", *[f"- {p}" for p in problems]] if problems else ["## Nothing needs action"]
report += ["", "## Fine", *[f"- {f}" for f in fine]]
print("\n".join(report))
raise SystemExit(1 if problems else 0)
