<div align="center">

# TINAE: "This Is Not Android Emulator"

**Native Android APK & XAPK deployment utility for Windows 11 powered by Windows Subsystem for Android™ (WSA).**

[![Windows 11 Only](https://img.shields.io/badge/OS-Windows%2011%20(Build%2022000%2B)-0078D4?logo=windows11&logoColor=white)](#system-requirements)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![Open Source](https://img.shields.io/badge/Project-Free%20%26%20Non--Profit-orange.svg)](#contributing--feedback)
[![Languages](https://img.shields.io/badge/UI%20Languages-13%20Supported-blueviolet.svg)](#-other-languages--otros-idiomas)

[![Report a Bug](https://img.shields.io/badge/🐛_Report_a_Bug-GitHub_Issues-d73a4a?style=for-the-badge)](https://github.com/EvaProject-Netzach/ThisIsNotAndroidEmulator/issues/new?labels=bug&title=%5BBug%5D%3A+)
[![Propose a Change](https://img.shields.io/badge/💡_Propose_a_Feature-GitHub_Issues-0366d6?style=for-the-badge)](https://github.com/EvaProject-Netzach/ThisIsNotAndroidEmulator/issues/new?labels=enhancement&title=%5BFeature%5D%3A+)

</div>

---

## What is TINAE? (Not an Emulator)

Despite the name, **TINAE is not a traditional Android emulator** like BlueStacks, LDPlayer, or Nox.

Instead of emulating a full phone screen inside a heavy third-party player, TINAE automates the deployment and configuration of **Windows Subsystem for Android™ (WSA)** so Android apps (`.apk` and `.xapk`) run **natively as standalone Windows 11 desktop windows**, complete with Start Menu/Desktop shortcuts, shared clipboard, and direct double-click installation.

## System Requirements (Windows 11 Only)

> **⚠️ Windows 11 Exclusive:** TINAE is strictly designed for **Windows 11 (Build 22000 or higher, including 23H2 / 24H2 / IoT Enterprise LTSC)**.  
> **Windows 10 is intentionally blocked and unsupported.** Backporting WSA onto Windows 10 relies on fragile UWP/XAML workarounds and undocumented AppModel hooks that cause severe crashes and broken shell integration.

* **OS:** Windows 11 (x64 or ARM64), Build `22000+`
* **Hardware Virtualization:** Enabled in BIOS/UEFI (**Intel VT-x** or **AMD-V / SVM**)
* **RAM:** 8 GB minimum (16 GB recommended)
* **Storage:** ~4 GB of free disk space

## Features

* **Automated Environment Audit:** Verifies Windows 11 build compatibility, BIOS hardware virtualization status, and required DISM features (`VirtualMachinePlatform` and `HypervisorPlatform`).
* **Resilient Build Fetching (Anti-CGNAT):** Downloads LTS releases from `MustardChef/WSABuilds` (**Google Play Store / GApps** or **NoGApps**) with automatic HTML fallback to bypass GitHub API rate limits on shared/CGNAT networks.
* **Hands-Free Developer Mode:** Launches WSA Settings and toggles **Developer Mode** automatically.
* **Native Double-Click `.apk` / `.xapk` Support:** Installs **WSA PacMan**, registers Windows shell file associations natively via `winreg` + `SHChangeNotify` (without triggering PowerShell security alerts), and copies official store shortcuts.
* **Clean Uninstall:** Stops active WSA/ADB processes (`WsaClient.exe`, `vmmemWSA.exe`, `adb.exe`) and cleanly removes the UWP package and local cache.
* **13 UI Languages:** English, Español, Русский, 日本語, 한국어, Português, Français, Deutsch, Italiano, Polski, 简体中文, 繁體中文, and हिन्दी.

## Step-by-Step Tutorial

1. **Enable Virtualization in BIOS:** Make sure **Intel VT-x** or **AMD SVM** is enabled in your motherboard firmware (TINAE checks this automatically on startup).
2. **Download TINAE:** Grab the latest `TINAE.exe` from [Releases](https://github.com/EvaProject-Netzach/ThisIsNotAndroidEmulator/releases/latest) and run it.
3. **Choose Your Preferences:** Select **Google Play Store (GApps)** if needed, keep **Automatically enable Developer Mode** and **Install WSA PacMan** checked, and optionally add **F-Droid**, **Aurora Store**, or a custom `.apk`.
4. **Click "Install":** TINAE downloads, extracts, registers WSA, boots the Android subsystem, and enables Developer Mode automatically.
5. **Approve ADB Debugging & Finalize:** Click **Allow** on the Android *"Allow USB debugging?"* prompt, then click **Apply automatically** on the final `.apk` association dialog.
6. **Run Android Apps Natively:** Double-click any `.apk` or `.xapk` file on your PC to install it and launch it directly from your Desktop or Start Menu.

## How It Works Under the Hood

1. **System Inspection:** Queries Windows build numbers, WMI (`Win32_Processor` / `Win32_ComputerSystem`), and `dism.exe` states before downloading anything.
2. **Extraction & Registration:** Extracts the `.7z` WSA image with bundled `7zr.exe` and registers `AppxManifest.xml` via `Add-AppxPackage -Register`.
3. **VM Boot & UI Automation:** Boots WSA cleanly, isolates UI Automation in a worker process to flip *Developer Mode* in WSA Settings, and connects `adb.exe` to `127.0.0.1:58526`.
4. **Shell Integration:** Installs `WSA PacMan`, updates `HKCU\Software\Classes` via native `winreg`, notifies Explorer with `SHChangeNotify`, and copies official UWP Start Menu shortcuts.

## Contributing & Feedback

TINAE is a **free, non-profit, open-source project**:
* 🐛 **[Report a Bug](https://github.com/EvaProject-Netzach/ThisIsNotAndroidEmulator/issues/new?labels=bug&title=%5BBug%5D%3A+)** — Please attach the log file from `%LOCALAPPDATA%\TINAE\logs\`.
* 💡 **[Propose a Feature](https://github.com/EvaProject-Netzach/ThisIsNotAndroidEmulator/issues/new?labels=enhancement&title=%5BFeature%5D%3A+)** — Pull requests and ideas are welcome.

## Credits & Third-Party Components

* **[MustardChef / WSABuilds](https://github.com/MustardChef/WSABuilds):** Pre-built Windows Subsystem for Android™ packages with GApps/NoGApps support.
* **[alesimula / wsa_pacman](https://github.com/alesimula/wsa_pacman):** GUI package manager and `.apk`/`.xapk` installer for WSA.
* **Android SDK Platform-Tools (`adb`):** Official Google ADB bridge tool.
* **7-Zip (`7zr.exe`):** High-ratio archive extraction utility.

## Disclaimer & Transparency Note

* **No Affiliation:** TINAE is an independent open-source project and is **not affiliated with, endorsed by, or sponsored by Microsoft Corporation or Google LLC**.
* **Use at Your Own Risk:** Installing custom WSA packages and third-party APKs is done at your own responsibility.

<sub>**Development Note:** AI coding assistants were used during development to diagnose obscure Windows 11 UWP/AppModel edge cases, UI Automation quirks, and shell association errors that were difficult to troubleshoot manually. Every release is tested end-to-end on clean Windows 11 environments.</sub>

---

## 🌍 Other Languages / Otros Idiomas

<details>
<summary><b>🇪🇸 Español — Guía completa</b></summary>

### ¿Qué es TINAE? (No es un emulador)
**TINAE no es un emulador tradicional de Android** como BlueStacks, LDPlayer o Nox. Automatiza la instalación y configuración del **Subsistema de Windows para Android™ (WSA)** para que las aplicaciones `.apk` y `.xapk` se ejecuten **de forma nativa como ventanas independientes de Windows 11**, con accesos directos reales, portapapeles compartido e instalación con doble clic.

### Requisitos del Sistema (Solo Windows 11)
> **⚠️ Exclusivo para Windows 11:** TINAE funciona únicamente en **Windows 11 (Compilación 22000 o superior, incluyendo 23H2 / 24H2 / IoT Enterprise LTSC)**.  
> **Windows 10 está bloqueado intencionalmente y no tiene soporte**, ya que forzar WSA en Windows 10 provoca cierres críticos e integración rota con el sistema.

* **SO:** Windows 11 (x64 o ARM64), Compilación `22000+` | **Virtualización:** Activada en BIOS (**Intel VT-x** o **AMD-V / SVM**) | **RAM:** 8 GB mín. (16 GB rec.) | **Espacio:** ~4 GB libres.

### Características y Tutorial Paso a Paso
* **Diagnóstico preventivo, descarga anti-CGNAT, Modo de desarrollador automático, doble clic en `.apk`/`.xapk` con WSA PacMan, desinstalación limpia y 13 idiomas.**
1. **Activa la virtualización en BIOS** (Intel VT-x o AMD SVM).
2. **Descarga `TINAE.exe`** desde [Releases](https://github.com/EvaProject-Netzach/ThisIsNotAndroidEmulator/releases/latest) y ejecútalo.
3. **Marca tus opciones** (Google Play Store / GApps, Modo de desarrollador, WSA PacMan, F-Droid, Aurora Store o `.apk` personalizado) y pulsa **«Instalar»**.
4. **Acepta la depuración USB (ADB)** en Android y pulsa **«Aplicar automáticamente»** en el aviso final de asociación `.apk`.
5. **Abre cualquier `.apk` o `.xapk` con doble clic** para instalarlo y ejecutarlo de forma nativa.

### Créditos, Feedback y Aviso Legal
* Proyecto **libre y sin fines de lucro**: [Reportar un Bug](https://github.com/EvaProject-Netzach/ThisIsNotAndroidEmulator/issues/new?labels=bug&title=%5BBug%5D%3A+) (adjunta `%LOCALAPPDATA%\TINAE\logs\`) | [Proponer Mejora](https://github.com/EvaProject-Netzach/ThisIsNotAndroidEmulator/issues/new?labels=enhancement&title=%5BFeature%5D%3A+).
* **Créditos:** [MustardChef/WSABuilds](https://github.com/MustardChef/WSABuilds), [alesimula/wsa_pacman](https://github.com/alesimula/wsa_pacman), `adb` y `7zr.exe`.
* **Aviso:** Sin afiliación con Microsoft Corporation ni Google LLC. Uso bajo responsabilidad propia. *Nota: Se utilizó asistencia de IA durante el desarrollo para resolver errores complejos de compatibilidad UWP/AppModel y asociaciones de shell en Windows 11.*

</details>

<details>
<summary><b>🇷🇺 Русский — Полное руководство</b></summary>

### Что такое TINAE? (Это не эмулятор)
**TINAE — это не классический эмулятор Android** вроде BlueStacks или LDPlayer. Утилита автоматизирует развёртывание **Windows Subsystem for Android™ (WSA)**, позволяя запускать `.apk` и `.xapk` **нативно как обычные окна Windows 11**.

### Системные требования (только Windows 11)
> **⚠️ Только Windows 11 (сборка 22000+):** Windows 10 намеренно заблокирована из-за критической нестабильности неофициальных портов WSA.

* **ОС:** Windows 11 (x64/ARM64), сборка `22000+` | **Виртуализация:** включена в BIOS (**Intel VT-x** / **AMD SVM**) | **ОЗУ:** от 8 ГБ | **Диск:** ~4 ГБ.

### Инструкция и примечания
1. Включите виртуализацию в BIOS и запустите `TINAE.exe` из [Releases](https://github.com/EvaProject-Netzach/ThisIsNotAndroidEmulator/releases/latest).
2. Выберите GApps, режим разработчика и WSA PacMan, затем нажмите **«Установить»**.
3. Разрешите отладку по ADB в окне Android и нажмите **«Применить автоматически»** для привязки `.apk`.
4. Открывайте `.apk` и `.xapk` двойным щелчком.
* **Open Source (некоммерческий проект):** [Сообщить об ошибке](https://github.com/EvaProject-Netzach/ThisIsNotAndroidEmulator/issues/new?labels=bug&title=%5BBug%5D%3A+) | [Предложить идею](https://github.com/EvaProject-Netzach/ThisIsNotAndroidEmulator/issues/new?labels=enhancement&title=%5BFeature%5D%3A+).
* **Благодарности:** [MustardChef/WSABuilds](https://github.com/MustardChef/WSABuilds), [alesimula/wsa_pacman](https://github.com/alesimula/wsa_pacman), `adb`, `7zr.exe`. Не связано с Microsoft или Google. *При разработке использовался ИИ для устранения сложных ошибок совместимости UWP/AppModel в Windows 11.*

</details>

<details>
<summary><b>🇯🇵 日本語 — ガイドと詳細</b></summary>

### TINAE とは？（エミュレーターではありません）
**TINAE は BlueStacks のような従来のエミュレーターではありません。** **Windows Subsystem for Android™ (WSA)** の導入を自動化し、`.apk` / `.xapk` アプリを **Windows 11 の独立したウィンドウとしてネイティブ実行**します。

### システム要件（Windows 11 専用）
> **⚠️ Windows 11 限定（ビルド 22000 以上）:** Windows 10 は深刻なクラッシュを引き起こすため意図的にブロックされており非対応です。

* **OS:** Windows 11 (x64/ARM64) `22000+` | **仮想化:** BIOS で **Intel VT-x** / **AMD SVM** 有効 | **メモリ:** 8GB 以上 | **空き容量:** 約 4GB。

### 使い方とクレジット
1. BIOS で仮想化を有効にし、[Releases](https://github.com/EvaProject-Netzach/ThisIsNotAndroidEmulator/releases/latest) から `TINAE.exe` を起動します。
2. オプション（Google Play ストア、開発者モード、WSA PacMan）を選択して **「インストール」** をクリックします。
3. USB デバッグを許可し、最終画面で **「自動適用」** を押すと `.apk` をダブルクリックでインストール可能になります。
* **無料・非営利オープンソース:** [バグ報告](https://github.com/EvaProject-Netzach/ThisIsNotAndroidEmulator/issues/new?labels=bug&title=%5BBug%5D%3A+) | [機能提案](https://github.com/EvaProject-Netzach/ThisIsNotAndroidEmulator/issues/new?labels=enhancement&title=%5BFeature%5D%3A+).
* **クレジット:** [MustardChef/WSABuilds](https://github.com/MustardChef/WSABuilds), [alesimula/wsa_pacman](https://github.com/alesimula/wsa_pacman), `adb`, `7zr.exe`. Microsoft および Google とは無関係です。*Windows 11 の UWP/AppModel 互換性問題の解析に AI 支援を活用しています。*

</details>

<details>
<summary><b>🇰🇷 한국어 — 사용 가이드</b></summary>

### TINAE란 무엇인가요? (에뮬레이터가 아닙니다)
**TINAE는 BlueStacks 같은 기존 에뮬레이터가 아닙니다.** **Windows Subsystem for Android™ (WSA)** 구성을 자동화하여 `.apk` 및 `.xapk` 앱을 **Windows 11의 독립된 데스크톱 창으로 네이티브 실행**합니다.

### 시스템 요구 사항 (Windows 11 전용)
> **⚠️ Windows 11 전용 (빌드 22000 이상):** Windows 10은 심각한 오류와 충돌로 인해 의도적으로 차단되어 지원하지 않습니다.

* **OS:** Windows 11 (x64/ARM64) `22000+` | **가상화:** BIOS에서 **Intel VT-x** / **AMD SVM** 활성화 | **RAM:** 8GB 이상 | **저장 공간:** 약 4GB.

### 사용 방법 및 안내
1. BIOS 가상화를 켠 후 [Releases](https://github.com/EvaProject-Netzach/ThisIsNotAndroidEmulator/releases/latest)에서 `TINAE.exe`를 실행합니다.
2. 옵션(Google Play 스토어, 개발자 모드, WSA PacMan)을 선택하고 **「설치」**를 클릭합니다.
3. USB 디버깅을 허용하고 마지막 창에서 **「자동 적용」**을 누르면 `.apk` 더블 클릭 설치가 완료됩니다.
* **무료 비영리 오픈 소스:** [버그 신고](https://github.com/EvaProject-Netzach/ThisIsNotAndroidEmulator/issues/new?labels=bug&title=%5BBug%5D%3A+) | [기능 제안](https://github.com/EvaProject-Netzach/ThisIsNotAndroidEmulator/issues/new?labels=enhancement&title=%5BFeature%5D%3A+).
* **크레딧:** [MustardChef/WSABuilds](https://github.com/MustardChef/WSABuilds), [alesimula/wsa_pacman](https://github.com/alesimula/wsa_pacman), `adb`, `7zr.exe`. Microsoft 및 Google과 무관합니다. *Windows 11 UWP/AppModel 호환성 오류 해결을 위해 개발 중 AI 도구를 활용했습니다.*

</details>

<details>
<summary><b>🇧🇷 Português — Guia Completo</b></summary>

### O que é o TINAE? (Não é um emulador)
**O TINAE não é um emulador tradicional** como BlueStacks ou LDPlayer. Ele automatiza o **Windows Subsystem for Android™ (WSA)** para rodar `.apk` e `.xapk` **nativamente como janelas independentes do Windows 11**.

### Requisitos do Sistema (Apenas Windows 11)
> **⚠️ Exclusivo para Windows 11 (Build 22000+):** O Windows 10 é bloqueado intencionalmente por causar travamentos graves e falhas de integração.

* **SO:** Windows 11 (x64/ARM64) `22000+` | **Virtualização:** Ativada na BIOS (**Intel VT-x** / **AMD SVM**) | **RAM:** 8 GB mín. | **Espaço:** ~4 GB.

### Tutorial e Créditos
1. Ative a virtualização na BIOS e execute o `TINAE.exe` baixado em [Releases](https://github.com/EvaProject-Netzach/ThisIsNotAndroidEmulator/releases/latest).
2. Marque Google Play Store (GApps), Modo Desenvolvedor e WSA PacMan e clique em **«Instalar»**.
3. Permita a depuração ADB e clique em **«Aplicar automaticamente»** na etapa final para abrir `.apk` com clique duplo.
* **Código Aberto Sem Fins Lucrativos:** [Reportar Bug](https://github.com/EvaProject-Netzach/ThisIsNotAndroidEmulator/issues/new?labels=bug&title=%5BBug%5D%3A+) | [Sugerir Melhoria](https://github.com/EvaProject-Netzach/ThisIsNotAndroidEmulator/issues/new?labels=enhancement&title=%5BFeature%5D%3A+).
* **Créditos:** [MustardChef/WSABuilds](https://github.com/MustardChef/WSABuilds), [alesimula/wsa_pacman](https://github.com/alesimula/wsa_pacman), `adb`, `7zr.exe`. Sem vínculo com Microsoft ou Google. *Assistentes de IA foram usados para diagnosticar erros complexos de compatibilidade UWP/AppModel no Windows 11.*

</details>

<details>
<summary><b>🇫🇷 Français — Guide Complet</b></summary>

### Qu'est-ce que TINAE ? (Ce n'est pas un émulateur)
**TINAE n'est pas un émulateur Android classique** comme BlueStacks ou LDPlayer. Il automatise **Windows Subsystem for Android™ (WSA)** pour exécuter vos `.apk` et `.xapk` **nativement comme de vraies fenêtres Windows 11**.

### Configuration Requise (Windows 11 Uniquement)
> **⚠️ Exclusif à Windows 11 (Build 22000+) :** Windows 10 est volontairement bloqué en raison d'instabilités et de plantages critiques.

* **OS :** Windows 11 (x64/ARM64) `22000+` | **Virtualisation :** Activée dans le BIOS (**Intel VT-x** / **AMD SVM**) | **RAM :** 8 Go min. | **Espace :** ~4 Go.

### Tutoriel et Mentions Légales
1. Activez la virtualisation dans le BIOS et lancez `TINAE.exe` depuis [Releases](https://github.com/EvaProject-Netzach/ThisIsNotAndroidEmulator/releases/latest).
2. Cochez Google Play Store (GApps), Mode développeur et WSA PacMan, puis cliquez sur **« Installer »**.
3. Autorisez le débogage ADB et cliquez sur **« Appliquer automatiquement »** pour ouvrir les `.apk` par double-clic.
* **Projet Open Source Gratuit :** [Signaler un Bug](https://github.com/EvaProject-Netzach/ThisIsNotAndroidEmulator/issues/new?labels=bug&title=%5BBug%5D%3A+) | [Proposer une Idée](https://github.com/EvaProject-Netzach/ThisIsNotAndroidEmulator/issues/new?labels=enhancement&title=%5BFeature%5D%3A+).
* **Crédits :** [MustardChef/WSABuilds](https://github.com/MustardChef/WSABuilds), [alesimula/wsa_pacman](https://github.com/alesimula/wsa_pacman), `adb`, `7zr.exe`. Non affilié à Microsoft ou Google. *Des assistants IA ont été utilisés pour diagnostiquer des problèmes complexes de compatibilité UWP/AppModel sous Windows 11.*

</details>

<details>
<summary><b>🇩🇪 Deutsch — Vollständige Anleitung</b></summary>

### Was ist TINAE? (Kein Emulator)
**TINAE ist kein klassischer Emulator** wie BlueStacks oder LDPlayer. Es automatisiert **Windows Subsystem for Android™ (WSA)**, sodass `.apk`- und `.xapk`-Apps **nativ als eigenständige Windows-11-Fenster laufen**.

### Systemanforderungen (Nur Windows 11)
> **⚠️ Nur Windows 11 (Build 22000+):** Windows 10 wird absichtlich blockiert, da WSA-Backports zu schweren Abstürzen führen.

* **OS:** Windows 11 (x64/ARM64) `22000+` | **Virtualisierung:** Im BIOS aktiviert (**Intel VT-x** / **AMD SVM**) | **RAM:** mind. 8 GB | **Speicher:** ~4 GB.

### Anleitung & Hinweise
1. Virtualisierung im BIOS aktivieren und `TINAE.exe` aus [Releases](https://github.com/EvaProject-Netzach/ThisIsNotAndroidEmulator/releases/latest) starten.
2. Google Play Store (GApps), Entwicklermodus und WSA PacMan wählen und auf **„Installieren“** klicken.
3. ADB-Debugging zulassen und im Abschlussfenster **„Automatisch anwenden“** klicken, um `.apk`-Dateien per Doppelklick zu installieren.
* **Kostenloses Open-Source-Projekt:** [Fehler melden](https://github.com/EvaProject-Netzach/ThisIsNotAndroidEmulator/issues/new?labels=bug&title=%5BBug%5D%3A+) | [Idee vorschlagen](https://github.com/EvaProject-Netzach/ThisIsNotAndroidEmulator/issues/new?labels=enhancement&title=%5BFeature%5D%3A+).
* **Credits:** [MustardChef/WSABuilds](https://github.com/MustardChef/WSABuilds), [alesimula/wsa_pacman](https://github.com/alesimula/wsa_pacman), `adb`, `7zr.exe`. Nicht verbunden mit Microsoft oder Google. *KI-Assistenten wurden eingesetzt, um komplexe UWP/AppModel-Kompatibilitätsfehler unter Windows 11 zu beheben.*

</details>

<details>
<summary><b>🇮🇹 Italiano — Guida Completa</b></summary>

### Cos'è TINAE? (Non è un emulatore)
**TINAE non è un emulatore tradizionale** come BlueStacks o LDPlayer. Automatizza **Windows Subsystem for Android™ (WSA)** per eseguire file `.apk` e `.xapk` **nativamente come finestre indipendenti di Windows 11**.

### Requisiti di Sistema (Solo Windows 11)
> **⚠️ Solo Windows 11 (Build 22000+):** Windows 10 è bloccato intenzionalmente a causa di gravi crash e instabilità.

* **SO:** Windows 11 (x64/ARM64) `22000+` | **Virtualizzazione:** Abilitata nel BIOS (**Intel VT-x** / **AMD SVM**) | **RAM:** 8 GB min. | **Spazio:** ~4 GB.

### Tutorial e Note Legali
1. Abilita la virtualizzazione nel BIOS e avvia `TINAE.exe` da [Releases](https://github.com/EvaProject-Netzach/ThisIsNotAndroidEmulator/releases/latest).
2. Seleziona Google Play Store (GApps), Modalità sviluppatore e WSA PacMan, poi clicca su **«Installa»**.
3. Consenti il debug ADB e clicca su **«Applica automaticamente»** per installare i file `.apk` con doppio clic.
* **Progetto Open Source Gratuito:** [Segnala un Bug](https://github.com/EvaProject-Netzach/ThisIsNotAndroidEmulator/issues/new?labels=bug&title=%5BBug%5D%3A+) | [Proponi una Modifica](https://github.com/EvaProject-Netzach/ThisIsNotAndroidEmulator/issues/new?labels=enhancement&title=%5BFeature%5D%3A+).
* **Crediti:** [MustardChef/WSABuilds](https://github.com/MustardChef/WSABuilds), [alesimula/wsa_pacman](https://github.com/alesimula/wsa_pacman), `adb`, `7zr.exe`. Non affiliato a Microsoft o Google. *Assistenti IA sono stati utilizzati per diagnosticare complessi errori di compatibilità UWP/AppModel su Windows 11.*

</details>

<details>
<summary><b>🇵🇱 Polski — Pełny Przewodnik</b></summary>

### Czym jest TINAE? (To nie jest emulator)
**TINAE nie jest tradycyjnym emulatorem** jak BlueStacks czy LDPlayer. Automatyzuje **Windows Subsystem for Android™ (WSA)**, aby uruchamiać aplikacje `.apk` i `.xapk` **natywnie jako samodzielne okna Windows 11**.

### Wymagania systemowe (Tylko Windows 11)
> **⚠️ Tylko Windows 11 (kompilacja 22000+):** Windows 10 jest celowo zablokowany z powodu krytycznych błędów i niestabilności.

* **System:** Windows 11 (x64/ARM64) `22000+` | **Wirtualizacja:** Włączona w BIOS (**Intel VT-x** / **AMD SVM**) | **RAM:** min. 8 GB | **Miejsce:** ~4 GB.

### Instrukcja i informacje
1. Włącz wirtualizację w BIOS i uruchom `TINAE.exe` z [Releases](https://github.com/EvaProject-Netzach/ThisIsNotAndroidEmulator/releases/latest).
2. Wybierz Google Play Store (GApps), Tryb dewelopera i WSA PacMan, a następnie kliknij **„Zainstaluj”**.
3. Zezwól na debugowanie ADB i kliknij **„Zastosuj automatycznie”**, aby instalować pliki `.apk` dwukrotnym kliknięciem.
* **Darmowy Projekt Open Source:** [Zgłoś błąd](https://github.com/EvaProject-Netzach/ThisIsNotAndroidEmulator/issues/new?labels=bug&title=%5BBug%5D%3A+) | [Zaproponuj zmianę](https://github.com/EvaProject-Netzach/ThisIsNotAndroidEmulator/issues/new?labels=enhancement&title=%5BFeature%5D%3A+).
* **Podziękowania:** [MustardChef/WSABuilds](https://github.com/MustardChef/WSABuilds), [alesimula/wsa_pacman](https://github.com/alesimula/wsa_pacman), `adb`, `7zr.exe`. Brak powiązań z Microsoft ani Google. *Podczas tworzenia wykorzystano AI do diagnozowania złożonych błędów zgodności UWP/AppModel w Windows 11.*

</details>

<details>
<summary><b>🇨🇳 简体中文 — 完整说明</b></summary>

### 什么是 TINAE？（它不是模拟器）
**TINAE 不是 BlueStacks 或雷电那样的传统模拟器。** 它自动部署 **Windows Subsystem for Android™ (WSA)**，让 `.apk` 和 `.xapk` 应用**以独立的 Windows 11 原生桌面窗口直接运行**。

### 系统要求（仅限 Windows 11）
> **⚠️ 仅支持 Windows 11（内部版本 22000+）：** 已主动屏蔽 Windows 10，强行移植会导致严重闪退与系统异常。

* **系统：** Windows 11 (x64/ARM64) `22000+` | **虚拟化：** BIOS 开启 **Intel VT-x** / **AMD SVM** | **内存：** 8 GB 以上 | **空间：** 约 4 GB。

### 使用步骤与声明
1. 在 BIOS 中开启虚拟化，从 [Releases](https://github.com/EvaProject-Netzach/ThisIsNotAndroidEmulator/releases/latest) 下载并运行 `TINAE.exe`。
2. 勾选 Google Play 商店 (GApps)、开发人员模式与 WSA PacMan，点击**“安装”**。
3. 允许 ADB 调试并在最后弹窗点击**“自动应用”**，即可双击安装任意 `.apk` / `.xapk`。
* **免费非营利开源项目：** [报告 Bug](https://github.com/EvaProject-Netzach/ThisIsNotAndroidEmulator/issues/new?labels=bug&title=%5BBug%5D%3A+) | [提出建议](https://github.com/EvaProject-Netzach/ThisIsNotAndroidEmulator/issues/new?labels=enhancement&title=%5BFeature%5D%3A+).
* **致谢：** [MustardChef/WSABuilds](https://github.com/MustardChef/WSABuilds)、[alesimula/wsa_pacman](https://github.com/alesimula/wsa_pacman)、`adb`、`7zr.exe`。与 Microsoft 或 Google 无任何关联。*开发过程中借助了 AI 排查 Windows 11 下复杂的 UWP/AppModel 兼容性错误。*

</details>

<details>
<summary><b>🇹🇼 繁體中文 — 完整說明</b></summary>

### 什麼是 TINAE？（它不是模擬器）
**TINAE 不是 BlueStacks 或雷電這類傳統模擬器。** 它自動部署 **Windows Subsystem for Android™ (WSA)**，讓 `.apk` 與 `.xapk` 應用程式**以獨立的 Windows 11 原生桌面視窗直接執行**。

### 系統需求（僅限 Windows 11）
> **⚠️ 僅支援 Windows 11（組建 22000+）：** 已主動封鎖 Windows 10，強行移植會導致嚴重閃退與系統異常。

* **系統：** Windows 11 (x64/ARM64) `22000+` | **虛擬化：** BIOS 開啟 **Intel VT-x** / **AMD SVM** | **記憶體：** 8 GB 以上 | **空間：** 約 4 GB。

### 使用步驟與聲明
1. 在 BIOS 中開啟虛擬化，從 [Releases](https://github.com/EvaProject-Netzach/ThisIsNotAndroidEmulator/releases/latest) 下載並執行 `TINAE.exe`。
2. 勾選 Google Play 商店 (GApps)、開發人員模式與 WSA PacMan，點擊**「安裝」**。
3. 允許 ADB 偵錯並在最後彈窗點擊**「自動套用」**，即可雙擊安裝任意 `.apk` / `.xapk`。
* **免費非營利開源專案：** [回報 Bug](https://github.com/EvaProject-Netzach/ThisIsNotAndroidEmulator/issues/new?labels=bug&title=%5BBug%5D%3A+) | [提出建議](https://github.com/EvaProject-Netzach/ThisIsNotAndroidEmulator/issues/new?labels=enhancement&title=%5BFeature%5D%3A+).
* **致謝：** [MustardChef/WSABuilds](https://github.com/MustardChef/WSABuilds)、[alesimula/wsa_pacman](https://github.com/alesimula/wsa_pacman)、`adb`、`7zr.exe`。與 Microsoft 或 Google 無任何關聯。*開發過程中借助了 AI 排查 Windows 11 下複雜的 UWP/AppModel 相容性錯誤。*

</details>

<details>
<summary><b>🇮🇳 हिन्दी — संपूर्ण मार्गदर्शिका</b></summary>

### TINAE क्या है? (यह एमुलेटर नहीं है)
**TINAE BlueStacks या LDPlayer जैसा पारंपरिक एमुलेटर नहीं है।** यह **Windows Subsystem for Android™ (WSA)** को स्वचालित करता है ताकि `.apk` और `.xapk` ऐप्स **Windows 11 की स्वतंत्र विंडो के रूप में नेटिव चल सकें**।

### सिस्टम आवश्यकताएं (केवल Windows 11)
> **⚠️ केवल Windows 11 (बिल्ड 22000+):** गंभीर क्रैश के कारण Windows 10 को जानबूझकर ब्लॉक किया गया है।

* **OS:** Windows 11 (x64/ARM64) `22000+` | **वर्चुअलाइज़ेशन:** BIOS में **Intel VT-x** / **AMD SVM** सक्षम | **RAM:** न्यूनतम 8 GB | **स्टोरेज:** ~4 GB।

### चरण और अस्वीकरण
1. BIOS में वर्चुअलाइज़ेशन चालू करें और [Releases](https://github.com/EvaProject-Netzach/ThisIsNotAndroidEmulator/releases/latest) से `TINAE.exe` चलाएं।
2. Google Play Store (GApps), डेवलपर मोड और WSA PacMan चुनकर **“इंस्टॉल करें”** दबाएं।
3. ADB डिबगिंग की अनुमति दें और अंतिम विंडो में **“स्वचालित रूप से लागू करें”** दबाएं।
* **निःशुल्क ओपन-सोर्स प्रोजेक्ट:** [बग रिपोर्ट करें](https://github.com/EvaProject-Netzach/ThisIsNotAndroidEmulator/issues/new?labels=bug&title=%5BBug%5D%3A+) | [सुझाव दें](https://github.com/EvaProject-Netzach/ThisIsNotAndroidEmulator/issues/new?labels=enhancement&title=%5BFeature%5D%3A+).
* **श्रेय:** [MustardChef/WSABuilds](https://github.com/MustardChef/WSABuilds), [alesimula/wsa_pacman](https://github.com/alesimula/wsa_pacman), `adb`, `7zr.exe`। Microsoft या Google से संबद्ध नहीं है। *Windows 11 में जटिल UWP/AppModel संगतता त्रुटियों को हल करने के लिए AI सहायता का उपयोग किया गया है।*

</details>
