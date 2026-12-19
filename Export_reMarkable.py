"""Make a single ZIP from a reMarkable connected by USB. Python 3.9+, no packages.

Run the file for a folder picker, or use
    py Export_reMarkable.py --out "C:\\Backups"
Options for command-line use include --pdf-only and --notebooks-only.

This reads the tablet's local USB interface with GET requests only. It makes
no cloud connections. To sync a ZIP, choose your own local OneDrive folder.
Exports cover items listed under My files. They exclude Trash and anything
the tablet cannot list. Keep the tablet awake and avoid edits during export.
See https://support.remarkable.com/s/article/Importing-and-exporting-files
and https://remarkable.guide/tech/usb-web-interface.html for the interface.
"""
import argparse
import csv
from datetime import datetime
import hashlib
import http.client
import io
import json
import os
from pathlib import Path
import queue
import re
import shutil
import sys
import tempfile
import threading
import time
import unicodedata
import zipfile
import zlib

USB = "10.11.99.1"
GUID = re.compile(r"[a-fA-F0-9]{8}(?:-[a-fA-F0-9]{4}){3}-[a-fA-F0-9]{12}")
RESERVED = re.compile(r"(?i)^(?:CON|PRN|AUX|NUL|COM[0-9¹²³]|LPT[0-9¹²³]|CONIN\$|CONOUT\$|desktop\.ini|\.lock)(?:\.|$)")


def transfer(endpoint, stream, timeout):
    """Direct USB only. Do not follow redirects or use a proxy."""
    connection = http.client.HTTPConnection(USB, 80, timeout=6)
    try:
        connection.connect()
        connection.sock.settimeout(timeout)
        connection.request("GET", endpoint, headers={"Connection": "close"})
        response = connection.getresponse()
        if response.status != 200:
            raise ValueError(f"Tablet returned HTTP {response.status}")
        expected = response.length
        shutil.copyfileobj(response, stream, 256 * 1024)
        if expected is not None and stream.tell() != expected:
            raise ValueError("Transfer ended early")
        stream.seek(0)
    finally:
        connection.close()


def retrieve(paths, stream, kind):
    """Retry supported USB URL variants and validate each response before archiving."""
    for attempt, endpoint in enumerate(paths):
        if attempt:
            time.sleep(0.6)
        stream.seek(0)
        stream.truncate()
        try:
            transfer(endpoint, stream, 30 if kind == "list" else 300)
            if kind == "list":
                items = json.load(stream)
                if not isinstance(items, list) or not all(isinstance(x, dict) for x in items):
                    raise ValueError("Unexpected folder listing")
                return items
            if kind == "pdf":
                if not stream.read(8).startswith(b"%PDF-"):
                    raise ValueError("The tablet did not return a PDF")
                size = stream.seek(0, os.SEEK_END)
                stream.seek(max(0, size - 4096))
                if b"%%EOF" not in stream.read():
                    raise ValueError("Incomplete PDF")
            else:
                with zipfile.ZipFile(stream) as native:
                    if not any(x.endswith(".content") for x in native.namelist()) or native.testzip():
                        raise ValueError("Invalid native document")
            stream.seek(0)
            return
        except (OSError, http.client.HTTPException, ValueError, zipfile.BadZipFile,
                RuntimeError, EOFError, zlib.error) as err:
            problem = str(err)
    raise ValueError(problem)


def clean(title):
    """Return a single archive path component suitable for Windows and OneDrive."""
    value = unicodedata.normalize("NFC", str(title))
    value = re.sub(r'[\x00-\x1f\x7f<>:"/\\|?*#%\u202a-\u202e\u2066-\u2069]', "_", value)
    value = re.sub("(?i)_vti_", "_vti-", value.strip(" .")) or "Untitled"
    if RESERVED.match(value) or value.startswith("~$"):
        value = "_" + value
    return value.encode("utf-16-le")[:120].decode("utf-16-le", "ignore").rstrip(" .") or "Untitled"


