# Privacy model

BloodRewind records what is on your screen. That is the product, so the controls and limits matter.

## What is stored

In `%LOCALAPPDATA%\BloodRewind` (or `BLOODREWIND_DATA`):

- `rewind.db` — for each stored frame: unix timestamp, foreground exe name, window title, relative JPEG path,
  a 320 px JPEG thumbnail, character count, and the OCR text indexed in FTS5.
- `shots\YYYYMMDD\shot_<unix>_<seq>.jpg` — full JPEG of the captured primary monitor.
- `settings.json` — your configuration.

Not stored: clipboard, keystrokes, audio, mouse position, window pixels from skipped frames, network data.

## What is never sent anywhere

The Blood package declares capabilities `[.Stdio, .Env, .Fs, .Clock, .Scheduler]` — **no `.Net`**.
The bridge (`native/bridge.cpp`) has no networking code. OCR (`Windows.Media.Ocr`) and SQLite
(`winsqlite3.dll`) are local OS libraries. There is no telemetry, account, update check or crash reporter.

## Capture controls

- **Tray icon:** red drop = recording, grey drop = paused. Tooltip states the state and hotkey.
- **Pause hotkey:** `Ctrl+Shift+P`, or tray menu → Pause/Resume, or the palette footer button. While paused the
  worker only sleeps and never captures.
- **Palette open:** while the search palette is visible capture is paused (it would otherwise capture itself).
- **Skipped automatically without OCR or storage:**
  - blank / near-black frames (display off, lock screen, DRM-only output);
  - frames whose sampled bytes differ from the previous accepted frame by less than 0.2% (static screen / cursor blink);
  - the lock/logon screen (`LockApp.exe`, `LogonUI.exe`, titles containing "lock screen" / "Windows Default Lock");
  - BloodRewind itself (`bloodrewind` in exe/title);
  - password managers (exe or title): 1Password, KeePass, Bitwarden, Dashlane, Keeper, Proton Pass, Enpass, LastPass,
    NordPass, RoboForm, anything with "password" in the exe name or "password manager" in the title;
  - private/incognito windows (title "private browsing", "incognito", "InPrivate");
  - banking titles ("online banking", "bank account", "sign in to your bank").
- **No capture from elevated windows?** GDI capture of the desktop can include the pixels of elevated windows on
  older Windows; this app does not request elevation and does not attempt to bypass UIPI/protected windows.

## Retention and deletion

- Default retention: **7 days** (`retention_days` in `settings.json`, 1–365). The worker prunes at startup;
  `bloodrewind --prune` prunes on demand.
- `bloodrewind --wipe --yes` deletes the database, WAL files and all screenshots referenced by it.
- Deleting `%LOCALAPPDATA%\BloodRewind` removes everything.

## Limits and honest caveats

- **No encryption.** The SQLite file and JPEGs are plain local files. Use BitLocker/device encryption and an
  OS account that others cannot use. Blood's own cryptography is unaudited and is not used here.
- **Exclusion lists are best-effort heuristics**, not a security boundary. A banking page in a normal Chrome
  window whose title does not match the list will be captured. Pause recording for sensitive work.
- **OCR text is plain text.** Anyone with access to your user profile can read what was on your screen. Treat the
  data folder like a folder of screenshots.
- **Other apps can screenshot the screen too.** BloodRewind does not protect against malware.
- **The search overlay** captures typed queries only in memory; queries are not written to the database.
- **No per-app user rules in v1** — edit `model.blood` or wait for a settings UI.
