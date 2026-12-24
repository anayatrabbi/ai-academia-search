#!/usr/bin/env python3
"""Check a PDF before it is submitted. It reads the file and changes nothing.

  python tools/check_pdf.py FILE [--max-pages N] [--max-mb N] [--no-contact]

It checks readable text, an email address, the number of pages, the file size
and an almost empty last page. It cannot see how the page looks: open the file.

Exit 0: no problem found. 1: problems. 2: the file could not be checked.
"""
import argparse
import re
import sys
import unicodedata
import zlib
from pathlib import Path

from common import UserError, run

MAX_FILE = 50_000_000
MAX_UNPACKED = 30_000_000  # all streams together, so a small file cannot fill the memory
DEFAULT_MB = 5
FEW_LETTERS = 200  # a last page with less than this is a few lines
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)+")
TOKEN = re.compile(rb"""\s+|%[^\r\n]*|<<|>>|\[|\]|\(|<[0-9A-Fa-f\s]*>|/[^\s()<>\[\]{}/%]*|[^\s()<>\[\]{}/%]+|.""", re.S)
ESCAPES = {b"n": b"\n", b"r": b"\r", b"t": b"\t", b"b": b"\b", b"f": b"\f"}


class Name(str):
    pass


class Ref(int):
    pass


class Word(str):
    """An operator or keyword."""


def literal(data, at):
    """A (string) starting after its bracket: (bytes, where it ends)."""
    out, depth = bytearray(), 1
    while at < len(data):
        char = data[at:at + 1]
        if char == b"\\":
            after = data[at + 1:at + 4]
            octal = re.match(rb"[0-7]{1,3}", after)
            if octal:
                out.append(int(octal[0], 8) & 255)
                at += 1 + len(octal[0])
                continue
            if after[:1] not in (b"\r", b"\n"):
                out += ESCAPES.get(after[:1], after[:1])
            at += 2
            continue
        depth += {b"(": 1, b")": -1}.get(char, 0)
        if not depth:
            break
        out += char
        at += 1
    return bytes(out), at + 1


def values(data):
    """Every value and operator in a piece of PDF, in order. Never recurses."""
    stack, at = [[]], 0
    while at < len(data):
        match = TOKEN.match(data, at)
        token, at = match[0], match.end()
        if token.isspace() or token.startswith(b"%"):
            continue
        if token in (b"<<", b"["):
            if len(stack) > 50:
                raise UserError("the file is nested too deeply")
            stack.append([])
            continue
        if token in (b">>", b"]"):
            if len(stack) == 1:
                continue
            items = stack.pop()
            if token == b">>":
                value = {k: v for k, v in zip(items[::2], items[1::2]) if isinstance(k, Name)}
            else:
                value = items
        elif token == b"(":
            value, at = literal(data, at)
        elif token.startswith(b"<"):
            digits = re.sub(rb"\s", b"", token[1:-1]).decode()
            value = bytes.fromhex(digits + "0" * (len(digits) % 2))
        elif token.startswith(b"/"):
            value = Name(token[1:].decode("latin-1"))
        elif re.fullmatch(rb"[+-]?(\d+\.?\d*|\.\d+)", token):
            value = float(token) if b"." in token else int(token)
        elif token == b"R" and len(stack[-1]) >= 2 and all(type(v) is int for v in stack[-1][-2:]):
            stack[-1].pop()
            value = Ref(stack[-1].pop())
        else:
            value = Word(token.decode("latin-1"))
        stack[-1].append(value)
    return stack[0]