def inventory(report, notebooks_only):
    """Walk My files once per folder and reserve case-insensitive output paths."""
    rows, folders, issues, skipped = [], [], [], 0
    pending = [("", "", [])]
    seen = set()
    used = {"long paths"}

    def unique(parent, title, ident):
        stem = clean(title)
        if len((parent + stem).encode("utf-16-le")) > 290:
            parent = "Long paths/" + ident[:8] + "/"
        name, number = parent + stem, 1
        while any((name + ext).casefold() in used for ext in ("", ".pdf", ".rmdoc")):
            number += 1
            name = f"{parent}{stem} ({number})"
        used.update((name + ext).casefold() for ext in ("", ".pdf", ".rmdoc"))
        return name

    while pending:
        folder, parent, titles = pending.pop()
        report(f"Scanning folders   |   {len(rows)} documents found", 0, 0)
        url = "/documents/" + folder
        try:
            listing = retrieve([url, url + "/" if folder else url], io.BytesIO(), "list")
        except ValueError as exc:
            if not folder:
                raise ValueError("Cannot list the tablet. Connect a USB data cable, unlock the tablet and enable USB web interface in Storage. Check http://10.11.99.1 in your browser.\n\n" + str(exc)) from exc
            issues.append(f"Folder unreadable   {parent}   {exc}")
            continue
        for item in listing:
            ident = str(item.get("ID") or item.get("id") or "")
            if (ident.lower() == "trash" or (item.get("Parent") or item.get("parent")) == "trash"
                    or item.get("deleted") is True or item.get("Deleted") is True):
                continue
            title = str(item.get("VisibleName") or item.get("VissibleName") or item.get("visibleName") or ident)
            typ = item.get("Type") or item.get("type")
            file_type = str(item.get("fileType") or item.get("FileType") or "unknown").lower()
            if not GUID.fullmatch(ident) or typ not in ("DocumentType", "CollectionType"):
                issues.append("Unrecognized entry   " + parent + clean(title))
                continue
            if ident.lower() in seen:
                issues.append("Repeated identifier   " + parent + clean(title))
                continue
            seen.add(ident.lower())
            original = titles + [title]
            if typ == "CollectionType":
                name = unique(parent, title, ident) + "/"
                folders.append({"source": original, "path": name, "id": ident})
                pending.append((ident, name, original))
            elif notebooks_only and file_type in ("pdf", "epub"):
                skipped += 1
            else:
                stem = re.sub(r"(?i)\.(pdf|rmdoc|epub)$", "", title)
                rows.append({"source": original, "path": unique(parent, stem, ident),
                             "id": ident, "type": file_type, "modified": item.get("ModifiedClient"),
                             "files": {}, "errors": {}})
    if not rows:
        raise ValueError("No documents found for the selected scope. No ZIP was saved. " + " ".join(issues[:2]))
    return rows, folders, issues, skipped


def csv_index(rows):
    table = io.StringIO(newline="")
    writer = csv.writer(table)
    writer.writerow(["Original name", "Type", "Modified", "PDF", "Native copy", "Errors", "Document ID"])
    for row in rows:
        cells = [row["source"][-1], row["type"], row["modified"] or "",
                 row["files"].get("pdf", {}).get("path", ""),
                 row["files"].get("rmdoc", {}).get("path", ""),
                 " | ".join(row["errors"].values()), row["id"]]
        writer.writerow([("'" if str(c).lstrip().startswith(("=", "+", "-", "@")) else "") + str(c)
                         for c in cells])
    return table.getvalue().encode("utf-8-sig")


