# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Overview

LAN-only image viewer: a Flask server (`server.py`) on the PC serves images from user-selected local folders to a single-page browser UI (`index.html`) used on iPad/Android/PC. It also receives images pushed from the Android app "Nightdrop" (`receiver.py`). No build step, no test suite, no linter config. Dependencies: Flask, optionally waitress, Pillow for previews (`requirements.txt`; without Pillow the server still runs and serves originals). User-facing text, comments, and README are in Japanese.

## Commands

Primary target is Windows/PowerShell (per README):

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe server.py   # http://127.0.0.1:5000 (binds 0.0.0.0:5000)
```

On macOS/Linux: `python3 -m venv .venv && .venv/bin/pip install -r requirements.txt && .venv/bin/python server.py`. `server.py` uses waitress if importable, else Flask's dev server. `python convert.py [--estimate] [--force] [--clean] [--workers N]` batch-converts previews (see Architecture); it can run while the server is running. Before converting it prints the free space of the preview dir's drive and the space needed (ratio from existing previews if there are at least `ESTIMATE_SAMPLE`, else from encoding that many random images in memory), and refuses to start if it will not fit unless `--force`; `--estimate` stops after printing.

Config comes from `.env` next to `server.py`, loaded by `config.py` (see `.env.example`; real env vars take precedence): `VIEWER_UPLOAD_TOKEN`, `VIEWER_LIBRARY_DIR`, `VIEWER_DATA_DIR`, `VIEWER_MAX_UPLOAD_MB`, `VIEWER_HOST`, `VIEWER_PORT`, `VIEWER_PREVIEW_FORMAT` (`webp` default / `jpeg` / empty = off), `VIEWER_PREVIEW_QUALITY` (85), `VIEWER_PREVIEW_DIR` (default `<data dir>/preview`). The upload endpoints return 503 if the token is unset. The receive folder (`VIEWER_LIBRARY_DIR`, called `LIBRARY_DIR` / "library" in code) defaults to `~/Pictures/Nightdrop`, outside the repo; `~` is expanded and relative paths resolve against the `server.py` folder.

For ad-hoc verification, copy `server.py`/`receiver.py`/`config.py`/`preview.py`/`convert.py`/`index.html` to a temp dir, set `VIEWER_LIBRARY_DIR` to a temp path (otherwise it writes into the real `~/Pictures/Nightdrop`), and use `server.app.test_client()` there, since the server writes `folders.json` and `data/` (including `data/preview/`) next to itself. `../Nightdrop/tool/flask_integration_test.sh` runs the app's integration tests against a temp copy of this server.

## Architecture

- **Index-based image addressing.** The server holds a global `IMAGE_LIST` (absolute paths, guarded by `IMAGE_LOCK`). The client never sees image paths: `/api/images`, `/api/rescan`, `POST /api/folders` return `{count, indices}`, the client shuffles `indices` (`resetIndices` in `index.html`) and fetches `/api/image/<index>`. Indices must stay stable between rescans, so: received images are *appended*, and deleted images are set to `None` (excluded from `indices`, 404 on fetch). A rescan rebuilds the list and invalidates all indices.
- **Folder config** persists in `folders.json` (gitignored; machine-specific absolute paths). `scan_images` (in `config.py`) skips dot-directories, which is what hides `.incoming` and `.trash` inside the receive folder.
- **Previews** (`preview.py`, `convert.py`): PNG/BMP are converted to WebP or JPEG and stored flat in the preview dir; `/api/image/<index>` serves the preview instead of the original (`Previews.lookup`). Originals are never modified.
  - File name = first 32 hex chars of SHA-256 over (`normcase(realpath)`, `st_mtime_ns`, `st_size`, format, quality), so a replaced original or changed settings simply produce a new name. The server and `convert.py` must compute the same key: both get paths from `config.scan_images`.
  - Only lossless sources (`SOURCE_EXTENSIONS`) are converted; JPEG/WebP/AVIF would not shrink and GIF would lose animation. A preview that is not smaller than the original is kept (so it is not retried) but the original is served.
  - On a miss the server serves the original and queues the file on one daemon thread (deduplicated by `_pending`). `convert.py` does the bulk with a `ProcessPoolExecutor`, skips existing previews, and stops promptly on Ctrl+C. Writes go to a `*.tmp` name and are `os.replace`d in, so a half-written preview is never served.
  - `convert.py --clean` deletes only names matching `PREVIEW_NAME`, and skips cleaning entirely if any configured folder is missing (e.g. an unmounted USB drive), so a misconfigured preview dir or a missing drive cannot wipe files.
  - Viewer delete removes the preview too (key computed before the original is moved).
  - `convert.py` must not import `server.py`: creating the `Receiver` deletes `.part` files of uploads in progress. Shared settings and scanning live in `config.py`, which has no side effects beyond loading `.env`.
- **Folder picker** (`/api/browse`, `/api/special-folders`) browses the server's filesystem. Special folders always include the receive folder; Pictures/Downloads only on Windows.
- **Nightdrop receiving** (`receiver.py`, routes `/api/health`, `/api/upload` in `server.py`):
  - Auth: `Authorization: Bearer <VIEWER_UPLOAD_TOKEN>`, compared with `hmac.compare_digest`.
  - Response contract is the `status` field, mapped to HTTP codes by `STATUS_HTTP`. `saved` / `duplicate` / `deleted` mean the app marks the image as sent; anything else means the app retries. Don't change these names without coordinating with the app.
  - Write path: stream to `<receive folder>/.incoming/*.part` while hashing → verify size, SHA-256, magic bytes → under a lock, reserve a unique name with `O_EXCL` (`name (2).ext` on collision) → `os.replace` → `os.utime` from `modified_at` (epoch ms) → insert into SQLite. Leftover `.part` files are removed on startup.
  - Dedup/tombstones: `data/nightdrop.db` table `images(sha256 PK, state stored|deleted, ...)`. Dedup is by hash only, regardless of batch. Images already in the receive folder that were not received through the API are not in the DB.
  - Viewer delete (`POST /api/image/<index>/delete`) moves the file to `<receive folder>/.trash/YYYY-MM-DD/` and upserts `state=deleted`, so a re-send returns `deleted`. This works for any viewed image, not only received ones.
  - Log: `data/upload.log`, tab-separated (time, status, batch, filename, sha256, remote, detail).
- **Frontend** is a single self-contained `index.html` (inline CSS + vanilla JS, no CDN/framework). Stacked `.img-slot`s form a ring (`slots[0]` = shown on top, `slots[1..]` = the next images, decoded and painted underneath once they arrive): `nextImage` fades `slots[0]` out to reveal `slots[1]` (`startFade`), then rotates the ring (`finishFade`) and preloads into the last slot. If `slots[1]` has not arrived yet, the tap sets `pending`: the current image stays on screen with a spinner (`#waiting`, placed at the tap/swipe point by `placeWaiting`; centered when the wait did not start from a tap on the image) and the fade starts when `slots[1]` is ready. Taps while `pending` only bump the spinner; they do not advance further or abort the download, because throwing away a half-downloaded image only makes the wait longer. `showCurrent` (rescan, folder apply, delete) also keeps the current image on screen and loads into `slots[1]`. The slideshow (`autoNext`) skips ticks until `slots[1]` is ready. `loadSlot` downloads with `fetch` + `AbortController`, one image at a time (each waits for the previous slot's `loaded`), then shows it from a blob URL. `deleteCurrent` deletes the image on screen (`visibleSlot().index`), not `indices[cursor]`. Things to keep: (1) decode at preload time (`loadSlot`), never on tap, or every tap lags by the decode time; (2) never move an image to another slot at the end of a fade, or the previous image flashes back; (3) only start a fade once `slots[1]` is ready, or the screen goes black between images. `resetIndices` / `deleteCurrent` call `cancelTransition` before showing a new image.

## Security constraints to preserve

- Viewer endpoints (browse, folders, delete) have no auth by design; intended for a trusted LAN only. Only the upload/health endpoints require the token.
- `Flask(__name__, static_folder=None)` is deliberate: do not enable static serving of the project directory (would expose `.git`, `folders.json`, `.env`, `data/`). Serve files only via explicit routes. Previews are served only through `/api/image/<index>`, never by file name.
- Batch names are validated with a whitelist (`BATCH_PATTERN`) plus an `is_within` check against the library; filenames are reduced to a basename and sanitized for Windows. Keep both layers.
