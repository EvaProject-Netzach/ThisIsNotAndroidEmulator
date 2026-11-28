# TINAE — This Is Not Android Emulator

Portable one-click installer for **Windows Subsystem for Android (WSA)** on Windows 10 & Windows 11.

## Key Features

- **Automatic Hardware & DISM Detection:** Inspects CPU architecture, RAM, virtualization support, and enables required Windows DISM features (`VirtualMachinePlatform` / `HypervisorPlatform`) with automatic post-reboot resume.
- **MustardChef/WSABuilds LTS Integration:** Automatically fetches and deploys the latest non-root LTS release (with **Google Play Store / GApps** or **NoGApps**).
- **Automatic Developer Mode Activation:** Configures WSA Developer Mode automatically (with a guided fallback dialog if needed) so sideloading works out of the box.
- **Double-Click `.apk` / `.xapk` Association:** Integrates **WSA PacMan** and registers `--open-apk` so double-clicking any `.apk` or `.xapk` wakes WSA automatically and opens the installer.
- **F-Droid, Aurora Store & Custom APKs:** Optional one-click installation of official F-Droid, Aurora Store, or custom `.apk` packages, plus native Desktop and Taskbar shortcuts.
- **13 Languages:** Auto-detects Windows UI language and supports **English, Español, Русский, 日本語, 한국어, Português, Français, Deutsch, Italiano, Polski, 简体中文, 繁體中文, and हिन्दी**.

## Quick Start

1. Download **`TINAE.exe`** from the [Releases](../../releases) page.
2. Run **`TINAE.exe`** (Administrator privileges are requested automatically to configure Windows features and register WSA).
3. Review your detected environment, select your options, and click **Install**.
4. Follow the final one-click `.apk` association step if prompted.

## Credits & Disclaimer

- **WSA Builds:** [MustardChef/WSABuilds](https://github.com/MustardChef/WSABuilds)
- **APK Installer:** [alesimula/wsa_pacman](https://github.com/alesimula/wsa_pacman)

TINAE is an independent open-source installer and is not affiliated with, endorsed by, or associated with Microsoft Corporation or Google LLC.
