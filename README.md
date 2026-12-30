# BloodRewind

[![BloodPkg](https://bloodpkg.org/badge/ahmed-dev25/bloodrewind.svg)](https://bloodpkg.org/pkg/ahmed-dev25/bloodrewind/)

**Search anything you saw on your screen.** Offline. No AI model. No NPU. No account. No cloud.

**[Download for Windows · v0.1.0](https://github.com/ahmed-dev25/bloodrewind/releases/latest)** — one 1.80 MB exe, Windows 10/11 x64, no installer.

BloodRewind is a tiny Windows 10/11 tray app written in [Blood](https://blood-lang.org) 0.0.23.
Every few seconds it captures the screen, reads the text with the OCR engine built into Windows
(`Windows.Media.Ocr`) and stores it in a local SQLite FTS5 database. Press
`Ctrl+Shift+Space`, type a word you saw earlier, and get the matching screenshots back — with
timestamp, app, text snippet and thumbnail. Press `Enter` to open the original screenshot.

![BloodRewind search palette](docs/preview/palette.png)

## Features

- **Search anything you saw.** Press `Ctrl+Shift+Space`, type a word or phrase you remember, and
  matching screens appear instantly — each with a thumbnail, timestamp, app name, window title and
  the exact OCR snippet. `Enter` or a click opens the full-resolution screenshot.
- **Remembers your screen for you.** A background worker captures the primary monitor every 4
  seconds, skips unchanged or blank screens, reads the text with Windows OCR and saves each screen
  as a JPEG + searchable text in one local SQLite file.
- **Instant full-text search.** SQLite FTS5 with search-as-you-type prefix matching and relevance
  ranking: well under a millisecond on a 20,000-frame index, ~5 ms when ranking 2,000 hits. Recent
  screens are already on screen the moment the palette opens.
- **Tiny native app.** One **1.80 MB** executable written in [Blood](https://blood-lang.org) 0.0.23 —
  no Electron, no WebView, no Python, no runtime installer. Native Win32 UI, GDI capture, GDI+ JPEG,
  system `winsqlite3.dll`.
- **No AI model. No NPU. No Copilot+ PC needed.** Plain `Windows.Media.Ocr` (built into Windows
  10/11) plus SQLite FTS5 — runs on any x64 Windows 10/11 PC, including old laptops.
- **Offline and local-first by design.** No account, no cloud, no telemetry, no update pings — the
  package has no network capability at all. Everything lives in `%LOCALAPPDATA%\BloodRewind` as one
  SQLite database + plain JPEG files you can open, inspect and delete yourself.
- **Private by default.** Visible tray icon (red = recording, grey = paused), pause hotkey, and
  automatic skipping of the lock/logon screen, BloodRewind itself, and password-manager /
  private-window / online-banking titles. Automatic 7-day retention and one-command wipe.
- **Keyboard-first, tray-first.** Lives in the notification area with global hotkeys —
  `Ctrl+Shift+Space` search, `Ctrl+Shift+P` pause/resume, `Ctrl+Shift+Q` quit — plus a tray menu
  (Search screens, Pause/Resume, Open folder, Quit) and palette buttons (Pause, Open folder, Quit).
- **Tunable.** Capture interval, OCR upscale, JPEG and thumbnail quality, retention days — edit
  `settings.json` (defaults are created on first run).
- **Scriptable CLI.** `--search`, `--stats`, `--prune`, `--wipe`, `--capture-once`, `--ocr-image`,
  `--snapshot`, `--selftest`, `--version`, `--help`.
- **Blood through and through.** Oxblood palette, crimson highlights and a red drop tray icon.

## Quick start

### Requirements

- Windows 10/11 x64 (uses system `winsqlite3.dll`; OCR language pack for your display language —
  English `en-US` is present by default).
- [Blood 0.0.23](https://github.com/anomalyco/blood/releases/tag/v0.0.23) at
  `%LOCALAPPDATA%\Programs\Blood\bin\blood.exe`.
- Visual Studio 2022 Build Tools (MSVC `cl`/`lib`) + Windows SDK 10.0.26100 (C++/WinRT headers),
  LLVM/Clang 16+ (`%LOCALAPPDATA%\Programs\LLVM\bin`), PowerShell 5.1+.

### Build

```powershell
powershell -ExecutionPolicy Bypass -File scripts\build.ps1
```

This compiles `native/bridge.cpp` with MSVC into `native\bloodrewind_bridge.lib`, runs
`blood pkg fetch`, `blood check`, `blood test`, `blood lint` (advisory) and
`blood build bloodrewind.main -o dist\bloodrewind.exe`.

### Run

```powershell
.\dist\bloodrewind.exe
```

It starts in the tray and begins recording. Use your PC for a bit, then:

| Action | Hotkey |
|---|---|
| Open / close search palette | `Ctrl+Shift+Space` |
| Pause / resume capture | `Ctrl+Shift+P` |
| Quit | `Ctrl+Shift+Q` |

In the palette: type to search, `↑` / `↓` to move, `Enter` or click to open a screenshot, `Esc` to close.
Buttons: **Pause/Resume**, **Open folder**, **Quit**. Right-clicking the tray icon offers the same plus
**Open folder**.

### CLI

```
bloodrewind                         launch tray recorder + palette
bloodrewind --search "word" [-n N]  search remembered screens (exit 1 when no match)
bloodrewind --stats                 frame count, date range, DB size
bloodrewind --prune [--days N]      delete frames older than N days (default: settings.json)
bloodrewind --wipe --yes            delete every frame and screenshot
bloodrewind --capture-once          run one capture -> OCR -> store cycle
bloodrewind --ocr-image <png>       OCR a PNG and print the text (debug)
bloodrewind --snapshot <dir>        render the palette to <dir>\palette.png headlessly
bloodrewind --selftest              storage/search/prune self-check in a temp DB
bloodrewind --version | --help
```

Example:

```
> .\dist\bloodrewind.exe --search "0x8007"
2026-12-29 17:50  chrome.exe  Error 0x8007 - support thread
    …blue velvet 4821 error 0x8007 in module kernelbase.dll appears after the update…
    shots/20261229/shot_1798546839_1.jpg
```

## Data and settings

Everything lives in `%LOCALAPPDATA%\BloodRewind` (override with `BLOODREWIND_DATA`):

```
settings.json
rewind.db  (+ -wal, -shm while running)
shots\YYYYMMDD\shot_<unix>_<seq>.jpg
```

`settings.json` (created with defaults on first run; edit while the app is closed):

```json
{
  "interval_ms": 4000,
  "upscale": 2,
  "jpeg_quality": 75,
  "thumb_width": 320,
  "thumb_quality": 55,
  "retention_days": 7
}
```

- `interval_ms` 1500–60000 — capture cadence.
- `upscale` 1 or 2 — 2 pixel-doubles the frame before OCR; much better on small terminal/code fonts.
- `jpeg_quality` 30–95 — stored screenshot JPEG quality.
- `retention_days` 1–365 — frames older than this are deleted at worker start and by `--prune`.
- Unchanged frames (diff < 0.2% of sampled bytes) are skipped, so a static screen costs nothing.

## How it works

```
GDI BitBlt frame (BGRA) ──► ink check (skip blank/black: lock screen, display off)
        │                    diff check (skip static frames / blinking cursor)
        ▼
foreground exe + title ──► exclusion list (password managers, private windows, lock screen, self)
        ▼
Windows.Media.Ocr (via small C++/WinRT bridge, optional 2× pixel-doubling)
        ▼
JPEG screenshot + 320 px thumbnail + timestamp/app/title/text ──► SQLite WAL, one transaction
        ▼
UI thread: reader connection, FTS5 MATCH + snippet() + ORDER BY rank  ──►  palette
```

- **Native bridge** (`native/bridge.cpp`, C ABI `br_*`): OCR, GDI capture, frame diff/ink checks,
  foreground window info, GDI+ JPEG encode/thumbnail/decode, tray icon thread, time/sleep, flags.
- **Storage** (`store.blood`): direct FFI to Windows' `winsqlite3.dll` (SQLite 3.53 with FTS5).
  Schema: `frames(id, ts, app, title, shot, thumb, chars)` + `frames_fts USING fts5(text)`.
- **Query builder** (`model.blood`): user text is tokenised and every token quoted for FTS5, so
  punctuation and operators cannot break the query; the last token gets `*` for prefix search.
- **Worker / UI split**: the capture worker runs in a Blood task (`std.tasks` scope/fork) with its own
  writer connection; the UI owns a read-only connection. WAL lets the palette search while new
  frames are being written. Shared state (pause/stop/overlay flags, counters) is atomic in C++.
- **Palette** (`app.blood`, `render.blood`): `pkg/ui` floating panel, hidden until `Ctrl+Shift+Space`;
  thumbnails decoded to RGBA and uploaded with `Window.upload_image`.

More detail: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) ·
[privacy model](docs/PRIVACY.md) · [benchmarks](docs/BENCHMARKS.md).

## Privacy

BloodRewind is built to be private by default:

- **Offline by design.** The package has no `.Net` capability and never opens a socket — OCR and
  SQLite are local OS libraries; no account, cloud, telemetry or update check.
- **Yours on disk.** Everything lives in `%LOCALAPPDATA%\BloodRewind` as one SQLite database and
  plain JPEG files you can open, inspect or delete at any time.
- **Pause anytime.** `Ctrl+Shift+P`, the tray menu or the palette's Pause button stop capture
  completely; nothing is captured while paused or while the palette is open.
- **Skips sensitive screens.** The lock/logon screen (`LockApp.exe`, `LogonUI.exe`), BloodRewind
  itself, and any foreground app or title matching password managers (`1Password`, `KeePass`,
  `Bitwarden`, `Dashlane`, `Keeper`, `Proton Pass`, `Enpass`, `LastPass`, `NordPass`, `RoboForm`,
  anything with "password" in the exe or "password manager" in the title), private/incognito windows
  ("private browsing", "incognito", "InPrivate") or online banking are never OCR'd or stored.
- **Automatic 7-day retention.** Frames older than `retention_days` are pruned at worker start and
  by `--prune`; `--wipe --yes` removes everything on demand.
- **Visible state.** The tray icon is red while recording and grey while paused, with the state and
  hotkey in its tooltip.

See [docs/PRIVACY.md](docs/PRIVACY.md) for the full privacy model, data locations and threat model.

## Tests and verification

```powershell
blood check
blood test                      # 14 tests: model, settings, storage (WAL/FTS5/prune), UI state & key handling
powershell -File scripts\smoke.ps1   # full GUI smoke on a synthetic fixture + snapshot
```

`scripts\smoke.ps1` runs the real `bloodrewind.exe` GUI for a few seconds with
`BLOODREWIND_FIXTURE_BGRA` feeding the capture worker (the exact filter → OCR → JPEG → SQLite path),
verifies the stored row through `--stats` / `--search`, and re-renders `docs\preview\palette.png`.

**Latest verification** (Windows 11 Pro build 26300 x64, 1920×1080 @ 150% DPI, Blood 0.0.23):

- `blood check` ok · **14/14 `blood test` passed** · `--selftest` ok · `scripts\smoke.ps1` **SMOKE OK**
  (fixture worker ingested 1 frame, search found it, snapshot rendered) · exe **1,805,312 bytes (1.80 MB)**.
- **Live unlocked-desktop test passed** (real GDI capture, no fixture; all test screenshots/DB deleted afterwards):
  - Worker captured and OCR'd real frames (3–12 frames per run), including our temporary Notepad test pad.
  - `Ctrl+Shift+Space` opened the foreground palette; typing `zebra` returned the test-pad frame with
    `powershell.exe`, title, snippet and thumbnail; `Enter` opened the screenshot in Photos; `Esc` closed.
  - `Ctrl+Shift+P` paused capture: a phrase shown only while paused (`comet`) produced 0 results;
    after resume, the test-pad phrase (`zebra`) was captured and searchable.
  - Tray icon appeared in the notification overflow, red while recording and grey when paused; right-click
    showed **Search screens / Pause recording / Quit BloodRewind**; tray Pause and left-click Search worked;
    `Ctrl+Shift+Q` quit cleanly (`worker joined, ingested=N`).
  - 20/20 rapid open/Esc hotkey cycles passed after fixing foreground activation (`br_focus_palette`).
- The live test found and fixed a real bug: Windows' foreground lock sometimes kept the palette from taking
  focus, so keystrokes could go to the previously active app. `br_focus_palette` now retries with thread-input
  attachment + Alt-tap unlock and verified 8/8 then 20/20 success.
- Memory observed: ~95 MB steady working set in an earlier run, with 160–245 MB peaks during startup,
  OCR and UI warm-up across smoke runs. See `docs/BENCHMARKS.md` for probe numbers.

## Launch video

`video\bloodrewind-demo.mp4` (1920x1080, 60 fps, H.264 + AAC, ~42.7 s) is the blood-themed launch
video. Its 30 s live section is a **real recording of `dist\bloodrewind.exe`**: the app captures,
OCRs and indexes four synthetic work screens (Notes, Invoice, Terminal, Chat), then the real palette
opens on `Ctrl+Shift+Space`, `blue velvet` is typed, and the four matching screens come back ranked
with thumbnails, app, time and text snippet. Intro, stat cards (1.80 MB exe, 0.35 ms FTS5 count,
0 network calls, 14/14 tests) and outro share the same oxblood palette and synth heartbeat soundtrack.

The recording runs against an isolated data directory (`BLOODREWIND_DATA=video\work\demo-data`);
your real `%LOCALAPPDATA%\BloodRewind` store is never touched, and all slide content is synthetic.

```powershell
cd video
python make_stage_slides.py                                  # synthetic work screens -> work\slide0..4.png
powershell -ExecutionPolicy Bypass -File record_demo.ps1     # real demo take -> work\rec.mp4 + work\events.json
python make_video.py --preview                               # optional stills -> work\preview_*.png
python make_video.py                                         # render bloodrewind-demo.mp4 (~15 min)
python make_video.py --url github.com/you/bloodrewind --out my-demo.mp4   # custom outro URL / filename
```

`make_video.py` detects where scene 1 first appears in `work\rec.mp4` and places every caption, chip,
riser and key blip from `work\events.json`, so re-recording only requires re-running `make_video.py`.

## License

MIT. See [LICENSE](LICENSE). Not affiliated with Microsoft or the Blood maintainers; uses the system
`winsqlite3.dll` and Windows OCR APIs.
