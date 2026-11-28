<div align="center">

# TINAE — This Is Not Android Emulator

**Native Android APK & XAPK deployment utility for Windows 11 powered by Windows Subsystem for Android™ (WSA).**

[![Windows 11 Only](https://img.shields.io/badge/OS-Windows%2011%20(Build%2022000%2B)-0078D4?logo=windows11&logoColor=white)](#system-requirements)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![Open Source](https://img.shields.io/badge/Project-Free%20%26%20Non--Profit-orange.svg)](#contributing--feedback)
[![Languages](https://img.shields.io/badge/UI%20Languages-13%20Supported-blueviolet.svg)](#features)

🌐 **Read this in:** [English](README.md) | [Español](README.es.md)

[![Report a Bug](https://img.shields.io/badge/🐛_Report_a_Bug-GitHub_Issues-d73a4a?style=for-the-badge)](https://github.com/EvaProject-Netzach/ThisIsNotAndroidEmulator/issues/new?labels=bug&title=%5BBug%5D%3A+)
[![Propose a Change](https://img.shields.io/badge/💡_Propose_a_Feature-GitHub_Issues-0366d6?style=for-the-badge)](https://github.com/EvaProject-Netzach/ThisIsNotAndroidEmulator/issues/new?labels=enhancement&title=%5BFeature%5D%3A+)

</div>

---

## What is TINAE? (Not an Emulator)

Despite the name, **TINAE is not a traditional Android emulator** like BlueStacks, LDPlayer, or Nox. 

Instead of emulating a full phone interface inside a heavy third-party player, TINAE automates the deployment and configuration of **Windows Subsystem for Android™ (WSA)** so Android apps (`.apk` and `.xapk`) run **natively as standalone Windows 11 desktop windows**, complete with Start Menu/Desktop shortcuts, clipboard sharing, and direct double-click installation.

---

## System Requirements (Windows 11 Only)

> **⚠️ Windows 11 Exclusive:** TINAE is strictly designed for **Windows 11 (Build 22000 or higher, including 23H2 / 24H2 / IoT Enterprise LTSC)**.  
> **Windows 10 is intentionally blocked and unsupported.** Backporting WSA onto Windows 10 relies on fragile UWP/XAML workarounds and undocumented AppModel hooks that cause severe instability, crashes, and broken shell integration.

* **OS:** Windows 11 (x64 or ARM64), Build `22000+`
* **Hardware Virtualization:** Enabled in BIOS/UEFI (**Intel VT-x** or **AMD-V / SVM**)
* **RAM:** 8 GB minimum (16 GB recommended)
* **Storage:** ~4 GB of free disk space for extraction and installation

---

## Features

* **Automated Environment Audit:** Verifies Windows 11 build compatibility, BIOS hardware virtualization status, and required DISM features (`VirtualMachinePlatform` and `HypervisorPlatform`).
* **Resilient Build Fetching:** Downloads LTS releases from `MustardChef/WSABuilds` (with optional **Google Play Store / GApps** or **NoGApps**) using an automatic HTML fallback to bypass GitHub API rate limits on shared/CGNAT networks.
* **Hands-Free Developer Mode:** Automatically launches WSA Settings and toggles **Developer Mode** so sideloading works out of the box.
* **Native Double-Click APK/XAPK Support:** Installs **WSA PacMan**, registers native Windows shell file associations without triggering PowerShell security alerts, and copies official store shortcuts (Google Play Store, F-Droid, Aurora Store).
* **Clean Uninstall:** Stops active WSA/ADB processes (`WsaClient.exe`, `vmmemWSA.exe`, `adb.exe`) and cleanly removes the UWP package and local cache.
* **13 UI Languages:** English, Español, Русский, 日本語, 한국어, Português, Français, Deutsch, Italiano, Polski, 简体中文, 繁體中文, and हिन्दी.

---

## Step-by-Step Tutorial

1. **Enable Virtualization in BIOS:** Make sure **Intel VT-x** or **AMD SVM** is enabled in your motherboard firmware (TINAE checks this automatically on startup).
2. **Download TINAE:** Grab the latest `TINAE.exe` from the [Releases](https://github.com/EvaProject-Netzach/ThisIsNotAndroidEmulator/releases/latest) page and run it.
3. **Choose Your Preferences:**
   * Check **Include Google Play Store (GApps)** if you want Google services.
   * Keep **Automatically enable Developer Mode** and **Install WSA PacMan** checked.
   * Optionally select **F-Droid**, **Aurora Store**, or a custom `.apk` file.
4. **Click "Install":** TINAE will download the WSA package, extract it, register the UWP app, start the Android subsystem, and configure Developer Mode automatically.
5. **Approve ADB Debugging & Finalize:**
   * When Android prompts **"Allow USB debugging?"**, check *Always allow from this computer* and click **Allow**.
   * When the final association dialog appears, click **Apply automatically** to bind `.apk` and `.xapk` files to WSA PacMan.
6. **Run Android Apps Natively:** Double-click any `.apk` or `.xapk` file on your PC to install it and launch it directly from your Desktop or Start Menu.

---

## How It Works Under the Hood

1. **System Inspection:** Queries Windows build numbers, WMI (`Win32_Processor` / `Win32_ComputerSystem`), and `dism.exe` states to confirm virtualization readiness before downloading anything.
2. **Package Extraction & Registration:** Extracts the `.7z` WSA image with bundled `7zr.exe` and registers `AppxManifest.xml` via PowerShell `Add-AppxPackage -Register`.
3. **VM Boot & UI Automation:** Starts WSA cleanly, isolates Windows UI Automation in a worker process to flip the *Developer Mode* switch in WSA Settings, and connects `adb.exe` to `127.0.0.1:58526`.
4. **Shell Integration:** Installs `WSA PacMan`, updates `HKCU\Software\Classes` registry keys via native `winreg`, notifies Windows Explorer with `SHChangeNotify`, and copies the official UWP Start Menu shortcuts.

---

## Contributing & Feedback

TINAE is a **free, non-profit, open-source project**. If you encounter a bug, an edge case on a specific Windows 11 build, or want to suggest an improvement:

* 🐛 **[Report a Bug](https://github.com/EvaProject-Netzach/ThisIsNotAndroidEmulator/issues/new?labels=bug&title=%5BBug%5D%3A+)** — Please attach the log file located in `%LOCALAPPDATA%\TINAE\logs\`.
* 💡 **[Propose a Change or Feature](https://github.com/EvaProject-Netzach/ThisIsNotAndroidEmulator/issues/new?labels=enhancement&title=%5BFeature%5D%3A+)** — Pull requests and ideas are welcome.

---

## Credits & Third-Party Components

TINAE is an orchestration wrapper made possible by the work of the open-source community:

* **[MustardChef / WSABuilds](https://github.com/MustardChef/WSABuilds):** Pre-built Windows Subsystem for Android™ packages with GApps/NoGApps support.
* **[alesimula / wsa_pacman](https://github.com/alesimula/wsa_pacman):** GUI package manager and `.apk`/`.xapk` installer for WSA.
* **Android SDK Platform-Tools (`adb`):** Provided by Google for local ADB bridge communication.
* **7-Zip (`7zr.exe`):** Used for high-ratio archive extraction.

---

## Disclaimer & Transparency Note

* **No Affiliation:** TINAE is an independent open-source project and is **not affiliated with, endorsed by, or sponsored by Microsoft Corporation or Google LLC**. *Windows* and *Windows Subsystem for Android* are trademarks of Microsoft Corporation; *Android* and *Google Play* are trademarks of Google LLC.
* **Use at Your Own Risk:** Installing custom WSA packages and third-party APKs is done at your own responsibility.

<sub>**Development Note:** AI coding assistants were used during development to help diagnose obscure Windows 11 UWP/AppModel edge cases, UI Automation quirks, and shell association errors that were difficult to troubleshoot manually. Every release is tested end-to-end on clean Windows 11 environments.</sub>