class Document:
    def __init__(self, data):
        self.objects, self.trailer, self.room = {}, {}, MAX_UNPACKED
        self.unread = False  # a stream in a form we do not know
        at, header = 0, re.compile(rb"(?<![\d.])(\d{1,10})\s+\d{1,5}\s+obj\b")
        while True:
            found = header.search(data, at)
            if not found:
                break
            start = found.end()
            end = data.find(b"endobj", start)
            begin = re.compile(rb">>\s*stream(\r\n|\n|\r)").search(data, start, end if end >= 0 else len(data))
            raw = None
            if begin:
                head = data[start:begin.start() + 2]
                stop = data.find(b"endstream", begin.end())
                if stop < 0:
                    break
                length = re.search(rb"/Length\s+(\d+)(?!\s+\d+\s+R)", head)
                raw = data[begin.end():begin.end() + int(length[1])] if length and int(length[1]) <= stop - begin.end() else data[begin.end():stop]
                end = data.find(b"endobj", stop)
            else:
                head = data[start:end if end >= 0 else len(data)]
            parsed = values(head)
            self.objects[int(found[1])] = (parsed[0] if parsed else None, raw)
            at = end + 6 if end >= 0 else len(data)
        for found in re.finditer(rb"trailer\s*(?=<<)", data):
            parsed = values(data[found.end():found.end() + 2000])
            if parsed and isinstance(parsed[0], dict):
                self.trailer.update(parsed[0])
        for value, raw in list(self.objects.values()):
            if isinstance(value, dict) and value.get("Type") == "XRef":
                self.trailer.update(value)
            if isinstance(value, dict) and value.get("Type") == "ObjStm" and "Encrypt" not in self.trailer:
                self.open_object_stream(value, raw)

    def open_object_stream(self, value, raw):
        body = self.unpack(value, raw)
        first, count = value.get("First"), value.get("N")
        if body is None or type(first) is not int or type(count) is not int:
            return
        numbers = [v for v in values(body[:first]) if type(v) is int][:2 * count]
        offsets = numbers[1::2] + [len(body) - first]
        for number, start, end in zip(numbers[::2], offsets, offsets[1:]):
            parsed = values(body[first + start:first + end])
            if parsed:
                self.objects.setdefault(number, (parsed[0], None))

    def unpack(self, value, raw):
        if raw is None:
            return None
        filters = self.get(value.get("Filter"))
        filters = filters if isinstance(filters, list) else [filters] if filters else []
        if filters == ["FlateDecode"]:
            unpacker = zlib.decompressobj()
            try:
                raw = unpacker.decompress(raw, self.room + 1)
            except zlib.error:
                self.unread = True
                return None
        elif filters:
            self.unread = True
            return None
        if len(raw) > self.room:
            raise UserError("the file holds more than can be checked")
        self.room -= len(raw)
        return raw

    def get(self, value):
        for _ in range(20):
            if not isinstance(value, Ref):
                return value
            value = self.objects.get(int(value), (None, None))[0]
        return None

    def dict(self, value):
        value = self.get(value)
        return value if isinstance(value, dict) else {}

    def stream(self, ref):
        if not isinstance(ref, Ref) or int(ref) not in self.objects:
            return None
        value, raw = self.objects[int(ref)]
        return self.unpack(value, raw) if isinstance(value, dict) else None

    def pages(self):
        """[(page, resources)] in reading order."""
        root = self.dict(self.trailer.get("Root"))
        if not root:
            root = next((v for v, _ in self.objects.values() if isinstance(v, dict) and v.get("Type") == "Catalog"), {})
        out, seen, waiting = [], set(), [(root.get("Pages"), {})]
        while waiting and len(out) < 2000:
            ref, inherited = waiting.pop()
            if isinstance(ref, Ref):
                if int(ref) in seen:
                    continue
                seen.add(int(ref))
            node = self.dict(ref)
            resources = self.dict(node.get("Resources")) or inherited
            kids = self.get(node.get("Kids"))
            if isinstance(kids, list):
                waiting.extend((kid, resources) for kid in reversed(kids))
            elif node:
                out.append((node, resources))
        return out


# Text

def character_map(data):
    """{glyph code: letters} from a ToUnicode table."""
    out, items = {}, []

    def text(value):
        return value.decode("utf-16-be", "replace")

    for value in values(data):
        if not isinstance(value, Word):
            items.append(value)
            continue
        if value == "endbfchar":
            out.update({int.from_bytes(a, "big"): text(b) for a, b in zip(items[::2], items[1::2]) if isinstance(a, bytes) and isinstance(b, bytes)})
        elif value == "endbfrange":
            for low, high, target in zip(items[::3], items[1::3], items[2::3]):
                if not isinstance(low, bytes) or not isinstance(high, bytes):
                    continue
                first = int.from_bytes(low, "big")
                for step, code in enumerate(range(first, min(int.from_bytes(high, "big"), first + 65535) + 1)):
                    if isinstance(target, list):
                        if step < len(target) and isinstance(target[step], bytes):
                            out[code] = text(target[step])
                    elif isinstance(target, bytes) and target:
                        last = (int.from_bytes(target[-2:], "big") + step) & 0xFFFF
                        out[code] = text(target[:-2] + last.to_bytes(2, "big"))
        items = []
    return out


