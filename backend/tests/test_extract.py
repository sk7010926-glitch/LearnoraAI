"""Synthetic V1 extraction and containment tests for Windows."""
import io
import threading
import unittest
import uuid
from contextlib import redirect_stderr, redirect_stdout
from unittest.mock import patch
from zipfile import ZipFile

from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from backend.app.documents import worker
from backend.app.documents.extract import MAX_BYTES, ExtractionError, extract
from backend.app.storage import guard, repository
from backend.app.storage.repository import Unit


def pdf(*pages, padding=0, encrypted=False, compressed=False):
    """Small text runs, blank pages or one inline raster pixel (None)."""
    writer = PdfWriter()
    font = DictionaryObject({NameObject("/" + k): NameObject("/" + v)
                             for k, v in (("Type", "Font"), ("Subtype", "Type1"),
                                          ("BaseFont", "Helvetica"))})
    for text in pages:
        page = writer.add_blank_page(width=612, height=792)
        if text == "":
            continue
        page[NameObject("/Resources")] = DictionaryObject({
            NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})})
        stream = DecodedStreamObject()
        if text is None:
            content = b"q 80 0 0 80 50 50 cm BI /W 1 /H 1 /CS /G /BPC 8 ID \x00 EI Q"
        elif isinstance(text, bytes):
            content = text
        else:
            content = b"BT /F1 10 Tf 30 730 Td (" + text.encode("ascii") + b") Tj ET"
        stream.set_data(content)
        page[NameObject("/Contents")] = writer._add_object(
            stream.flate_encode() if compressed else stream)
    if padding:
        writer.add_metadata({"/Subject": "A"*padding})
    if encrypted:
        writer.encrypt("synthetic")
    buf = io.BytesIO()
    writer.write(buf)
    return buf.getvalue()


def exact_pdf():
    n = MAX_BYTES - len(pdf("small", padding=1)) + 1
    raw = pdf("small", padding=n)
    return pdf("small", padding=n + MAX_BYTES - len(raw))


