# gptbot-docs-check

A small Python checker and GitHub Actions workflow that fetches your docs entry points with a GPTBot user agent, counts visible words in the raw HTML, and fails if the page is a hollow JavaScript shell. It does not measure search rankings, citations, or traffic. It only reports what a client that does not run JavaScript can see in the HTML.

## What it checks

For each URL passed on the command line, `gptbot_docs_check.py`:

1. Sends an HTTP `GET` request with `User-Agent: Mozilla/5.0 (compatible; GPTBot/1.2; +https://openai.com/gptbot)` and `Accept: text/html,*/*`, reading up to 600,000 bytes (600 KB) per response.
2. Counts visible words in the returned HTML by stripping `<script>`, `<style>`, `<noscript>`, `<template>`, and `<svg>` blocks, HTML comments, remaining tags, and HTML entities (`&...;`), then counting whitespace-separated tokens that contain at least one word character (`\w`).
3. Scans the raw HTML for five JS shell or render-failure markers:
   - `empty_mount`: an empty `<div ...>` or `<main ...>` whose `id` is `root`, `app`, `__next`, or `__docusaurus`
   - `next_error`: `__next_error__`
   - `bailout`: `BAILOUT_TO_CLIENT_SIDE_RENDERING`
   - `loading_spec`: `Loading specification` (case-insensitive)
   - `empty_redoc`: an empty element with `id="redoc-container"`
4. Marks the URL as failed if a network error occurs (`status=0`), HTTP status is not `200`, visible word count is `<= --min-words` (so at the default `--min-words 15`, 15 words or fewer fails and 16+ words passes), or any marker is found.

When `--base` is provided, it also checks `<base>/robots.txt` and `<base>/llms.txt`:

- `/robots.txt`: if HTTP `200` and the first 500 characters do not look like HTML (`<html`), parses `User-agent:` groups (preferring groups matching `gptbot`, falling back to `*`) and checks whether any matching group contains an exact `Disallow: /` without a matching `Allow: /`. Prints `WARN` by default, or `FAIL` and fails the exit code when `--fail-if-blocked` is set.
- `/llms.txt`: passes (`real=True`) only when HTTP status is `200`, the final post-redirect URL path ends with `llms.txt` (ignoring a trailing slash), the first 2,000 characters do not match `<html` or `<!doctype`, and the body contains at least 5 whitespace-separated words. Prints `WARN` otherwise, and fails the exit code only when `--require-llms` is set.

## Why

On 6 Dec 2026, we curled 582 active US/UK B2B, DevTools, and AI sites (drawn from public YC batch data and 2025-2026 Show HN launches) to see what non-JS crawlers actually receive:

- 565 of 582 sites answered (97.1%).
- 239 of the 565 responding sites (42.3%) serve a real `/llms.txt`.
- 29 (5.1% of responded; 6.9% of 422 parsed `robots.txt` files) block GPTBot in `robots.txt` (28 explicit GPTBot groups, 1 wildcard `*` group).
- 262 returned HTTP `200` on a `/docs`, `/sdk`, or `docs.*` page, and 40 of those (15.3%) were confirmed empty JS shells (`<=15` visible words or an empty mount / render-error marker, after dropping 9 soft-404 false positives).
- Breakdown of those 40 hollow-docs pages: 28 sitewide SPAs (25 empty `#root`, 1 empty `#app`, 2 with `<=15` visible words), 6 docs-only shells where marketing pages already SSR, 4 docs-root redirect stubs, and 2 HTTP `200` framework render failures (1 `__next_error__`, 1 client-side rendering bailout).
- 16 of those 40 hollow-docs sites also ship a real `/llms.txt`.
- Fetching with a Chrome user agent produced the same empty shells in every confirmed case, showing a rendering gap rather than bot blocking.

A single deploy or docs routing change can silently replace SSR docs with a 2-word client bundle while continuing to return HTTP `200`. Running this check in CI catches that regression before it ships.

## Install and usage

`gptbot_docs_check.py` uses only the Python 3 standard library (tested on Python 3.12). Clone this repository or copy `gptbot_docs_check.py` into your project:

```bash
python3 gptbot_docs_check.py --min-words 15 --base "https://docs.example.com" "https://docs.example.com/" "https://docs.example.com/sdk"
```

Options:

- `urls`: one or more entry-point URLs to fetch (`https://` is prepended if no scheme is given).
- `--min-words N`: minimum visible words required to fail at or below `N` (default `15`; pages with `N + 1` or more words pass).
- `--base ORIGIN`: origin used to check `/robots.txt` and `/llms.txt` (`https://` is prepended if no scheme is given).
- `--fail-if-blocked`: fail (exit `1`) if `/robots.txt` blocks GPTBot on `/`.
- `--require-llms`: fail (exit `1`) if `/llms.txt` is missing or not valid plain text.
- `--timeout SECONDS`: HTTP timeout per request in seconds (default `15`).

## CI usage

Copy `gptbot_docs_check.py` and `.github/workflows/aeo-lint.yml` into your repository, then replace the placeholder `https://docs.example.com` `--base` and URL arguments in `.github/workflows/aeo-lint.yml` with your deployed docs URLs (or a preview URL).

By default, `.github/workflows/aeo-lint.yml` runs on `pull_request`, `push`, and `workflow_dispatch` using Python 3.12. Add `--fail-if-blocked` or `--require-llms` to the `run:` command if you want `/robots.txt` blocks or missing `/llms.txt` to fail the workflow instead of logging `WARN`.

## Exit codes

- `0`: all checked URLs returned HTTP `200` with more than `--min-words` visible words and no shell/error markers, and any enabled `--fail-if-blocked` or `--require-llms` gates passed (`WARN` results still exit `0`).
- `1`: one or more URLs failed (network error, non-200 status, `<= --min-words` visible words, or any marker found), or an enabled `--fail-if-blocked` / `--require-llms` gate failed.
- `2`: invalid CLI arguments (`argparse` error).

## Limitations

- Does not execute JavaScript and reads at most 600,000 bytes (600 KB) per HTTP response.
- Does not crawl or discover links; it only checks the URLs passed on the command line (plus `/robots.txt` and `/llms.txt` when `--base` is provided).
- Does not measure search rankings, LLM citations, or traffic.
- Soft-404 pages that return HTTP `200` with more than `--min-words` visible words and no markers will pass.
- `robots.txt` parsing only checks for exact `Disallow: /` and `Allow: /` rules in matching `gptbot` or `*` groups; subpath rules such as `Disallow: /docs` are not treated as full-site blocks.
- `markers()` runs against the raw HTML before tag stripping, so `<div id="root"><noscript>...</noscript></div>` does not trigger `empty_mount`, even though `words()` strips `<noscript>` content when counting words.
- Word counting splits on whitespace and requires `\w`, which targets space-delimited text.

## License

MIT License

Copyright (c) 2026 Sara
