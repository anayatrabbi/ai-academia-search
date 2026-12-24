"""Shared helpers: paths, safe saving (atomic writes and a lock), dates, slugs, URL checks."""
import hashlib
import json
import os
import re
import sys
import tempfile
import threading
import time
import unicodedata
from contextlib import contextmanager
from datetime import date
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

if os.name == "nt":
    import msvcrt
else:
    import fcntl

ROOT = Path(__file__).resolve().parent.parent
STATE = ROOT / "data" / "opportunities.json"
TRACKER = ROOT / "data" / "tracker.csv"
CLOSING_SOON_DAYS = 21  # transcripts, references and tests take weeks, not days


class UserError(Exception):
    """A problem the caller can fix. Printed without a traceback, exit 1."""


def utf8_output():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")


def parse_day(value):
    """A real YYYY-MM-DD date, or None. Never guesses from 'mid January'."""
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value.strip()):
        return None
    try:
        return date.fromisoformat(value.strip())
    except ValueError:
        return None


def norm(text):
    text = unicodedata.normalize("NFKC", str(text or "")).casefold()
    return " ".join(re.findall(r"\w+", text))


def slugify(text, limit=60):
    """ASCII slug. When letters are lost or cut, a hash keeps it unique."""
    raw = norm(text)
    ascii_text = unicodedata.normalize("NFKD", raw).encode("ascii", "ignore").decode()
    slug = "-".join(re.findall(r"[a-z0-9]+", ascii_text))
    base = "".join(c for c in unicodedata.normalize("NFKD", raw) if not unicodedata.combining(c))
    if len(slug) > limit or any(ord(c) > 127 for c in base) or not slug:
        slug = f"{slug[:limit].rstrip('-') or 'x'}-{hashlib.sha1(raw.encode()).hexdigest()[:6]}"
    return slug


def is_web_url(value):
    if not isinstance(value, str) or re.search(r"[\s<>\"']", value):
        return False
    try:
        parts = urlsplit(value)
    except ValueError:
        return False
    return parts.scheme in ("http", "https") and bool(parts.hostname)


def clean_url(url):
    """Comparison form: no fragment, no tracking parameters, no trailing slash."""
    p = urlsplit(url.strip())
    query = [(k, v) for k, v in parse_qsl(p.query, keep_blank_values=True)
             if not k.lower().startswith("utm_") and k.lower() not in ("fbclid", "gclid")]
    return urlunsplit(("https", p.netloc.lower().removeprefix("www."),
                       p.path.rstrip("/"), urlencode(query), ""))


def _try_lock(handle):
    try:
        if os.name == "nt":
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return False
    return True


_threads = {}  # lock file -> [thread lock, how many times this thread holds it]
_threads_guard = threading.Lock()


@contextmanager
def locked(path, wait=30):
    """Hold the data folder of `path` while reading, changing and saving it.

    One lock for the whole folder, so a change may touch several files. The
    operating system frees it when a program ends, even after a crash. The empty
    .lock file stays; deleting it while programs run would break the lock.
    """
    name = Path(path).resolve().parent / ".lock"
    name.parent.mkdir(parents=True, exist_ok=True)
    busy = UserError(f"another program is still saving in {name.parent}; try again")
    with _threads_guard:
        state = _threads.setdefault(name, [threading.RLock(), 0])
    if not state[0].acquire(timeout=wait):
        raise busy
    try:
        if state[1]:  # already ours
            yield
            return
        with open(name, "a+b") as handle:  # closing it releases the lock
            stop = time.monotonic() + wait
            while not _try_lock(handle):
                if time.monotonic() > stop:
                    raise busy
                time.sleep(0.01)
            state[1] += 1
            try:
                yield
            finally:
                state[1] -= 1
                if os.name == "nt":
                    handle.seek(0)
                    msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
    finally:
        state[0].release()


KEPT = ("sent", "rules", "followups")  # copies kept as proof: written once, by records.py only


def refuse_kept(path):
    """No tool writes over, adds to or deletes from a kept copy."""
    parts = [p.casefold().rstrip(". ") for p in Path(path).resolve().parts]
    for at in range(len(parts) - 3):
        if parts[at:at + 2] == ["documents", "applications"] and parts[at + 3] in KEPT:
            raise UserError(f"{path} is in a folder of kept copies. They are never changed; work on a draft outside it")


def write_atomic(path, text):
    path = Path(path)
    refuse_kept(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as handle:
            handle.write(text)
        for attempt in range(50):
            try:
                os.replace(tmp, path)
                break
            except PermissionError:  # Windows: somebody is reading the file this instant
                if attempt == 49:
                    raise
                time.sleep(0.02)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def read_json(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        raise UserError(f"not found: {path}") from None
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise UserError(f"cannot read {path}: {exc}") from exc


def run(main):
    utf8_output()
    try:
        return main()
    except UserError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