def docx():
    data = io.BytesIO()
    with ZipFile(data, "w") as doc:
        doc.writestr("[Content_Types].xml",
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>')
        doc.writestr("_rels/.rels",
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>')
        doc.writestr("word/document.xml",
            '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
            '<w:body><w:p><w:r><w:t>Synthetic</w:t></w:r></w:p></w:body></w:document>')
    return data.getvalue()


def report(label, stats):
    print(f"{label}: {stats.elapsed:.3f}s, peak process commit {stats.peak_commit/1048576:.2f} MiB")


class ExtractionTests(unittest.TestCase):
    def rejected(self, code, name, data, **options):
        with self.assertRaises(ExtractionError) as err:
            extract(name, data, **options)
        self.assertEqual(str(err.exception), code)

    def test_format_validation(self):
        for name in ("x.docx","x.zip","x.png","x", "x.txt.exe"):
            self.rejected("unsupported",name,docx())
        for name in (r"..\x.pdf","a/b.txt","NUL.txt","a:b.txt","x\0.txt"):
            self.rejected("invalid_name",name,b"A")
        self.rejected("type_mismatch","x.pdf",b"text")
        self.rejected("type_mismatch","x.txt",b"text",mime="application/pdf")
        for binary in (docx(), pdf("Hello"), b"MZ\0\1", b"GIF89a", b"\xff\xfeA\0"):
            with self.assertRaises(ExtractionError):
                extract("renamed.txt",binary)
        self.rejected("binary","x.txt",b"hi\x00\x01")
        self.rejected("invalid_utf8","x.txt",b"hi\xff")

    def test_empty_and_unreadable(self):
        for name in ("x.pdf","x.txt"):
            self.rejected("empty",name,b"")
        self.rejected("no_readable_text","x.txt",b"\t \n \r")
        for raw in (pdf(),pdf(""),pdf(None),pdf("    ")):
            self.rejected("no_readable_text","x.pdf",raw)

    def test_corrupt_encrypted_and_truncated(self):
        self.rejected("encrypted","x.pdf",pdf("Hidden",encrypted=True))
        valid = pdf("Test")
        for raw in (valid[:-10],b"%PDF-1.4\nbad\n%%EOF",valid+b"binary",
                    valid.replace(b"startxref",b"missingxx")):
            self.rejected("corrupt_pdf","x.pdf",raw)

    def test_nonzero_indexed_xref_accepted_and_corrupt_nonzero_rejected(self):
        # Synthetic valid PDF whose xref subsection starts at object 1 (ReportLab style)
        base = pdf("First page.", "Second page.")
        marker = b"xref\n0 "
        alt_marker = b"xref\r\n0 "
        sep = b"\n" if marker in base else b"\r\n"
        xref_pos = base.index(b"xref" + sep + b"0 ")
        trailer_pos = base.index(b"trailer", xref_pos)
        xref_lines = base[xref_pos:trailer_pos].splitlines(keepends=True)
        # Drop line 0 ('xref\n'), line 1 ('0 N\n'), and line 2 ('0000000000 65535 f \n')
        entries = xref_lines[3:]
        new_xref = b"xref" + sep + f"1 {len(entries)}".encode("ascii") + sep + b"".join(entries)
        trailer_body = base[trailer_pos:base.index(b"startxref", trailer_pos)]
        rebuilt = base[:xref_pos] + new_xref + trailer_body + b"startxref" + sep + f"{xref_pos}".encode("ascii") + sep + b"%%EOF" + sep

        result = extract("reportlab-style.pdf", rebuilt)
        self.assertEqual(result.text, "First page.Second page.")
        self.assertEqual(len(result.units), 2)

        # Corrupting an object number in a 1-indexed xref PDF must still fail strict validation
        bad = rebuilt.replace(b"1 0 obj", b"99 0 obj", 1)
        self.rejected("corrupt_pdf", "bad-nonzero.pdf", bad)

    def test_unreadable_positions_preserved(self):
        sample = pdf("One",None,"Three","","Five")
        result = extract("doc.PDF",sample,mime="application/pdf")
        self.assertEqual(result.text,"OneThreeFive")
        self.assertEqual(result.unreadable_pages,(2,4))
        self.assertEqual(result.units,(Unit(1,0,3),Unit(2,3,3,False),
            Unit(3,3,8),Unit(4,8,8,False),Unit(5,8,12)))
        self.assertEqual(extract("a.pdf",pdf("A","","B")).units[2], Unit(3,1,2))

    def test_unicode_paragraphs_and_crlf(self):
        source = "\ufeff\r\n  🌙 café\rline\r\n \t\r\n\r\nதமிழ் e\u0301  \r\n"
        result = extract("doc.TXT",source.encode(),mime="text/plain; charset=utf-8")
        a,b = "  🌙 café\nline", "தமிழ் e\u0301  "
        self.assertEqual(result.text,"\n"+a+"\n \t\n\n"+b+"\n")
        self.assertEqual(result.units,(Unit(1,1,1+len(a)),
                                      Unit(2,6+len(a),6+len(a)+len(b))))
        self.assertFalse(result.unreadable_pages)

    def test_byte_limit(self):
        raw = exact_pdf()
        self.assertEqual(len(raw),MAX_BYTES)
        stats = worker.Stats()
        self.assertEqual(extract("a.pdf",raw,stats=stats).text,"small")
        report("5 MiB PDF",stats)
        self.assertGreater(stats.peak_commit,0)
        self.assertLessEqual(stats.peak_commit,worker._MEMORY)
        with patch.object(worker, "_launch") as launch:
            self.rejected("file_limit","a.pdf",raw+b"\n")
            launch.assert_not_called()

    def test_normalized_limit(self):
        stats = worker.Stats()
        text = "x"*30000
        self.assertEqual(extract("a.txt",text.encode(),stats=stats).text,text)
        report("30000 TXT",stats)
        self.rejected("text_limit","a.txt",b"x"*30001)
        raw = ("🌕"*29998+"\r\nZ").encode()
        self.assertEqual(len(extract("a.txt",raw).text),30000)
        self.rejected("text_limit","a.txt",raw+b"Z")
        self.assertEqual(extract("a.pdf",pdf("x"*15000,"y"*15000),stats=stats).text,
                         "x"*15000+"y"*15000)
        report("30000 PDF",stats)
        self.rejected("text_limit","a.pdf",pdf(text,"Z"))

    def test_resource_intensive_and_memory(self):
        # Same small compressed PDF expands to 16 MiB of content operators.
        content = b" "* (16*1024*1024) + b"BT /F1 10 Tf 30 730 Td (ok) Tj ET"
        raw = pdf(content,compressed=True)
        del content
        stats = worker.Stats()
        self.assertLess(len(raw),65536)
        self.assertEqual(extract("x.pdf",raw,stats=stats).text,"ok")
        report("compressed PDF",stats)
        with patch.object(worker,"_MEMORY",40*1024*1024):
            self.rejected("memory_limit","x.pdf",raw,stats=stats)
            report("reduced cap",stats)
            self.assertLessEqual(stats.peak_commit,worker._MEMORY)
        self.assertEqual(extract("ok.txt",b"after").text,"after")

    def test_cancellation_and_deadline(self):
        cancel = threading.Event()
        cancel.set()
        with patch.object(worker, "_launch") as launch:
            self.rejected("cancelled","x.txt",b"x",cancel=cancel)
            launch.assert_not_called()
        original = worker._exchange
        raw = pdf(*(["synthetic"]*1800))
        for code in ("timeout","cancelled"):
            cancel.clear()
            stats = worker.Stats()
            seen = []

            def active(proc,data,signal,deadline):
                seen.append(proc)
                if code == "timeout":
                    return original(proc,data,signal,worker.monotonic()+0.45)
                timer = threading.Timer(0.45,cancel.set)
                timer.start()
                try:
                    return original(proc,data,signal,deadline)
                finally:
                    timer.join()

            with patch.object(worker,"_exchange",side_effect=active):
                self.rejected(code,"x.pdf",raw,cancel=cancel,stats=stats)
            report(code,stats)
            self.assertIsNotNone(seen[0].poll())
            self.assertTrue(seen[0].stdin.closed and seen[0].stdout.closed)
        self.assertEqual(extract("ok.txt",b"ok").text,"ok")

    def test_fail_closed_no_containment_or_storage(self):
        with patch.object(worker,"_assign",return_value=0), patch.object(worker,"_exchange") as send:
            self.rejected("containment_failed","x.txt",b"synthetic")
            send.assert_not_called()
        with patch.object(guard,"_sync_roots",return_value=None), patch.object(worker,"_launch") as launch:
            with self.assertRaises(guard.StorageDenied):
                extract("x.txt",b"x")
            launch.assert_not_called()
        with worker._SLOT:
            self.rejected("busy","x.txt",b"x")

    def test_bad_worker_result_withheld(self):
        for reply in (b'["text",[[0,6,true]]]', b'["text",[[1,2,true]]]',
                      b'["text",[]]', b'{"synthetic":"bad"}', b'incomplete'):
            with patch.object(worker, "run", return_value=reply):
                self.rejected("invalid_result","x.txt",b"good")

    def test_timeout_before_launch(self):
        with patch.object(worker,"_TIMEOUT",0), patch.object(worker,"_launch") as launch:
            self.rejected("timeout","x.txt",b"x")
            launch.assert_not_called()

    def test_inert_text_and_private_diagnostics(self):
        marker = "Synthetic-M3-Only"
        raw = (marker+" <script>alert(1)</script> https://example.invalid").encode()
        log = io.StringIO()
        with redirect_stdout(log), redirect_stderr(log):
            result = extract(marker+".txt",raw)
            self.assertEqual(result.text.encode(),raw)
            self.assertNotIn(marker,repr(result))
            self.rejected("corrupt_pdf",marker+".pdf",b"%PDF-1.4\n"+raw+b"\n%%EOF")
        self.assertEqual(log.getvalue(),"")
        self.assertEqual(raw[:len(marker)],marker.encode())

    def test_repository_roundtrip_and_no_partial_publication(self):
        name = "m2-"+uuid.uuid4().hex+".sqlite3"
        with guard.checked_root() as root, patch.object(repository,"_NAME",name):
            paths = [root/(name+suffix) for suffix in ("","-journal","-wal","-shm")]
            self.assertFalse(any(guard._exists(p) for p in paths))
            try:
                repository.startup()
                for filename, data in (("a.pdf",pdf("A","","B")),("a.txt","🌙\r\n\r\nZ".encode())):
                    result = extract(filename,data)
                    self.assertEqual(repository.list_documents(),[])
                    doc = repository.insert(filename,result.kind,result.text,result.units)
                    reader = repository.read(doc.id)
                    self.assertEqual((reader.text,reader.units),(result.text,result.units))
                    repository.begin_delete(doc.id,1)
                    repository.finish_delete(doc.id)
                self.rejected("text_limit","x.pdf",pdf("ok","x"*30000))
                with self.assertRaisesRegex(repository.RepositoryError,"text_limit"):
                    repository.insert("x.txt","txt","x"*30001,[Unit(1,0,30001)])
                self.assertEqual(repository.list_documents(),[])
                repository.insert("x.txt","txt","x"*30000,[Unit(1,0,30000)])
            finally:
                for p in paths[::-1]:
                    if guard._exists(p):
                        self.assertFalse(p.is_junction() or p.is_symlink())
                        p.unlink()
