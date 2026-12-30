# Benchmarks and probe results

All numbers were measured on the same Windows 11 Pro x64 VM (build 26300), Blood 0.0.23, system
`winsqlite3.dll` SQLite 3.53.4, using synthetic fixtures/rows — no personal screenshots. Timings are
wall-clock and repeat on a shared VM; treat them as orders of magnitude, not hardware marketing.

## Final application

| Measurement | Result |
|---|---:|
| `dist\bloodrewind.exe` size (includes OCR bridge, SQLite FFI, GDI+, tray, full `pkg/ui`) | **1,805,312 bytes (1.80 MB)** |
| External runtime dependencies | Windows DLLs only (`winsqlite3.dll`, system UI/OCR runtime) |
| GUI smoke run (fixture frame through the real worker, 7 s auto-quit) | exit 0, worker joined, 1 frame stored |
| GUI working set | ~95 MB steady after start; **160–245 MB peaks** observed during startup/OCR/UI warm-up across runs |
| `--capture-once` with 1920×1080 fixture, OCR upscale 2× | 637 ms total; OCR 549 ms (first call, includes engine init); JPEG q75 = 165 KB; thumbnail included |
| Search on the stored frame (`--search "invoice 4821"`) | < 10 ms process wall (query itself sub-ms) |
| Database after one frame | 32–40 KB + WAL; worker exit checkpoints/truncates the WAL |
| Tests | 14/14 `blood test` pass (model, settings, storage, UI state/keyboard) |

### Live desktop validation (unlocked 1920×1080 @ 150% DPI, real GDI capture)

- 4 live capture runs with the real worker ingested 3, 3, 4 and 12 frames respectively (the 12-frame run
  included 20 rapid palette open/close cycles while the screen was changing).
- Real screen text from a synthetic Notepad test pad (`blue velvet 4821 zebra qa77`) was OCR'd and found by
  searching `zebra`: 1 ranked result with thumbnail, timestamp, `powershell.exe`, title and snippet.
- Palette activation stress test: **20/20** open/Esc cycles opened the window as foreground (`BloodRewind`)
  and closed it on Esc after adding the retry loop in `br_focus_palette`. Before the fix one cycle in ~8
  could leave the prior app in front.
- Pause test: paused capture for 16 s while a test pad showed `blue velvet ...` then `... invoice 9911 comet`;
  after resume, `--search zebra` matched 1 frame and `--search comet` returned 0 results.
- `Enter` opened the saved JPEG in Photos; `Esc` closed the palette; tray icon turned red → grey on Pause
  (via right-click menu), tray left-click opened the palette, `Ctrl+Shift+Q` quit cleanly.
- All temporary `.devdata` databases and screenshots from the live test were deleted afterwards.

### OCR probe (standalone Blood+Windows.Media.Ocr test binary, 222 KB)

| Image | Cold call (engine init included) | Warm average (20 calls) |
|---|---:|---:|
| 1100×320 sanity PNG | ~56 ms (warm process) | — |
| 1920×1080 synthetic UI text, light or dark | 182 ms | 70 ms |
| 3840×2160 synthetic UI text | 376 ms | 192 ms |
| Real 1280×720 desktop screenshot (when desktop was visible) | 126 ms | 60 ms |

Accuracy observations:

- Segoe UI at 12, 14, 16, 18 and 24 px on a dark background was recognized exactly at 1×.
- 14 px Consolas terminal text was garbled at 1×; after a 2× upscale (bicubic or nearest-neighbor pixel doubling)
  every word/token was recovered (`npm run build --filter=bloodrewind`, `token=7xyz`, etc.). This is why `upscale: 2` is the default.
- A real desktop screenshot (browser/chat text, URLs, product names) was read accurately at 1× in 60 ms warm.
- Windows OCR available language on this machine: `en-US`; max image dimension 10,000.

## SQLite: system winsqlite3 vs pure-Blood bsqlite

Identical workload for both engines: **20,000 synthetic OCR-like frames** (~250 bytes / ~35 words each),
schema `frames(id, ts, app)` + `CREATE VIRTUAL TABLE frames_fts USING fts5(text)`, WAL +
`synchronous=NORMAL`, single process, Blood 0.0.23.

| Metric | `bsqlite` (pure Blood package) | `winsqlite3` (system SQLite via FFI) |
|---|---:|---:|
| Executable overhead | 5.75 MB | **136 KB** |
| Bulk insert 20k frames (one transaction) | 7.2–8.1 s (362–404 µs/frame) | **932 ms (46 µs/frame)** |
| Single-frame transaction, steady state | ~2.0 ms/frame | **~1.8 ms/frame** |
| Database size after 20,200 rows | **8.82 MB** | 10.15 MB |
| `COUNT(*)` matching `velvet` (2,020 hits) | 2.43 ms | **0.35 ms** |
| `blue velvet` | 3.84 ms | **0.66 ms** |
| Phrase `"blue velvet"` | 4.98 ms | **0.86 ms** |
| `project` (all 20,200 rows) | 26.2 ms | **2.43 ms** |
| Prefix `tk199*` (111 hits) | 0.68 ms | **0.29 ms** |
| Unique token | 0.52 ms | **0.10 ms** |
| No match | 0.66 ms | **0.09 ms** |
| `SELECT rowid … LIMIT 50` | 1.41 ms | **0.12 ms** |
| Join frames + FTS, `LIMIT 50` | 2.04 ms | **0.13 ms** |
| `ORDER BY rank LIMIT 50` | ❌ `Error.NotFound` | **5.87 ms** (ranks all 2,020 hits) |
| Join + `ORDER BY rank` | ❌ unsupported | **5.40 ms** |
| Second read connection while writer open | ❌ `Error.Busy` | ✅ works (WAL, read 20,200 rows) |

Notes:

- `bsqlite` timings include SQL compilation per call; winsqlite queries reuse prepared statements. Even with
  that caveat the ranking, concurrency and size differences decide it.
- Single-frame commits are ~2 ms for both — ingestion of one frame every 4 s is negligible either way.
- Relevance ranking is optional in the UI hot path: unranked newest-first search is ~0.1 ms; ranked top-50
  over 2k hits is ~5.9 ms, still well below a frame.
- Full probe sources: the throwaway `bloodrewind-probe` bench workspace used during development (not part of this repo).

## Storage estimate

- JPEG q75 of a 1920×1080 synthetic text image: 165 KB; JPEG q60 ≈ ~120 KB. Real desktops with photos/video are larger.
- At one captured *changed* frame every 4 s, 8 h/day: up to ~7,200 frames/day → roughly **0.8–1.5 GB/day**;
  7-day retention → roughly **6–10 GB**. Static screens and blank/locked periods store nothing.
- Mitigations: increase `interval_ms`, lower `jpeg_quality`, lower `retention_days`, run `--prune`/`--wipe`.
