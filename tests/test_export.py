"""Exercise the exporter offline. All listings and document bytes are synthetic."""
import csv
from datetime import datetime
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from uuid import UUID
import zipfile

import Export_reMarkable as rm

# The exporter checks the PDF header and end marker. This small fixture models
# those bytes only. A real tablet is needed to assess fidelity and rendering.
PDF = b"%PDF-1.5\n% test stream\n%%EOF\n"


def entry(number, name, kind="notebook"):
    return {
        "ID": str(UUID(int=number)),
        "Type": "CollectionType" if kind == "folder" else "DocumentType",
        "fileType": kind,
        "VissibleName": name,  # Some firmware returns this spelling.
    }


def native(ident):
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as archive:
        archive.writestr(ident + ".content", "{}")
    return data.getvalue()


class Response(io.BytesIO):
    status = 200

    @property
    def length(self):
        return len(self.getvalue())


class ExportTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.root = entry(1, "Ideas", "folder")
        self.note = entry(2, "Design")
        self.listing = {
            "/documents/": [self.root, entry(3, "Article.pdf", "pdf")],
            "/documents/" + self.root["ID"]: [self.note],
        }
        self.responses = {}
        self.calls = []
        connection = patch.object(rm.http.client, "HTTPConnection")
        self.http = connection.start()
        self.addCleanup(connection.stop)
        client = self.http.return_value
        client.request.side_effect = self.request
        client.getresponse.side_effect = self.respond
        delay = patch.object(rm.time, "sleep")
        delay.start()
        self.addCleanup(delay.stop)

    def request(self, method, endpoint, headers):
        self.assertEqual(method, "GET")
        self.calls.append(endpoint)

    def respond(self):
        path = self.calls[-1]
        if path in self.responses:
            result = self.responses[path]
            if isinstance(result, Exception):
                raise result
            return Response(result)
        if path.startswith("/documents/"):
            key = path if path == "/documents/" else path.rstrip("/")
            return Response(json.dumps(self.listing[key]).encode())
        _, action, ident, kind = path.split("/")
        self.assertEqual(action, "download")
        self.assertIn(kind, {"rmdoc", "pdf", "placeholder"})
        return Response(native(ident) if kind == "rmdoc" else PDF)

    def test_archive_contents_checksums_and_connection(self):
        target, _, partial = rm.export(self.folder)
        self.assertFalse(partial)
        for call in self.http.call_args_list:
            self.assertEqual(call.args, ("10.11.99.1", 80))
        with zipfile.ZipFile(target) as archive:
            self.assertIsNone(archive.testzip())
            self.assertEqual(archive.read("PDF/Ideas/Design.pdf"), PDF)
            self.assertIn("Native/Ideas/Design.rmdoc", archive.namelist())
            self.assertIn("PDF/Article.pdf", archive.namelist())
            self.assertIn("Report.txt", archive.namelist())
            manifest = json.loads(archive.read("Manifest.json"))
            self.assertEqual(len(manifest["documents"]), 2)
            for doc in manifest["documents"]:
                for file in doc["files"].values():
                    digest = hashlib.sha256(archive.read(file["path"])).hexdigest()
                    self.assertEqual(digest, file["sha256"])

    def test_pdf_only_and_excluding_imports(self):
        self.listing["/documents/"].append(entry(4, "Book", "epub"))
        target, _, partial = rm.export(self.folder, native=False, notebooks_only=True)
        self.assertFalse(partial)
        with zipfile.ZipFile(target) as archive:
            manifest = json.loads(archive.read("Manifest.json"))
            self.assertEqual(manifest["excluded_imports"], 2)
            self.assertFalse(any(p.startswith("Native/") for p in archive.namelist()))
        downloads = [p for p in self.calls if p.startswith("/download/")]
        self.assertEqual(downloads, ["/download/" + self.note["ID"] + "/pdf"])

    def test_filenames_and_index(self):
        self.listing["/documents/"] = [
            entry(1, "a"), entry(2, "A"), entry(3, "../a"), entry(4, "=1+2"),
            entry(5, "NUL"), entry(6, "笔记"), entry(7, "A.pdf", "folder"),
        ]
        self.listing["/documents/" + str(UUID(int=7))] = []
        target, _, partial = rm.export(self.folder)
        self.assertFalse(partial)
        with zipfile.ZipFile(target) as archive:
            paths = archive.namelist()
            self.assertIn("PDF/A (2).pdf", paths)
            self.assertIn("PDF/笔记.pdf", paths)
            self.assertIn("PDF/_NUL.pdf", paths)
            self.assertEqual(len({p.rstrip("/").casefold() for p in paths}), len(paths))
            for name in paths:
                self.assertNotIn("..", name.split("/"))
                self.assertNotIn("\\", name)
                self.assertFalse(name.startswith("/"))
            rows = list(csv.reader(io.StringIO(archive.read("Index.csv").decode("utf-8-sig"))))
            self.assertIn("'=1+2", [row[0] for row in rows])

    def test_trash_and_deleted_items_stay_out(self):
        self.listing["/documents/"] += [
            {"ID": "trash"}, dict(entry(5, "One"), Parent="trash"),
            dict(entry(6, "Two"), deleted=True), dict(entry(7, "Three"), Deleted=True),
        ]
        rows, _, issues, _ = rm.inventory(lambda *_: None, False)
        self.assertEqual(len(rows), 2)
        self.assertFalse(issues)

    def test_repeated_folder_and_malformed_id_are_reported(self):
        self.listing["/documents/" + self.root["ID"]] += [
            self.root, dict(entry(9, "Invalid"), ID="../invalid")
        ]
        target, _, partial = rm.export(self.folder)
        self.assertTrue(partial)
        self.assertNotIn("..", "".join(self.calls))
        with zipfile.ZipFile(target) as archive:
            self.assertEqual(len(json.loads(archive.read("Manifest.json"))["issues"]), 2)

    def test_incomplete_pdf_uses_fallback(self):
        prefix = "/download/" + self.note["ID"] + "/"
        self.responses[prefix + "pdf"] = PDF[:12]
        target, _, partial = rm.export(self.folder)
        self.assertFalse(partial)
        self.assertIn(prefix + "placeholder", self.calls)
        with zipfile.ZipFile(target) as archive:
            self.assertEqual(archive.read("PDF/Ideas/Design.pdf"), PDF)

    def test_missing_native_copy_keeps_pdf_and_marks_partial(self):
        self.responses["/download/" + self.note["ID"] + "/rmdoc"] = b"Unsupported"
        target, _, partial = rm.export(self.folder)
        self.assertTrue(partial)
        self.assertIn("_PARTIAL", target.name)
        with zipfile.ZipFile(target) as archive:
            self.assertEqual(archive.read("PDF/Ideas/Design.pdf"), PDF)
            self.assertNotIn("Native/Ideas/Design.rmdoc", archive.namelist())
            self.assertIn("RMDOC", archive.read("Report.txt").decode())

    def test_unreadable_folder_is_reported(self):
        path = "/documents/" + self.root["ID"]
        for suffix in ("", "/"):
            self.responses[path + suffix] = TimeoutError("Disconnected")
        target, _, partial = rm.export(self.folder)
        self.assertTrue(partial)
        with zipfile.ZipFile(target) as archive:
            self.assertIn("Folder unreadable", archive.read("Report.txt").decode())

    def test_no_empty_archive_on_failure(self):
        self.listing["/documents/"] = [self.note]
        for kind in ("pdf", "placeholder", "rmdoc"):
            self.responses["/download/" + self.note["ID"] + "/" + kind] = b""
        with self.assertRaisesRegex(ValueError, "No documents could be copied"):
            rm.export(self.folder)
        self.assertEqual(list(self.folder.iterdir()), [])

    def test_offline(self):
        self.responses["/documents/"] = TimeoutError("Offline")
        with self.assertRaisesRegex(ValueError, "Cannot list the tablet"):
            rm.export(self.folder)
        self.assertEqual(list(self.folder.iterdir()), [])

    def test_never_overwrite_an_existing_backup(self):
        with patch.object(rm, "datetime") as clock:
            clock.now.return_value = datetime(2026, 1, 1, 9, 0)
            first, _, _ = rm.export(self.folder)
            original = first.read_bytes()
            second, _, _ = rm.export(self.folder, native=False)
            self.assertNotEqual(first, second)
            self.assertEqual(original, first.read_bytes())

    def test_rejected_archive_is_removed(self):
        with patch.object(zipfile.ZipFile, "testzip", return_value="damaged.pdf"):
            with self.assertRaisesRegex(ValueError, "did not pass verification"):
                rm.export(self.folder, native=False)
        self.assertEqual(list(self.folder.iterdir()), [])


if __name__ == "__main__":
    unittest.main()
