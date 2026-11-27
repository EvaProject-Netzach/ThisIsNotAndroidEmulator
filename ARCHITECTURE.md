# TINAE Architecture

## Design Principles

1. **Strict Core / GUI Decoupling**:
   - `src/tinae/core/` contains all business logic, system inspection, networking, extraction, ADB management, and installation orchestration.
   - `src/tinae/core/` must **never** import `tkinter`, `customtkinter`, or any UI toolkit.
   - Communication between background worker threads in `core` and the presentation layer in `gui` happens exclusively through thread-safe callbacks, `queue.Queue` streams, and immutable/structured `dataclasses`.

2. **Transparent Command Execution**:
   - No system command is executed silently.
   - All subprocesses (DISM, PowerShell, `7zr.exe`, `adb.exe`) go through `core/runner.py`, which logs the exact command line and streams `stdout` and `stderr` line by line in real time to `DualLogger` (`core/logger.py`).
   - `DualLogger` writes simultaneously to a persistent UTF-8 log file in `%LOCALAPPDATA%\TINAE\logs\` and to subscribed GUI console listeners.

3. **Resource & Path Resolution (`sys._MEIPASS`)**:
   - `core/paths.py` centralizes path resolution so that bundled read-only assets (`locales/`, `assets/flags/`, `assets/icons/`, and build-time bundled `7zr.exe`) resolve seamlessly both in local development and inside a PyInstaller `--onefile` bundle (`sys._MEIPASS`).
   - Writable runtime artifacts (logs, downloaded archives, extracted WSA builds, and on-demand Android Platform Tools) are stored under `%LOCALAPPDATA%\TINAE\`.

4. **Zero Committed Binaries**:
   - No `.exe` binaries are stored in version control.
   - `build.py` downloads `7zr.exe` from 7-zip.org when packaging the portable executable.
   - `core/adb_manager.py` downloads official Google Android Platform Tools only when the user selects F-Droid, Aurora Store, or a custom `.apk` for post-install deployment.

5. **Modular Internationalization (i18n)**:
   - `core/i18n.py` discovers `locales/*.json` dynamically and pairs each language code with `assets/flags/<code>.png` (avoiding emoji flags, which Windows does not render natively).
   - `en.json` acts as the mandatory default and key-level fallback dictionary. Adding a new language only requires dropping `<lang>.json` into `locales/` and `<lang>.png` into `assets/flags/`.

## Installation Pipeline (`core/orchestrator.py`)

1. **Environment Check (`core/system_check.py`)**:
   - Reads `HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion` (`CurrentBuildNumber`, `UBR`, `EditionID`) to identify Windows 10 (`< 22000`) vs. Windows 11 (`>= 22000`), including LTSC and customized builds.
   - Detects real CPU architecture (`x64` vs. `ARM64`), hardware virtualization status, and required DISM optional features.
   - Allows manual override (`Win11 x64`, `Win11 ARM64`, `Win10 x64`, `Win10 ARM64`).
2. **Windows Prerequisites (`core/wsa_installer.py`)**:
   - Enables missing DISM features (`VirtualMachinePlatform`, etc.) if needed and detects pending reboot states.
3. **Release Resolution & Download (`core/github_client.py`, `core/downloader.py`)**:
   - Queries `MustardChef/WSABuilds` GitHub Releases for the latest matching LTS asset (`GApps` or `NoGApps`).
   - Streams the `.7z` archive with live progress reporting.
4. **Extraction & WSA Registration (`core/extractor.py`, `core/wsa_installer.py`)**:
   - Extracts the `.7z` archive using `7zr.exe` with live output streaming.
   - Registers WSA via PowerShell / `Run.bat` with full output logging.
5. **Post-Install Stores & APKs (`core/adb_manager.py`, `core/store_manager.py`)**:
   - Skipped entirely if no stores or custom APKs are selected.
   - Otherwise downloads official Android Platform Tools on demand, connects to WSA (`127.0.0.1:58526`), fetches official F-Droid / Aurora Store APKs if selected, and installs all queued APKs sequentially.
