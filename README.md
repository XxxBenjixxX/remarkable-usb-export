# reMarkable USB Export

Copy your reMarkable notebooks to **one dated ZIP** over USB. Read the PDFs on your computer, keep native `.rmdoc` copies where supported, and find a notebook by name in the included index.

You need **Python 3.9 or newer** and a **USB data cable**. The exporter runs locally, leaves the tablet unchanged and saves to a folder you choose. No subscription, cloud account or extra Python packages are required.

[First export](#first-export) · [Check the ZIP](#check-the-zip) · [OneDrive](#save-a-copy-to-onedrive) · [Partial exports](#partial-exports) · [Troubleshooting](#troubleshooting) · [Command line](#command-line)

![Exporter window with both export options selected and the Choose folder and export button ready.](docs/screenshots/02-export-options.png)

*All screenshots are simulated Windows examples with sample data. The controls and messages follow the exporter. Your computer may display different icons, paths or folder buttons.*

## First export

### 1. Download the program

1. On this repository's GitHub page, select the green **Code** button, then **Download ZIP**.
2. Extract the download. On Windows, right-click the ZIP and choose **Extract All**. On macOS, double-click it. On Linux, use your archive manager.
3. Open the extracted folder. You should see `Export_reMarkable.py` and `Export on Windows.cmd`. Keep these files together.

The GitHub ZIP contains the program. The exporter creates a **second ZIP with your notes** in the folder you choose in step 5.

### 2. Check Python

If you need Python, install a current [Python 3 release](https://www.python.org/downloads/) with Tcl/Tk support. On Linux, your distribution may offer Tk separately as `python3-tk` or `python3-tkinter`.

Open PowerShell on Windows or Terminal on macOS or Linux. Run the two checks for your system.

| System | Check for Python 3.9 or newer | Test the desktop window |
| --- | --- | --- |
| Windows | `py -3 --version` | `py -3 -m tkinter` |
| macOS or Linux | `python3 --version` | `python3 -m tkinter` |

When the small Tk test window opens, close it. On Windows, if `py` is unavailable, try `python` in place of `py -3`. You can also use the [command line](#command-line) without Tk.

### 3. Connect the tablet

1. Plug the tablet into the computer with a **USB cable that carries data**. Unlock the tablet.
2. On the tablet, open **Settings → General settings → Storage** and enable **USB web interface**. On some versions, **Storage** is directly under **Settings**.
3. On the connected computer, open <http://10.11.99.1/> in a browser. If your files appear, the USB connection is ready. Close the browser tab and leave the tablet connected.

If the page fails to load, [check the USB connection](#troubleshooting) before continuing. The exporter can only copy files the USB interface lists. It skips Trash.

### 4. Start the exporter

**On Windows**, double-click **Export on Windows.cmd** in the extracted folder. If extensions are hidden, look for **Export on Windows** with the type **Windows Command Script**. Leave the console window open while you use the exporter.

![Windows File Explorer with Export on Windows.cmd selected beside Export_reMarkable.py in the extracted program folder.](docs/screenshots/01-windows-launcher.png)

**On macOS or Linux**, open Terminal in the extracted folder. If Terminal opens elsewhere, type `cd` followed by a space, drag the extracted folder into Terminal and press Enter. Then run the following command.

```bash
python3 Export_reMarkable.py
```

### 5. Choose what to copy and where to save it

For your first run, **leave both boxes checked**. The exporter will request a PDF and a native copy for every listed document, including imported documents that may contain handwritten notes.

| What you want | Native .rmdoc copies | Imported PDFs and e-books |
| --- | --- | --- |
| PDFs and native copies of all listed documents | Checked | Checked |
| Readable PDFs of all listed documents | Unchecked | Checked |
| Notebooks in both formats | Checked | Unchecked |
| Notebook PDFs only | Unchecked | Unchecked |

Clearing the second box skips known PDF and EPUB imports, including any annotations on them. Documents of unknown type are still included.

1. Click **Choose folder and export**.
2. Select a private folder outside the program directory. The example uses `C:\Backups\reMarkable`. Use **New folder** if needed.
3. Click **Select Folder** or the equivalent button on your system. The export starts immediately.

![The Save the ZIP in this folder dialog with the reMarkable folder selected inside C drive Backups.](docs/screenshots/03-choose-folder.png)

### 6. Let the export finish

Keep the tablet awake and connected. Wait until the export finishes before editing notes. The exporter scans folders, copies the requested formats, then checks the ZIP. The controls are disabled while it works.

![The progress bar is halfway across. The exporter is copying the PDF for document 7 of 12, Projects/Garden plan.](docs/screenshots/04-in-progress.png)

A notebook can appear twice in the status line, once for **PDF** and once for **RMDOC**. Wait for the result dialog, even if the bar already looks full.

### 7. Read the result

Check **Issues found**, the PDF count and the native file count. In this example, all 12 documents were saved in both formats with zero issues.

![Export complete shows 12 documents, 12 PDF files, 12 native files, zero issues and the path to the ZIP.](docs/screenshots/05-export-complete.png)

Make a note of the file path, click **OK**, turn off **USB web interface** on the tablet and disconnect the cable. If you see **Partial export**, [check what was missed](#partial-exports).

## Check the ZIP

Open the destination folder and look for a file like `reMarkable_2026-03-14_063000.zip`. Each run saves a separate archive. Extract it to a private folder to browse the files.

![The extracted notes ZIP contains Native, PDF, Index.csv, Manifest.json and Report.txt. Report.txt is selected.](docs/screenshots/06-exported-files.png)

| Open | What to check |
| --- | --- |
| `Report.txt` | Start here. Review counts, exclusions, unreadable folders and failed downloads. |
| `Index.csv` | Search for a notebook title. The PDF and Native copy columns show its paths inside the export. |
| `PDF/` | Open a few notebooks and check recent handwriting, drawings and important annotations. |
| `Native/` | Look for the corresponding `.rmdoc` copies if requested. This folder is omitted in PDF-only mode. |
| `Manifest.json` | Find original names, folder paths, document IDs, export settings and SHA-256 checksums. |

For example, search the index for **Garden plan**. Its PDF is at `PDF/Projects/Garden plan.pdf` and its native copy is at `Native/Projects/Garden plan.rmdoc` when available.

The exporter numbers duplicate names, replaces incompatible filename characters and may move deep paths under `Long paths/`. The manifest preserves the original names.

**Keep your previous backup until you have checked the new one.** Verification checks archive integrity and compares the saved document paths with the export records. It cannot confirm that the tablet listed every document or that every page rendered correctly. The program does not restore a tablet or convert handwriting to text.

## Save a copy to OneDrive

1. After checking the archive, copy the **dated notes ZIP** into a private OneDrive folder. Leave it compressed to keep everything together.
2. Wait for OneDrive to finish syncing. Open OneDrive on the web and confirm the filename and size match the local copy.
3. Keep a local copy if you need offline access.

You can also choose a synced folder in step 5. Saving locally first keeps temporary export files out of the sync process. The ZIP is **unencrypted**, so check who has access to the destination.

## Partial exports

A filename containing `_PARTIAL` means the exporter saved some data and recorded at least one problem. **“12 of 12” counts documents with at least one saved format.** Here all 12 PDFs succeeded but one of the 12 native copies failed.

![Partial export warning showing 12 PDFs, 11 native files, one issue and a ZIP filename ending in _PARTIAL.zip.](docs/screenshots/07-partial-export.png)

1. Keep the partial ZIP and your last good backup. Open `Report.txt` to identify the folder or format that failed.
2. For a document error, look up its title in `Index.csv` and check the **Errors** column. In this example, `Projects/Garden plan` still has a readable PDF.
3. Reconnect the tablet and repeat the export after correcting the issue. If native export is unavailable and you only need PDFs, clear the native-copy box.
4. Compare the new report with the old one. Each run starts a fresh export. If no document downloads successfully, the exporter saves no ZIP.

## Troubleshooting

| Symptom | What to do |
| --- | --- |
| The browser cannot open `http://10.11.99.1/` | Unlock the tablet. Check the USB setting, connect directly to the computer and try another data cable or port. Use `http://` in the address bar. |
| The Windows launcher closes or shows an error | Extract the program ZIP first. Open PowerShell in the program folder and run `py -3 .\Export_reMarkable.py` to see the message. Repeat the Python checks in step 2. |
| No desktop window appears | Test Tk in step 2. If it is unavailable, use `--out` with an existing folder below. |
| Progress pauses on a large notebook | Keep the tablet awake while it renders pages. Wait for the result dialog. Check the report if a transfer fails. |
| A document is missing | Confirm it appears in the USB browser view. Check the imports option, the report and the index for renamed paths. |
| Native files fail but PDFs work | Check your tablet software's support for native export. Use `--pdf-only` for a reading copy. |
| The destination is unavailable or full | Choose a writable local folder with space for the archive and a temporary copy of the largest document. |

## Command line

Run commands from the extracted program folder. The following examples create a destination in your home folder and then export both formats without opening the desktop window.

**Windows PowerShell**

```powershell
$destination = Join-Path $HOME 'reMarkable-Backups'
New-Item -ItemType Directory -Force -Path $destination | Out-Null
py -3 .\Export_reMarkable.py --out "$destination"
```

**macOS or Linux**

```bash
mkdir -p "$HOME/reMarkable-Backups"
python3 Export_reMarkable.py --out "$HOME/reMarkable-Backups"
```

| Option | Effect |
| --- | --- |
| `--out FOLDER` | Save to an existing folder without the desktop window. Quote paths containing spaces. |
| `--pdf-only` | Skip native copies. |
| `--notebooks-only` | Skip known PDF and EPUB imports. |
| `--help` | Show the available arguments. |

To export just notebook PDFs, append `--pdf-only --notebooks-only` to the export command.

With `--out`, exit code `0` means complete, `1` means the export failed and `2` means a partial export or invalid command syntax. Check the printed message to distinguish the two cases. Console output contains document names.

## Privacy and support

The exporter sends read-only HTTP GET requests to `10.11.99.1` over USB. It does not send notes to a cloud service or collect analytics. Your own sync software controls any uploads.

When reporting a problem, include your operating system, Python version, tablet model, tablet software version and a redacted error message. Use a blank test notebook to reproduce the issue. Keep personal notes, archives, manifests, document IDs and unredacted logs out of public issues.

### Run the tests

From the project folder, run `py -3 -m unittest discover -s tests -v` on Windows or `python3 -m unittest discover -s tests -v` on macOS or Linux. The tests use simulated responses. Test any USB changes with a small notebook on a physical tablet as well.

### Reference links

- [reMarkable support on transferring and exporting files](https://support.remarkable.com/s/article/Importing-and-exporting-files)
- [Community documentation for the USB interface](https://remarkable.guide/tech/usb-web-interface.html)
- [Python documentation for testing Tkinter](https://docs.python.org/3/library/tkinter.html)
- [Microsoft's guide to OneDrive status icons](https://support.microsoft.com/en-us/onedrive/what-do-the-onedrive-icons-mean)

This independent project is unaffiliated with reMarkable AS.
