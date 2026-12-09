#!/usr/bin/env python3
"""Fetch URLs as GPTBot, count visible words, flag empty JS shells. Stdlib only."""
import argparse, re, sys, urllib.error, urllib.request
from urllib.parse import urljoin

UA = "Mozilla/5.0 (compatible; GPTBot/1.2; +https://openai.com/gptbot)"
STRIP = re.compile(r"<(script|style|noscript|template|svg)\b.*?</\1\s*>", re.I | re.S)
EMPTY = re.compile(r"<(?:div|main)[^>]*id=['\"](?:root|app|__next|__docusaurus)['\"][^>]*>\s*</(?:div|main)>", re.I)

def fetch(url, timeout=15):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "text/html,*/*"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.geturl(), r.read(600_000)
    except urllib.error.HTTPError as e:
        return e.code, e.geturl() or url, e.read(600_000) if e.fp else b""
    except Exception as e:
        return 0, url, str(e).encode()

def words(html):
    t = re.sub(r"<[^>]+>", " ", re.sub(r"<!--.*?-->", " ", STRIP.sub(" ", html), flags=re.S))
    return len([w for w in re.sub(r"&[a-zA-Z#0-9]+;", " ", t).split() if re.search(r"\w", w)])

def markers(html):
    found = [n for n, ok in (
        ("empty_mount", EMPTY.search(html)),
        ("next_error", "__next_error__" in html),
        ("bailout", "BAILOUT_TO_CLIENT_SIDE_RENDERING" in html),
        ("loading_spec", re.search(r"Loading specification", html, re.I)),
        ("empty_redoc", re.search(r"<[^>]*id=['\"]redoc-container['\"][^>]*>\s*</", html)),
    ) if ok]
    return found

def robots_blocks(txt):
    groups, cur, last_ua = [], None, False
    for line in txt.splitlines():
        line = line.split("#")[0].strip()
        if ":" not in line: continue
        k, v = [x.strip() for x in line.split(":", 1)]; k = k.lower()
        if k == "user-agent":
            if not last_ua: cur = {"ua": [], "dis": [], "allow": []}; groups.append(cur)
            cur["ua"].append(v.lower()); last_ua = True; continue
        last_ua = False
        if cur is not None and k in ("disallow", "allow"): cur["allow" if k == "allow" else "dis"].append(v)
    g = [x for x in groups if any("gptbot" in u for u in x["ua"])] or [x for x in groups if "*" in x["ua"]]
    return bool(g) and any(d == "/" for x in g for d in x["dis"]) and not any(a == "/" for x in g for a in x["allow"])

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("urls", nargs="+"); p.add_argument("--min-words", type=int, default=15)
    p.add_argument("--base", help="Origin for /robots.txt and /llms.txt")
    p.add_argument("--require-llms", action="store_true"); p.add_argument("--fail-if-blocked", action="store_true")
    p.add_argument("--timeout", type=int, default=15)
    args, ok = p.parse_args(), True
    if args.base:
        base = args.base if "://" in args.base else "https://" + args.base
        st, final, body = fetch(urljoin(base, "/robots.txt"), args.timeout)
        txt, blocked = body.decode("utf-8", "ignore"), False
        if st == 200 and "<html" not in txt[:500].lower(): blocked = robots_blocks(txt)
        flag = "FAIL" if blocked and args.fail_if_blocked else ("WARN" if blocked else "ok  ")
        print(f"{flag}  robots.txt  status={st}  blocked={blocked}  {final}")
        if blocked and args.fail_if_blocked: ok = False
        st, final, body = fetch(urljoin(base, "/llms.txt"), args.timeout)
        txt = body.decode("utf-8", "ignore")
        real = st == 200 and final.rstrip("/").endswith("llms.txt") and not re.search(r"<html|<!doctype", txt[:2000], re.I) and len(txt.split()) >= 5
        print(("ok  " if real else "WARN") + f"  llms.txt  status={st}  real={real}  {final}")
        if args.require_llms and not real: ok = False
    for url in args.urls:
        url = url if "://" in url else "https://" + url
        st, final, body = fetch(url, args.timeout)
        html = body.decode("utf-8", "ignore")
        if st == 0:
            print(f"FAIL  network error  {url}  {html}"); ok = False; continue
        n, m = words(html), markers(html)
        fail = st != 200 or n <= args.min_words or bool(m)
        print(f"{'FAIL' if fail else 'ok  '}  {st}  {n:5d} words  markers={m or '-'}  {final}")
        ok = ok and not fail
    sys.exit(0 if ok else 1)

if __name__ == "__main__":
    main()
