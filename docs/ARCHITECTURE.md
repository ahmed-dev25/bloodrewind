# Architecture

BloodRewind is a single Blood 0.0.23 package (`bloodrewind.main`) plus one C++ bridge static library.

```
main.blood      CLI parsing, --search/--stats/--prune/--wipe/--capture-once/--ocr-image/--selftest, GUI dispatch
app.blood       UiState/UiMsg, UI state machine, palette show/hide, hotkeys, tray polling, thumbnail upload, GUI loop, snapshot
render.blood    pure pkg/ui draw (header, search field, result rows, empty states, footer)
capture.blood   store_frame(), capture_and_ingest(), capture_loop() worker, cmd_capture_once fixture hook
store.blood     winsqlite3 FFI (Db/Stmt wrappers), schema, insert_frame, search/recent/get_thumb/stats/prune/wipe_all
model.blood     Settings/Hit/Stats types, FTS query builder, exclusions, formatting, paths
settings.blood  tolerant settings.json reader/writer
bridge.blood    `shareable extern service Br` declarations and string/OCR/time/foreground helpers
native/bridge.cpp   C ABI implementations (OCR, GDI capture, diff/ink, foreground, GDI+ JPEG/thumb/decode, tray, flags, misc Win32)
```

## Capture worker

`run_gui_inner` opens a `scope` and runs `fork { capture_loop(dir, settings, fixture, fw, fh) }` while the
UI loop runs on the main thread. `main` provides `std.tasks.PoolTasks`, `ui.WindowHost`, `std.sys.Host`,
`Br` and `Sql` at the root.

`capture_loop` (worker thread):

1. Opens its **own** SQLite writer connection, initializes the schema, prunes frames older than `retention_days`.
2. Loops until `FLAG_STOP`:
   - sleeps while `FLAG_PAUSED` or `FLAG_OVERLAY_VISIBLE` is set;
   - captures a 1920×1080-class BGRA frame with GDI `BitBlt` into a DIB section (or copies a test fixture);
   - `br_frame_ink_permille < 5` → blank/black frame → skip (never OCR/store);
   - `br_frame_diff_permille(prev, cur) < 2` → static frame → skip (previous accepted frame is kept, so
     accumulated changes are still noticed later);
   - foreground exe/title from `GetForegroundWindow` + `QueryFullProcessImageNameW` + `GetWindowTextW`;
     `is_excluded()` skips self, lock/logon screen, password managers, private browsing and banking titles;
   - OCR with `Windows.Media.Ocr` (`scale` 1 or 2; 2 = pixel doubling, much better for small code/terminal text);
   - saves full JPEG to `shots/YYYYMMDD/shot_<unix>_<seq>.jpg`, makes a 320 px max-width JPEG thumbnail;
   - inserts `frames` + `frames_fts` in **one transaction** (`BEGIN IMMEDIATE … COMMIT`); on failure deletes the JPEG;
   - remembers the frame as `prev` and sleeps the interval in 100 ms chunks so pause/stop/overlay react quickly.
3. On exit checkpoints/truncates the WAL and closes the writer.

Concurrency/state:

- `br_flag_get/set` (atomic): 0 paused, 1 stop, 2 overlay visible.
- `br_stat_get/add/set` (atomic): ingested, skipped, errors, last capture/OCR ms.
- The UI's `do_show` sets `FLAG_OVERLAY_VISIBLE`; `do_hide` clears it. The worker never OCRs the palette itself.

## Storage

SQLite is the Windows system `winsqlite3.dll` through FFI (`sqlite3_open_v2`, `sqlite3_prepare_v2`,
`sqlite3_bind_*`, `sqlite3_step`, `sqlite3_column_*`, `memcpy` for text/blob reads).

```sql
PRAGMA journal_mode=WAL;
PRAGMA synchronous=NORMAL;
CREATE TABLE IF NOT EXISTS frames(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  ts INTEGER NOT NULL,
  app TEXT NOT NULL DEFAULT '',
  title TEXT NOT NULL DEFAULT '',
  shot TEXT NOT NULL,
  thumb BLOB,
  chars INTEGER NOT NULL DEFAULT 0
);
CREATE VIRTUAL TABLE IF NOT EXISTS frames_fts USING fts5(text);
```

- Insert: `frames`, read `last_insert_rowid()` via `SELECT`, insert `frames_fts(rowid, text)`, commit.
- Search: `SELECT f.id, f.ts, f.app, f.title, f.shot, f.chars, snippet(frames_fts, 0, '[[', ']]', '…', 24)
  FROM frames_fts JOIN frames f ON f.id = frames_fts.rowid WHERE frames_fts MATCH ? ORDER BY rank LIMIT ?`.
- Empty query: `SELECT … FROM frames ORDER BY id DESC LIMIT ?` (recent screens).
- WAL allows the UI's read-only connection to see new commits while the worker holds its writer connection open.
- Prune/wipe delete FTS rows and frame rows in a transaction and return the shot paths; the caller deletes the JPEGs.

