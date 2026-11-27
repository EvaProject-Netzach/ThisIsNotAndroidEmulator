# TINAE: This Is Not Android Emulator

An open-source, portable Windows desktop installer for the community-maintained LTS builds of [MustardChef/WSABuilds](https://github.com/MustardChef/WSABuilds). TINAE restores the ability to run Android APKs natively on Windows 10 and Windows 11 through a transparent, one-click installation workflow—without external Android emulators.

## Features

- **Environment Auto-Detection & Manual Override**: Reads the Windows Registry (`CurrentBuildNumber`) to accurately distinguish Windows 10 vs. Windows 11 (including LTSC and modified builds), detects native architecture (`x64` / `ARM64`), checks virtualization status and required DISM features, and allows manual target override (`Win11 x64`, `Win11 ARM64`, `Win10 x64`, `Win10 ARM64`).
- **WSABuilds LTS Selection**: Fetches the latest LTS release from `MustardChef/WSABuilds` with or without Google Play Store (`GApps` / `NoGApps`).
- **Optional Post-Install App Stores & Custom APKs**: Queue official **F-Droid**, **Aurora Store**, or user-selected local `.apk` files via ADB after WSA registration.
- **On-Demand Tooling (Zero Repo Binaries)**: No `.exe` binaries are committed to Git. `build.py` fetches `7zr.exe` from the official 7-Zip website at build time, and Android Platform Tools (`adb.exe`) are downloaded on demand only if post-install APK installation is selected.
- **Full Command Transparency**: Every system command and its live `stdout`/`stderr` output is streamed simultaneously to the integrated GUI console and a persistent log file.
- **Modular Localization (i18n)**: Dynamic JSON locale loading from `locales/` with automatic English (`en.json`) fallback and PNG flag icons.

## Project Structure

```text
TINAE/
├── README.md
├── ARCHITECTURE.md
├── LICENSE
├── requirements.txt
├── build.py
├── locales/
│   ├── en.json
│   └── es.json
├── assets/
│   ├── icons/
│   └── flags/
├── src/
│   └── tinae/
│       ├── main.py
│       ├── core/           # Decoupled business logic (no GUI imports)
│       └── gui/            # CustomTkinter presentation layer
└── tests/                  # Core unit tests (GUI-independent)
```

## Development Setup

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### Running Core Tests

```powershell
pytest
```

### Building the Portable Executable

```powershell
python build.py
```

`build.py` downloads `7zr.exe` from 7-Zip's official release distribution and bundles `locales/`, `assets/`, and the application into a single UAC-elevated portable `.exe` via PyInstaller.

## License

MIT License. See [LICENSE](LICENSE) for details.
