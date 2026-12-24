"""PDF checks. The samples are built here, because no .pdf file may be kept in this project."""
import contextlib
import io
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import check_pdf, report  # noqa: E402,E401

ENGLISH = ["Invented Student", "invented@example.org"] + ["I built a small appointment system for a clinic in my town."] * 6
BANGLA = ["invented@example.org"] + ["আমি বাংলাদেশ থেকে কম্পিউটার বিজ্ঞান পড়তে চাই। আমার প্রকল্পটি একটি ক্লিনিকের জন্য।"] * 8


def stream(data, extra=""):
    packed = zlib.compress(data)
    return f"<< /Filter /FlateDecode /Length {len(packed)} {extra}>>\nstream\n".encode() + packed + b"\nendstream"


def pdf(pages, mapped=True, encrypted=False, content_after=""):
    """A small PDF like a browser makes: two-byte glyph numbers and a table back to letters."""
    letters = sorted({c for page in pages for line in page for c in line}) or ["a"]
    code = {c: n for n, c in enumerate(letters, 1)}
    table = "".join(f"<{n:04X}> <{c.encode('utf-16-be').hex().upper()}>\n" for c, n in code.items() if mapped)
    cmap = f"begincmap\n1 begincodespacerange <0000> <FFFF> endcodespacerange\n{len(code)} beginbfchar\n{table}endbfchar\nendcmap"
    objects = {1: b"<< /Type /Catalog /Pages 2 0 R >>", 3: b"<< /Type /Font /Subtype /Type0 /Encoding /Identity-H /ToUnicode 4 0 R >>",
               4: stream(cmap.encode())}
    kids = []
    for number, lines in enumerate(pages):
        page, content = 5 + 2 * number, 6 + 2 * number
        body = "BT /F1 12 Tf 1 0 0 1 50 780 Tm\n" + "".join(f"0 -16 Td <{''.join(f'{code[c]:04X}' for c in line)}> Tj\n" for line in lines) + content_after + "ET"
        objects[page] = f"<< /Type /Page /Parent 2 0 R /Contents {content} 0 R >>".encode()
        objects[content] = stream(body.encode())
        kids.append(f"{page} 0 R")
    objects[2] = f"<< /Type /Pages /Count {len(kids)} /Kids [{' '.join(kids)}] /Resources << /Font << /F1 3 0 R >> >> >>".encode()
    out = b"%PDF-1.4\n" + b"".join(f"{n} 0 obj\n".encode() + objects[n] + b"\nendobj\n" for n in sorted(objects))
    return out + b"trailer\n<< /Root 1 0 R " + (b"/Encrypt 9 0 R " if encrypted else b"") + b">>\n%%EOF\n"


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)

    def file(self, data, name="sample.pdf"):
        path = self.dir / name
        path.write_bytes(data)
        return path

    def run_tool(self, data, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = check_pdf.main([str(self.file(data)), *args])
        return code, out.getvalue()

    def failed(self, data, **options):
        return [name for name, state, _ in check_pdf.check(self.file(data), **options) if state == "problem"]


class Samples(Base):
    def test_good_english_passes(self):
        code, said = self.run_tool(pdf([ENGLISH]), "--max-pages", "2")
        self.assertEqual(code, 0, said)
        self.assertIn("Not checked", said)

    def test_good_bangla_passes(self):
        self.assertEqual(self.failed(pdf([BANGLA]), max_pages=2), [])
        self.assertIn("Bangla", self.run_tool(pdf([BANGLA]))[1])  # said: letter shapes are not proven

    def test_joined_letters_stored_beside_their_shapes_are_read(self):
        """Chrome gives a joined Bangla letter a shape with no name, and writes the real letters around it."""
        word = "ক্ষমতা"
        hidden = "/Span <</ActualText <FEFF" + word.encode("utf-16-be").hex() + ">>> BDC 0 -16 Td <0F00> Tj <0F01> Tj EMC\n"
        data = pdf([ENGLISH], content_after=hidden * 40)
        texts, shown, lost, _ = check_pdf.read_pdf(data)
        self.assertEqual((texts[0].count(word), lost), (40, 0))
        self.assertEqual(self.failed(data), [])

    def test_broken_no_readable_text(self):
        for data in (pdf([[]]), pdf([ENGLISH], mapped=False)):
            self.assertIn("text", self.failed(data, contact=False))

    def test_broken_no_contact_details(self):
        data = pdf([ENGLISH[:1] + ENGLISH[2:]])
        self.assertEqual(self.failed(data), ["contact"])
        self.assertEqual(self.failed(data, contact=False), [])

    def test_broken_too_many_pages(self):
        self.assertEqual(self.failed(pdf([ENGLISH, ENGLISH]), max_pages=1), ["pages"])

    def test_broken_almost_empty_last_page(self):
        self.assertEqual(self.failed(pdf([ENGLISH, ["Thank you."]]), max_pages=3), ["last page"])

    def test_broken_too_large(self):
        self.assertEqual(self.failed(pdf([ENGLISH]), max_mb=0.0001), ["size"])

    def test_what_cannot_be_read_is_never_called_fine(self):
        for data, word in ((pdf([ENGLISH], encrypted=True), "password"), (b"not a pdf", "not a PDF"), (b"%PDF-1.4\nbroken", "could not")):
            code, said = self.run_tool(data)
            self.assertEqual(code, 2, said)
            self.assertIn(word, said)

    def test_hostile_files_end(self):
        loop = (b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n2 0 obj\n<< /Type /Pages /Kids [2 0 R] >>\nendobj\n"
                b"trailer\n<< /Root 1 0 R >>\n")
        bomb = pdf([ENGLISH]) + b"9 0 obj\n" + stream(b"0" * 60_000_000, "/Type /ObjStm /N 1 /First 4 ") + b"\nendobj\n"
        for data in (loop, bomb, b"%PDF-1.4\n" + b"<<" * 100_000, b"%PDF-1.4\n1 0 obj\n" + b"[" * 100_000):
            self.assertIn(self.run_tool(data)[0], (0, 1, 2))


class InReport(Base):
    def test_apply_is_told_about_problems_in_the_pdf_it_made(self):
        source = self.file(b"# Name\n\nHello.", "cv.md")

        def fake(_, target):
            target.write_bytes(pdf([ENGLISH[:1] + ENGLISH[2:], ["x"]]))
            return 2

        out = io.StringIO()
        original, report.make_pdf = report.make_pdf, fake
        self.addCleanup(setattr, report, "make_pdf", original)
        with contextlib.redirect_stdout(out):
            code = report.main(["doc", "--in", str(source)])
        self.assertEqual(code, 1)
        self.assertIn("contact", out.getvalue())
        self.assertIn("last page", out.getvalue())


if __name__ == "__main__":
    unittest.main()
