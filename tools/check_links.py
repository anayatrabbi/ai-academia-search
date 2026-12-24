#!/usr/bin/env python3
"""Check that the addresses in sources.md and home/ still answer. For whoever keeps the project.

  python tools/check_links.py            the project's own lists
  python tools/check_links.py FILE ...   other text files

It asks each address for its headers only; no page text is read or kept.
"broken" means the page is not there. "not checked" means the site refused,
did not answer, or the network blocked it: open those in a browser.

Exit 0: all answered. 1: something is broken. 2: nothing broken, but not all checked.
"""
import argparse
import ipaddress
import re
import sys
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlsplit

from common import ROOT, UserError, is_web_url, run

SKILL = ROOT / ".claude" / "skills" / "academic-assistant"
URL = re.compile(r"https?://[^\s<>\"'`|\]]+")
AGENT = {"User-Agent": "Mozilla/5.0 (compatible; link-check)"}


def default_files():
    return [SKILL / "sources.md", *sorted((SKILL / "home").glob("*.md"))]


def links(files):
    """[(address, "file line N")], each address once, in order."""
    found = {}
    for path in files:
        try:
            lines = Path(path).read_text(encoding="utf-8-sig").splitlines()
        except (OSError, UnicodeDecodeError) as exc:
            raise UserError(f"cannot read {path}: {exc}") from exc
        for number, line in enumerate(lines, 1):
            for url in URL.findall(line):
                url = url.rstrip(".,;:")
                while url.endswith(")") and url.count("(") < url.count(")"):
                    url = url[:-1].rstrip(".,;:")
                if "<" not in url:
                    found.setdefault(url, f"{Path(path).name} line {number}")
    return list(found.items())


def public(url):
    """A web address that does not point at this computer or a home network."""
    if not is_web_url(url):
        return False
    host = urlsplit(url).hostname
    try:
        return ipaddress.ip_address(host).is_global
    except ValueError:
        return "." in host and not host.endswith((".localhost", ".local", ".internal"))


class Public(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, message, headers, new_url):
        if not public(new_url):
            return None
        return super().redirect_request(request, fp, code, message, headers, new_url)


def ask(url):
    """The status number. HEAD first; some sites only answer GET, whose body is never read."""
    opener = urllib.request.build_opener(Public)
    for method in ("HEAD", "GET"):
        try:
            with opener.open(urllib.request.Request(url, headers=AGENT, method=method), timeout=20) as response:
                return response.status
        except urllib.error.HTTPError as exc:
            if method == "GET":
                return exc.code


def status(url, ask=ask):
    if not public(url):
        return "not checked"
    try:
        code = ask(url)
    except Exception:  # no answer, a bad certificate, a blocked network: we do not know
        return "not checked"
    return "ok" if code < 400 else "broken" if code in (404, 410) else "not checked"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("files", nargs="*", type=Path)
    args = parser.parse_args(argv)
    found = links(args.files or default_files())
    with ThreadPoolExecutor(8) as pool:
        results = list(pool.map(lambda item: status(item[0]), found))
    for (url, where), result in zip(found, results):
        if result != "ok":
            print(f"{result}: {url} ({where})")
    broken, unknown = results.count("broken"), results.count("not checked")
    print(f"{len(found)} addresses: {results.count('ok')} ok, {broken} broken, {unknown} not checked")
    return 1 if broken else 2 if unknown else 0


if __name__ == "__main__":
    sys.exit(run(main))