def fonts(doc, resources, cache):
    """{name: (bytes for each letter, {code: letters})}"""
    out = {}
    for name, ref in doc.dict(resources.get("Font")).items():
        key = int(ref) if isinstance(ref, Ref) else (id(resources), name)
        if key not in cache:
            font = doc.dict(ref)
            wide = font.get("Subtype") == "Type0"
            table = doc.stream(font.get("ToUnicode"))
            if table is not None:
                mapping = character_map(table)
            elif not wide and font.get("Subtype") != "Type3" and (doc.get(font.get("Encoding")) in ("WinAnsiEncoding", "MacRomanEncoding")
                                                                  or "FontDescriptor" not in font):
                mapping = {code: bytes([code]).decode("cp1252", "replace") for code in range(256)}
            else:
                mapping = {}
            cache[key] = (2 if wide else 1, mapping)
        out[name] = cache[key]
    return out


def readable(letters):
    return letters and all(unicodedata.category(c) not in ("Co", "Cn", "Cs") and c != "�" and (c >= " " or c in "\t\n\r") for c in letters)


def page_text(doc, content, resources, cache, depth=0):
    """(text, glyphs shown, glyphs that are no letter)."""
    out, shown, lost = [], 0, 0
    known, font, operands = fonts(doc, resources, cache), None, []
    y = last_y = 0.0
    marks = []  # for each open marked part: the real letters written beside its shapes, or None

    def new_line():
        nonlocal last_y
        if out and abs(y - last_y) > 1:
            out.append("\n")
        last_y = y

    def show(raw):
        nonlocal shown, lost
        if not isinstance(raw, bytes):
            return
        actual = next((i for i, mark in enumerate(marks) if mark is not None), None)
        if actual is not None:  # the letters are given once, whatever shapes draw them
            if marks[actual]:
                new_line()
                out.append(marks[actual])
                marks[actual] = ""
            return
        new_line()
        width, mapping = font or (1, {})
        for i in range(0, len(raw) - width + 1, width):
            letters = mapping.get(int.from_bytes(raw[i:i + width], "big"))
            shown += 1
            if readable(letters):
                out.append(letters)
            else:
                lost += 1

    for value in values(content):
        if not isinstance(value, Word):
            operands.append(value)
            continue
        numbers = [v for v in operands if isinstance(v, (int, float))]
        if value in ("BDC", "BMC"):
            props = doc.dict(operands[-1]) if value == "BDC" and operands else {}
            actual = props.get("ActualText")
            marks.append(actual.decode("utf-16", "replace") if isinstance(actual, bytes) and actual.startswith(b"\xfe\xff") else None)
        elif value == "EMC" and marks:
            marks.pop()
        if value == "Tf" and len(operands) >= 2:
            font = known.get(operands[-2])
        elif value == "BT":
            y = 0.0
        elif value == "Tm" and len(numbers) >= 6:
            y = numbers[-1]
        elif value in ("Td", "TD") and len(numbers) >= 2:
            y += numbers[-1]
        elif value in ("T*", "'", '"'):
            y -= 14
        if value in ("Tj", "'", '"') and operands:
            show(operands[-1])
        elif value == "TJ" and operands and isinstance(operands[-1], list):
            for part in operands[-1]:
                if isinstance(part, (int, float)):
                    if part < -200:
                        out.append(" ")
                else:
                    show(part)
        elif value == "Do" and operands and depth < 5:
            ref = doc.dict(resources.get("XObject")).get(operands[-1])
            form = doc.dict(ref)
            if form.get("Subtype") == "Form":
                inner = doc.stream(ref)
                if inner is not None:
                    text, more, gone = page_text(doc, inner, doc.dict(form.get("Resources")) or resources, cache, depth + 1)
                    out.append("\n" + text)
                    shown, lost = shown + more, lost + gone
        operands = []
    return "".join(out), shown, lost


