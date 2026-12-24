#!/usr/bin/env python3
"""Find words copied from the saved rules into a draft: five or more in a row.

  python tools/copy_check.py --key <key>                 every .md draft of the application
  python tools/copy_check.py --key <key> --draft cv.md   one draft

It compares with the text copies that `tracker.py rules` saved. A PDF copy has
no text here, so it is said, not silently skipped. It changes nothing.

Exit 0: no copied phrase. 1: phrases to rewrite. 2: nothing to compare with,
so copying was NOT checked.
"""
import argparse
import re
import sys
import unicodedata
from pathlib import Path

from common import ROOT, UserError, run
from records import app_folder, inside

RUN = 5


def words(text):
    """(shown word, compared word). Split at spaces, so Bangla words stay whole."""
    for raw in text.split():
        start, end = 0, len(raw)
        while start < end and unicodedata.category(raw[start])[0] in "PSC":
            start += 1
        while end > start and unicodedata.category(raw[end - 1])[0] in "PSC":
            end -= 1
        if start < end:
            yield re.sub(r"\*\*|__|`|^[*_]|[*_](?=\W*$)", "", raw), unicodedata.normalize("NFKC", raw[start:end]).casefold().replace("’", "'")


def read(path):
    try:
        return path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError) as exc:
        raise UserError(f"cannot read {path}: {exc}") from exc


def rule_runs(texts):
    found = set()
    for text in texts:
        plain = [w for _, w in words(text)]
        found.update(tuple(plain[i:i + RUN]) for i in range(len(plain) - RUN + 1))
    return found


def draft_words(text):
    """[(line number, shown, compared)]. A heading may repeat a question of the call, so it breaks a run."""
    text = re.sub(r"<!--.*?-->", lambda m: "\n" * m[0].count("\n"), text, flags=re.S)
    out = []
    for number, line in enumerate(text.splitlines(), 1):
        if re.match(r"\s*#{1,6}\s", line):
            out.append(None)
            continue
        line = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", line)
        out.extend((number, shown, plain) for shown, plain in words(line))
    return out


def copied(text, rules):
    found = draft_words(text)
    covered = set()
    for i in range(len(found) - RUN + 1):
        window = found[i:i + RUN]
        if all(window) and tuple(w[2] for w in window) in rules:
            covered.update(range(i, i + RUN))
    phrases, at = [], 0
    for i in sorted(covered):
        if phrases and i == at + 1:
            phrases[-1][1].append(found[i][1])
        else:
            phrases.append((found[i][0], [found[i][1]]))
        at = i
    return [(line, " ".join(shown).rstrip(".,;:")) for line, shown in phrases]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--key", required=True)
    parser.add_argument("--draft", action="append", help="a file name in the application folder")
    args = parser.parse_args(argv)
    folder = app_folder(ROOT, args.key)
    drafts = [folder / name for name in args.draft] if args.draft else sorted(folder.glob("*.md"))
    for path in drafts:
        if not path.is_file() or not inside(path, folder):
            raise UserError(f"no draft '{path.name}' in {folder}")
    kept = [p for p in sorted((folder / "rules").glob("*/*")) if p.name != "address.txt"]
    texts = [p for p in kept if p.suffix == ".txt"]
    pdfs = sum(p.suffix == ".pdf" for p in kept)
    if pdfs:
        print(f"note: {pdfs} PDF copies of the rules were not compared. Read them for phrases yourself.")
    if not texts:
        print("Copying was NOT checked: there is no text copy of the rules (tracker.py rules saves one).")
        return 2
    if not drafts:
        raise UserError(f"no .md draft in {folder}")
    rules = rule_runs(read(p) for p in texts)
    total = 0
    for path in drafts:
        for line, phrase in copied(read(path), rules):
            print(f'{path.name} line {line}: "{phrase}"')
            total += 1
    print(f"Copied phrases: {total}. Say each in the student's own words." if total
          else f"No copied phrase of {RUN} words or more in {len(drafts)} draft(s).")
    return 1 if total else 0


if __name__ == "__main__":
    sys.exit(run(main))
