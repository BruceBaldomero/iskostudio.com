"""Check (or fix) the Content-Security-Policy on every page.

The policy allows inline scripts only by their exact SHA-256 hash, so if you
change any inline <script> (the theme snippet, the speculation rules, the
start.html redirect), its hash changes and the browser will block it.

  python3 _tools/csp/check.py          # report pages whose policy is out of date
  python3 _tools/csp/check.py --fix    # rewrite the hashes on every page
"""
import base64, glob, hashlib, os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
EXTERNAL = {
    "script": "https://www.googletagmanager.com",
    "img": "https://*.google-analytics.com https://*.googletagmanager.com",
    "connect": "https://formspree.io https://*.google-analytics.com https://*.analytics.google.com https://*.googletagmanager.com",
}

def inline_hashes(html):
    out = []
    for m in re.finditer(r"<script(\s[^>]*)?>(.*?)</script>", html, re.S):
        attrs = m.group(1) or ""
        if "src=" in attrs or "application/ld+json" in attrs:
            continue  # files are allowed by 'self'; JSON-LD is data, not code
        digest = hashlib.sha256(m.group(2).encode()).digest()
        out.append("'sha256-" + base64.b64encode(digest).decode() + "'")
    return out

def policy(hashes):
    return "; ".join([
        "default-src 'self'",
        "script-src 'self' " + " ".join(hashes + [EXTERNAL["script"]]),
        "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com",
        "font-src https://fonts.gstatic.com",
        "img-src 'self' data: " + EXTERNAL["img"],
        "connect-src 'self' " + EXTERNAL["connect"],
        "form-action https://formspree.io",
        "base-uri 'self'",
        "object-src 'none'",
        "upgrade-insecure-requests",
    ])

def main():
    fix = "--fix" in sys.argv
    pages = sorted(glob.glob(os.path.join(ROOT, "*.html")))
    hashes = sorted({h for p in pages for h in inline_hashes(open(p).read())})
    tag = '<meta http-equiv="Content-Security-Policy" content="' + policy(hashes) + '" />'
    stale = []
    for p in pages:
        html = open(p).read()
        current = re.search(r'<meta http-equiv="Content-Security-Policy"[^>]*/>', html)
        if current and current.group(0) == tag:
            continue
        stale.append(os.path.basename(p))
        if fix:
            if current:
                html = html.replace(current.group(0), tag)
            else:  # straight after the viewport tag, before any script or style
                html = re.sub(r'(<meta name="viewport"[^>]*/>\n)', r"\1  " + tag.replace("\\", "\\\\") + "\n", html, count=1)
            open(p, "w").write(html)
    if not stale:
        print("CSP up to date on all", len(pages), "pages")
    elif fix:
        print("Updated:", ", ".join(stale))
    else:
        print("Out of date (run with --fix):", ", ".join(stale)); sys.exit(1)

main()