def read_pdf(data):
    """([text of each page], glyphs shown, glyphs that are no letter, something unread)."""
    if not data.startswith(b"%PDF"):
        raise UserError("this is not a PDF")
    doc = Document(data)
    if "Encrypt" in doc.trailer:
        raise UserError("the PDF is locked with a password or protection, so it could not be checked. Make it again without")
    pages, texts, shown, lost, cache = doc.pages(), [], 0, 0, {}
    if not pages:
        raise UserError("no page could be found, so the file could not be checked")
    for page, resources in pages:
        contents = page.get("Contents")
        parts = doc.get(contents)
        refs = parts if isinstance(parts, list) else [contents]
        content = b"\n".join(filter(None, (doc.stream(r) for r in refs)))
        text, more, gone = page_text(doc, content, resources, cache)
        texts.append(text)
        shown, lost = shown + more, lost + gone
    return texts, shown, lost, doc.unread


# The checks

def letters(text):
    return sum(c.isalnum() or unicodedata.category(c).startswith("M") for c in text)


def check(path, max_pages=None, max_mb=DEFAULT_MB, contact=True):
    """[(check, "ok" | "problem" | "not checked", sentence)]. Raises UserError when the file cannot be read."""
    path = Path(path)
    try:
        size = path.stat().st_size
        if size > MAX_FILE:
            raise UserError(f"the file is over {MAX_FILE // 1_000_000} MB, so it was not read")
        data = path.read_bytes()
    except OSError as exc:
        raise UserError(f"cannot read {path}: {exc}") from exc
    try:
        texts, shown, lost, unread = read_pdf(data)
    except UserError:
        raise
    except Exception as exc:  # a broken file can fail in many ways; never call it fine
        raise UserError(f"the PDF is damaged, so it could not be checked ({type(exc).__name__})") from exc
    out, text = [], "\n".join(texts)

    def add(name, ok, good, bad):
        out.append((name, "ok" if ok else "problem", good if ok else bad))

    add("text", letters(text) >= 30 and lost <= shown * 0.05 and not (unread and not text), f"the text can be read ({letters(text)} letters)",
        "the text cannot be read by a computer: it may be a picture or a scan, or the font is not stored properly")
    if contact:
        add("contact", bool(EMAIL.search(text)), "an email address is there", "no email address was found: add your contact details")
    add("pages", not max_pages or len(texts) <= max_pages, f"{len(texts)} page(s)" + (f", limit {max_pages}" if max_pages else ""),
        f"{len(texts)} pages, the limit is {max_pages}")
    mb = size / 1_000_000
    add("size", mb <= max_mb, f"{mb:.2f} MB, limit {max_mb:g}", f"{mb:.2f} MB, over the limit of {max_mb:g} MB")
    if len(texts) > 1:
        add("last page", letters(texts[-1]) >= FEW_LETTERS, "the last page is used", "the last page is almost empty: shorten the text or move lines up")
    if not max_pages:
        out.append(("page limit", "not checked", "no page limit was given"))
    if re.search(r"[ঀ-৿]", text):
        out.append(("Bangla", "not checked", "joined letters and their order cannot be checked here. Read the Bangla on every page"))
    if unread:
        out.append(("parts", "not checked", "some parts of the file are stored in a way this tool cannot open"))
    out.append(("looks", "not checked", "how it looks (letter shapes, line breaks, pictures). Open it and look at every page"))
    return out


def report_lines(results):
    words = {"ok": "ok", "problem": "PROBLEM", "not checked": "Not checked"}
    return [f"{words[state]}: {name}: {sentence}" for name, state, sentence in results]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("file", type=Path)
    parser.add_argument("--max-pages", type=int)
    parser.add_argument("--max-mb", type=float, default=DEFAULT_MB)
    parser.add_argument("--no-contact", action="store_true", help="do not ask for an email address")
    args = parser.parse_args(argv)
    try:
        results = check(args.file, args.max_pages, args.max_mb, not args.no_contact)
    except UserError as exc:
        print(f"NOT CHECKED: {exc}")
        return 2
    print("\n".join(report_lines(results)))
    return 1 if any(state == "problem" for _, state, _ in results) else 0


if __name__ == "__main__":
    sys.exit(run(main))