def export(destination, native=True, notebooks_only=False, report=lambda *args: None):
    """Save one checked archive and return its path, summary and partial status."""
    folder = Path(destination).expanduser().resolve()
    if not folder.is_dir():
        raise ValueError("Choose an existing destination folder.")
    now = datetime.now().astimezone()
    rows, dirs, issues, skipped = inventory(report, notebooks_only)
    formats = {"pdf": "PDF"}
    if native:
        formats["rmdoc"] = "Native"
    total = len(rows) * len(formats)
    done = 0
    with tempfile.TemporaryDirectory(prefix="rm_export_", dir=folder) as tmp:
        work = Path(tmp) / "building.part"
        with zipfile.ZipFile(work, "x", compression=zipfile.ZIP_DEFLATED, compresslevel=2) as packed:
            for directory in dirs:
                for section in formats.values():
                    packed.writestr(section + "/" + directory["path"], b"")
            for i, row in enumerate(rows, 1):
                prefix = "/download/" + row["id"] + "/"
                for kind, section in formats.items():
                    report(f"{i} of {len(rows)}   |   {kind.upper()}   |   {row['path']}", done, total)
                    done += 1
                    with tempfile.TemporaryFile(dir=tmp) as data:
                        endpoints = ["pdf", "placeholder", "pdf"] if kind == "pdf" else ["rmdoc", "rmdoc"]
                        try:
                            retrieve([prefix + s for s in endpoints], data, kind)
                        except ValueError as exc:
                            row["errors"][kind] = str(exc)
                            issues.append(f"{kind.upper()}   {row['path']}   {exc}")
                            continue
                        path = section + "/" + row["path"] + "." + kind
                        digest = hashlib.sha256()
                        with packed.open(path, "w", force_zip64=True) as output:
                            for block in iter(lambda: data.read(256 * 1024), b""):
                                digest.update(block)
                                output.write(block)
                        row["files"][kind] = {"path": path, "sha256": digest.hexdigest()}
            saved = sum(bool(row["files"]) for row in rows)
            if not saved:
                raise ValueError("No documents could be copied. No ZIP was saved.\n" + "\n".join(issues[:3]))
            counts = [f"{sum(k in r['files'] for r in rows)} {s} files" for k, s in formats.items()]
            summary = (
                f"{saved} of {len(rows)} listed documents copied in at least one format.\n"
                + "   |   ".join(counts)
                + f"\nIssues found  {len(issues)}   |   Imports excluded by selection  {skipped}"
            )
            manifest = {"created": now.isoformat(), "formats": list(formats), "notebooks_only": notebooks_only,
                        "excluded_imports": skipped, "folders": dirs, "documents": rows, "issues": issues}
            packed.writestr("Index.csv", csv_index(rows))
            packed.writestr("Manifest.json", json.dumps(manifest, indent=2, ensure_ascii=False).encode("utf-8"))
            packed.writestr("Report.txt", "reMarkable USB export\n" + now.isoformat() + "\n\n" + summary +
                            "\n\nOpen the PDF folder to read notes. Native copies, when requested and available, "
                            "are in Native. Index.csv lists file paths. Manifest.json records original folder names "
                            "and checksums. Only files visible over USB are included. Long paths may be shortened. "
                            "This archive is unencrypted. Keep it private.\n\n" + "\n".join(issues))
        report("Verifying the ZIP and file list…", total, total)
        with zipfile.ZipFile(work) as check:
            expected = {d["path"] for row in rows for d in row["files"].values()}
            actual = [n for n in check.namelist() if n.endswith((".pdf", ".rmdoc"))]
            if len(actual) != len(expected) or expected != set(actual) or check.testzip() is not None:
                raise ValueError("The ZIP did not pass verification. No ZIP was saved.")
        stem = now.strftime("reMarkable_%Y-%m-%d_%H%M%S") + ("_PARTIAL" if issues else "")
        for n in range(1, 10000):
            target = folder / (stem + (f"_{n}" if n > 1 else "") + ".zip")
            try:
                target.touch(exist_ok=False)
            except FileExistsError:
                continue
            try:
                os.replace(work, target)
            except OSError:
                target.unlink()
                raise
            return target, summary, bool(issues)
        raise FileExistsError("Choose a different destination folder.")


