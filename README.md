# PDF Flattener

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

A small desktop app that turns a PDF into an **image-only PDF**: every page is
rendered to a picture (a "screenshot") and the pictures are assembled into a new
PDF. The result looks the same, but the text is no longer selectable,
searchable or copyable.

![PDF Flattener screenshot](docs/screenshot.png)

## Features

- Native desktop window (PySide6) with click-to-choose and drag-and-drop
- Renders every page with PyMuPDF at 150 / 200 / 300 / 400 DPI
- Adjustable JPEG quality (default 90)
- Keeps page count, page sizes and orientation (portrait/landscape) unchanged
- Password-protected PDFs: prompts for the password
- Runs in the background with a progress bar and Cancel button
- Pop-up dialog when finished, with **Open PDF** and **Open Folder** buttons
- Verifies the output: same page count and **zero extractable text**
- Output defaults to `<name>_flat.pdf` next to the original (never overwrites it)
- Writes atomically, so a cancelled or failed run leaves no broken file behind

## Requirements

- Python 3.10+ (tested on 3.14)
- Linux with a graphical session (Wayland or X11) for the launcher script;
  the app itself runs anywhere PySide6 does

## Installation

```bash
git clone https://github.com/oldercodergithub/pdf-flattener.git
cd pdf-flattener
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

## Usage

```bash
.venv/bin/python app.py
```

You can also pass a PDF directly: `.venv/bin/python app.py file.pdf`.

1. Drop a PDF onto the window (or click the drop area to choose one).
2. Pick the image quality and, if you like, a different output file.
3. Press **Flatten PDF**. When it finishes, a dialog lets you open the result
   or its folder.

## Install in the app launcher (Linux / GNOME)

```bash
./scripts/install_desktop.sh
```

This installs the icon into `~/.local/share/icons/hicolor` and creates
`~/.local/share/applications/com.mahakan.PdfFlattener.desktop`, so
**PDF Flattener** appears in the GNOME app grid and in Activities search.
You can then pin it to the dock or drag it to the desktop.

## How it works

For each page, `flatten.py` asks MuPDF (via PyMuPDF) to rasterize the page at
the chosen DPI, encodes it as JPEG, and inserts that image onto a new page of
the same physical size. After saving, the output is re-opened and checked:
page count must match and `page.get_text()` must be empty for every page.

## Project layout

| File | Purpose |
| --- | --- |
| `flatten.py` | Core logic: rasterize pages, build image-only PDF, verify output |
| `app.py` | PySide6 GUI |
| `make_icon.py` | Generates the app icon (`assets/icon-*.png`, `assets/icon.svg`) |
| `scripts/install_desktop.sh` | Installs the launcher entry and icons |
| `assets/` | App icons |
| `docs/` | README screenshot |

## Quick test from the command line

```bash
.venv/bin/python - <<'EOF'
import pymupdf
from flatten import flatten_pdf

doc = pymupdf.open()
page = doc.new_page()
page.insert_text((72, 100), "Selectable text")
doc.save("demo.pdf")

result = flatten_pdf("demo.pdf", dpi=200, jpg_quality=90)
out = pymupdf.open(result.output_path)
print("pages:", out.page_count, "| text left:", repr(out[0].get_text().strip()))
EOF
```

## Troubleshooting

- **`No module named 'pymupdf'` / `PySide6`** — run with `.venv/bin/python`,
  not the system `python3`.
- **Launcher missing** — run `./scripts/install_desktop.sh` again and check
  `desktop-file-validate ~/.local/share/applications/com.mahakan.PdfFlattener.desktop`.
- **Wrong icon in the dock** — the app sets `desktopFileName` to
  `com.mahakan.PdfFlattener` and the `.desktop` file has the matching
  `StartupWMClass`; after reinstalling, close and reopen the app.

## License

MIT — see [LICENSE](LICENSE).
