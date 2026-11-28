# TINAE Architecture

## Design Principles

1. **Strict Core / GUI Decoupling**:
   - `src/tinae/core/` contains all business logic, system inspection, GitHub release resolution, networking, extraction, WSA/ADB setup, file associations, cleanup, and orchestration.
   - `src/tinae/core/` must **never** import `tkinter`, `customtkinter`, or any UI toolkit (enforced by `tests/test_gui_imports.py`).
   - Background workers (`InstallOrchestrator`, `inspect_system`, `inspect_installation_status`, `run_uninstall`) communicate with `TinaeApp` (`gui/app.py`) via thread-safe queues (`_log_queue`, `_event_queue`) drained on the main Tk loop (`_poll_queues`), using immutable `dataclasses` and callbacks.

2. **Transparent Command Execution (`core/runner.py`, `core/logger.py`)**:
   - External commands (DISM, PowerShell, `7zr.exe`, `taskkill`, `adb.exe`) run through `CommandRunner` (`core/runner.py`), which logs every command and streams `stdout`/`stderr` line by line to `DualLogger` (`core/logger.py`).
   - `DualLogger` writes simultaneously to UTF-8 log files under `%LOCALAPPDATA%\TINAE\logs\` and to subscribed GUI console listeners (`gui/console_panel.py`).

3. **Portable Nuitka Packaging & Path Resolution (`build.py`, `core/paths.py`)**:
   - `build.py` packages `TINAE` as a portable single-file UAC-elevated executable (`dist/TINAE.exe`) via **Nuitka** (`--onefile --remove-output`), bundling `locales/`, `assets/`, and `customtkinter`.
   - `core/paths.py` resolves read-only bundled resources seamlessly both from source and inside frozen onefile bundles, while storing writable state (logs, downloads, `WSA/`, `wsa-pacman/`, `resume_state.json`) in `%LOCALAPPDATA%\TINAE\`.
   - `src/tinae/main.py` also handles direct `--open-apk <path>` invocations from Windows Explorer double-clicks (waking WSA if closed, locating `WSA-pacman.exe` and `adb.exe` recursively, connecting ADB, and opening the `.apk`/`.xapk`).

4. **Windows 11 Exclusivity & BIOS Hardware Virtualization Guard (`core/system_check.py`)**:
   - Reads `HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion` (`CurrentBuildNumber`, `UBR`, `EditionID`) and detects real CPU architecture (`x64` / `ARM64`, including WOW64 host detection).
   - Marks systems below Windows 11 (`build < 22000`) as `os_supported = False`, disabling Install and the manual target selector in the GUI with a localized warning banner (`os.unsupported_banner`).
   - Checks CPU/hypervisor virtualization (`detect_cpu_virtualization`) and motherboard vendor/model via WMI `Win32_BaseBoard` (`read_motherboard_info`). When virtualization is disabled, the GUI locks Install, warns the user, and links to a board-specific BIOS guide (`virt.tutorial_btn`).

5. **Resilient GitHub Release Resolution with CGNAT Fallback (`core/github_client.py`)**:
   - Queries `MustardChef/WSABuilds` via the GitHub Releases REST API (`api.github.com`) for non-prerelease LTS `.7z` assets matching target OS, CPU architecture, and GApps/NoGApps preference.
   - When the REST API returns `HTTP 403`/`429` (shared CGNAT rate limit) or fails JSON parsing/network checks, `fetch_latest_lts_asset()` falls back automatically to `_fetch_releases_via_html()`, scraping `<a>` download links from `github.com/MustardChef/WSABuilds/releases` (and `/expanded_assets/<tag>` / `/releases/latest`) without API tokens.

6. **Modular 13-Language Localization (`core/i18n.py`, `gui/top_bar.py`)**:
   - `I18nManager` loads all 13 JSON locales (`en`, `es`, `ru`, `ja`, `ko`, `pt`, `fr`, `de`, `it`, `pl`, `zh-CN`, `zh-TW`, `hi`) from `locales/`, auto-detects Windows UI language, and falls back per key to `en.json`.
   - `TopBar` (`gui/top_bar.py`) switches active locale dynamically across every panel (`app.py`, `env_panel.py`, `options_panel.py`, `console_panel.py`, modal dialogs).

## Installation, Verification & Cleanup Flow

1. **Pre-Flight Check & Reboot Resume (`core/system_check.py`, `core/status_inspector.py`, `core/resume_manager.py`)**:
   - Verifies Windows build/architecture, virtualization, DISM optional features (`VirtualMachinePlatform`, `HypervisorPlatform`), registered WSA AppX state, sideloading keys (`AppModelUnlock`), ADB port `127.0.0.1:58526`, and `.apk`/`.xapk` HKCU associations.
2. **WSA Staging & Registration (`core/downloader.py`, `core/extractor.py`, `core/wsa_installer.py`)**:
   - Enables DISM features cleanly (persisting `resume_state.json` + prompting `RebootDialog` if reboot required), downloads WSABuilds `.7z` with progress callbacks, extracts via `7zr.exe`, stages permanently into `%LOCALAPPDATA%\TINAE\WSA`, strips conflicting manifest `.apk` file-type extensions if needed, and registers `AppxManifest.xml`.
3. **Developer Mode, WSA PacMan & Native Shortcuts (`core/wsa_installer.py`, `core/store_manager.py`, `core/shortcut_manager.py`)**:
   - Launches WSA Settings (`wsa-settings://` / UWP fallback) and automates the Developer Mode toggle via PowerShell `UIAutomationClient` (`enable_developer_mode_via_ui`), with `DevModeDialog` as guided manual fallback.
   - Installs portable `WSA PacMan` (`alesimula/wsa_pacman`), copies persistent `TINAE.exe` to `%LOCALAPPDATA%\TINAE\TINAE.exe`, registers `.apk`/`.xapk` `TINAE.apk` ProgID pointing to `--open-apk "%1"`, downloads F-Droid / Aurora Store APKs if selected, and copies official Start Menu `.lnk` shortcuts (`Play Store.lnk`, installed apps) to Desktop/Taskbar.
4. **Native UserChoice Association & Auxiliary Window Cleanup (`core/store_manager.py`, `core/window_cleanup.py`, `gui/final_step_dialog.py`)**:
   - `apply_apk_association_native()` clears `HKCU\...\FileExts\.apk\UserChoice` and `.xapk\UserChoice` directly via `winreg.DeleteKey` and notifies Windows Shell (`SHChangeNotify` `SHCNE_ASSOCCHANGED`) without restarting `explorer.exe`; `FinalStepDialog` exposes a one-click **"Apply Automatically"** action that verifies status and auto-closes, keeping the PowerShell command strictly as a `PermissionError` fallback.
   - `close_auxiliary_settings_windows()` enumerates visible top-level windows via Win32 `EnumWindows` / `PostMessageW` and sends `WM_CLOSE` to WSA/Android Settings UI windows on verified completion while leaving the VM untouched and bringing TINAE to the foreground.
5. **Background Clean Uninstallation (`core/uninstaller.py`, `gui/uninstall_dialog.py`)**:
   - Runs off the UI thread (`tinae-uninstall-worker`), forcefully stops `WsaClient.exe`, `vmmemWSA.exe`, `adb.exe`, `WSA-pacman.exe`, and `wsa_pacman.exe` (`taskkill /F /IM ... /T`), removes the WSA AppX package, uninstalls WSA PacMan if present, clears HKCU `.apk`/`.xapk` keys, deletes Desktop/Taskbar shortcuts and `%LOCALAPPDATA%\TINAE\` runtime folders, and optionally reverts sideloading registry keys and DISM features.