def window(options):
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk
    root = tk.Tk()
    root.title("reMarkable  •  USB export")
    root.resizable(True, True)
    frame = ttk.Frame(root, padding=24)
    frame.pack(fill="both", expand=True)
    ttk.Label(frame, text="Export your notes to one ZIP", font=("Segoe UI", 16, "bold")).pack(anchor="w")
    ttk.Label(frame, text="Connect the tablet by USB, unlock it and open Settings → Storage.\n"
              "Turn on USB web interface. Keep the tablet awake during the export.\n"
              "Choose a local folder or a private OneDrive folder for your ZIP.",
              justify="left", padding=(0, 12, 0, 12)).pack(anchor="w")
    originals = tk.BooleanVar(value=not options.pdf_only)
    imports = tk.BooleanVar(value=not options.notebooks_only)
    choices = [ttk.Checkbutton(frame, text="Include native .rmdoc copies alongside PDFs", variable=originals),
               ttk.Checkbutton(frame, text="Include imported PDFs and e-books that may contain notes", variable=imports)]
    for widget in choices:
        widget.pack(anchor="w", pady=2)
    label = tk.StringVar(value="Reads My files over USB. Trash is excluded.")
    bar = ttk.Progressbar(frame, length=475)
    bar.pack(fill="x", pady=(16, 6))
    ttk.Label(frame, textvariable=label, wraplength=465, justify="left").pack(anchor="w")
    events = queue.Queue()
    active = False

    def worker(dest, with_native, only_notes):
        try:
            result = export(dest, with_native, only_notes, lambda *values: events.put(("update", values)))
            events.put(("result", result))
        except Exception as exc:
            events.put(("error", str(exc)))

    def start():
        nonlocal active
        dest = filedialog.askdirectory(parent=root, title="Save the ZIP in this folder", mustexist=True)
        if not dest:
            return
        active = True
        for widget in choices + [button]:
            widget.state(["disabled"])
        bar["value"] = 0
        label.set("Connecting to the tablet…")
        threading.Thread(target=worker, args=(dest, originals.get(), not imports.get())).start()

    def poll():
        nonlocal active
        while not events.empty():
            kind, result = events.get()
            if kind == "update":
                status, count, total = result
                label.set(status)
                bar["value"] = 100 * count / max(total, 1)
                continue
            active = False
            for widget in choices + [button]:
                widget.state(["!disabled"])
            if kind == "error":
                label.set("Export stopped. Check the tablet and try again.")
                messagebox.showerror("Export stopped", result, parent=root)
            else:
                target, summary, partial = result
                label.set(("Partial export  •  " if partial else "Verified  •  ") + target.name)
                notice = messagebox.showwarning if partial else messagebox.showinfo
                notice("Partial export" if partial else "Export complete",
                       summary + ("\nSee Report.txt for details." if partial else "") +
                       "\n\n" + str(target) + "\n\nYou can turn off the USB web interface now.", parent=root)
        root.after(150, poll)

    button = ttk.Button(frame, text="Choose folder and export", command=start)
    button.pack(anchor="e", pady=(16, 0))
    root.protocol("WM_DELETE_WINDOW", lambda: messagebox.showinfo("Export running", "Please wait for verification.")
                  if active else root.destroy())
    poll()
    root.mainloop()


def main():
    parser = argparse.ArgumentParser(description="Export reMarkable documents to a ZIP over USB.")
    parser.add_argument("--out", type=Path, help="Existing output folder. Omit for a desktop window.")
    parser.add_argument("--pdf-only", action="store_true", help="Skip native .rmdoc files.")
    parser.add_argument("--notebooks-only", action="store_true", help="Exclude known PDF and EPUB imports.")
    args = parser.parse_args()
    if args.out is None:
        try:
            window(args)
            return 0
        except ImportError:
            print("No tkinter installation detected. Using the command line.")
            args.out = Path(input("Destination folder for the ZIP (press Enter for this folder) ").strip().strip('"') or ".")
    # Redirected output can use legacy encodings on Windows. Keep exporting even
    # when the console cannot display a character in a notebook title.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="backslashreplace")
    path, summary, partial = export(args.out, not args.pdf_only, args.notebooks_only,
                                    lambda line, *_: print(line, flush=True))
    print(summary, path, sep="\n")
    return 2 if partial else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:
        print("Export stopped:", exc, file=sys.stderr)
        sys.exit(1)