Why not pure-Blood `bsqlite`? It works (FTS5 included) but was ~8× slower on bulk insert, 5–15× slower on queries,
adds 5.75 MB to the exe vs 0.14 MB, lacks `ORDER BY rank`/`bm25()`, and on Windows holds an exclusive main lock
that blocks a second reader connection while the writer is open. See `docs/BENCHMARKS.md`.

## UI loop

- Window: `pkg/ui` `SurfaceMode.FloatingPanel { start_hidden: true, focus: .Activating }`, 780×580 logical points,
  dark theme. `sh.set_panel_origin` centres it near the top of the primary display on show.
- Hotkeys: `sh.register_hotkey`: id 1 `Ctrl+Shift+Space`, id 2 `Ctrl+Shift+P`, id 3 `Ctrl+Shift+Q`.
  Host `EV_HOTKEY` events are checked after `poll_inputs_with`.
- Tray: native C thread (`br_tray_init`) owns a hidden window + `Shell_NotifyIconW`; menu/left-click events are
  accumulated as a bitmask and polled every loop (`br_tray_poll`). Tray icon is drawn in code (red drop = recording,
  grey = paused); tooltip updates on state change.
- Messages (`UiMsg`): `Query{change}`, `MoveSel{delta}`, `OpenSelected`, `OpenRow{id}`, `Hide`, `TogglePause`,
  `OpenFolder`, `Quit`. `on_ui_msg` is pure state mutation + pending flags; the outer loop (which holds Br/Sql)
  performs the side effects: apply field change → search, upload thumbnails, toggle pause, hide/show, open files.
- Keyboard: `v.key(Escape/Enter/Up/Down)` at the palette root. Headless tests verify these still fire while the
  search `text_field` is focused.
- Thumbnails: `upload_thumbs` reads the JPEG blob for the top ≤12 hits, decodes to RGBA with
  `br_decode_jpeg_rgba`, uploads through `sh.upload_image`, stores `ImageId`s parallel to `hits`; old images are
  released with `sh.release_image` on refresh/hide.
- Focus: `do_show` resets the field/query, loads recent frames, calls
  `Br.br_focus_palette()` and then
  `scene.input_with(mut s, .Focus(ui.key("root").child("search")), draw_palette, on_ui_msg)`.
  `br_focus_palette` raises the window with `SetWindowPos(HWND_TOPMOST)`, attaches to the foreground
  thread, retries `SetForegroundWindow` with an Alt-tap unlock and `SwitchToThisWindow`, and verifies
  `GetForegroundWindow()` — the shell's `set_visible` alone does not take foreground on Windows.
- Snapshot: `--snapshot <abs dir>` renders the same `draw_palette` into a `Headless` window with sample hits and
  (optionally) a real thumbnail from `BLOODREWIND_SNAPSHOT_BGRA`, then writes `palette.png`.

## Native bridge details

- OCR uses C++/WinRT (`Windows.Media.Ocr`, `SoftwareBitmap::CreateCopyFromBuffer(DataWriter.DetachBuffer())`).
  The engine is cached. Each call does `winrt::init_apartment()`. Raw-BGRA and file OCR are wired through an MSVC
  static library (`/MT`) because Blood's `c_sources` compile cannot see the SDK's `cppwinrt` headers.
- GDI capture: `CreateDIBSection` top-down 32-bit, `BitBlt(SRCCOPY|CAPTUREBLT)`, per-monitor DPI aware
  (`SetProcessDpiAwarenessContext`). A capture of the entire primary monitor is copied into the caller's BGRA buffer.
- JPEG: GDI+ `Bitmap` + JPEG encoder for save; thumbnail scales with `HighQualityBilinear` into an in-memory stream;
  decode converts JPEG to RGBA through a 32bpp ARGB bitmap for `pkg/ui`.
- Tray: dedicated `std::thread`, `CreateWindowExW` hidden top-level window, `Shell_NotifyIconW`, `TrackPopupMenu`.
  `br_tray_exit` posts `WM_CLOSE` and joins the thread.

## Test hooks (also used by `scripts\smoke.ps1`)

| Env var | Effect |
|---|---|
| `BLOODREWIND_DATA` | override data directory (default `%LOCALAPPDATA%\BloodRewind`) |
| `BLOODREWIND_FIXTURE_BGRA` + `_W` + `_H` | raw BGRA pixels feed `--capture-once` and the GUI worker instead of GDI screen capture; worker pretends foreground is `fixture.exe` and bypasses exclusions |
| `BLOODREWIND_AUTOQUIT_MS` | GUI exits cleanly after N ms |
| `BLOODREWIND_DEBUG` | prints short lifecycle lines to stdout (`gui start`, `worker joined, ingested=N`) |
| `BLOODREWIND_SNAPSHOT_BGRA` + `_W` + `_H` | thumbnail source for `--snapshot` |
