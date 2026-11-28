"""Windows prerequisite enablement, persistent WSA staging, and Appx registration."""

from __future__ import annotations

import os
import re
import shutil
import socket
import subprocess
import threading
import time
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Callable, Optional

from .logger import DualLogger
from .models import DismFeatureStatus
from .paths import get_app_data_dir
from .runner import CommandExecutionError, CommandRunner

try:
    import winreg  # type: ignore[import-not-found]
except ImportError:  # pragma: no cover - non-Windows platforms
    winreg = None  # type: ignore[assignment]

DISM_EXIT_REBOOT_REQUIRED = 3010
DEFAULT_FEATURES = ("VirtualMachinePlatform", "HypervisorPlatform")
APP_MODEL_UNLOCK_KEY = r"SOFTWARE\Microsoft\Windows\CurrentVersion\AppModelUnlock"


class WsaInstallError(RuntimeError):
    """Raised when DISM feature enablement, staging, or WSA registration fails."""


def get_wsa_install_dir(base_dir: Optional[Path] = None) -> Path:
    """Return the persistent directory where WSA files live after registration."""
    root = base_dir if base_dir is not None else get_app_data_dir()
    wsa_dir = root / "WSA"
    wsa_dir.mkdir(parents=True, exist_ok=True)
    return wsa_dir


def ensure_dism_features(
    features: list[DismFeatureStatus],
    runner: CommandRunner,
    logger: DualLogger,
) -> bool:
    """Enable missing DISM optional features required for WSA.

    Args:
        features: Detected feature statuses from ``system_check``.
        runner: CommandRunner instance for live command logging.
        logger: DualLogger instance.

    Returns:
        ``True`` if Windows requires a reboot to complete feature activation,
        ``False`` otherwise.

    Raises:
        WsaInstallError: If DISM fails with an unexpected error code.
    """
    missing = [f.name for f in features if f.enabled is False]
    if not features:
        missing = list(DEFAULT_FEATURES)

    if not missing:
        logger.info("All required DISM features are already enabled.", source="wsa_installer")
        return False

    reboot_required = False
    for feature_name in missing:
        logger.info(
            f"Enabling Windows optional feature '{feature_name}' via DISM...",
            source="wsa_installer",
        )
        try:
            result = runner.run(
                [
                    "dism",
                    "/Online",
                    "/Enable-Feature",
                    f"/FeatureName:{feature_name}",
                    "/All",
                    "/NoRestart",
                    "/English",
                ],
                timeout=300.0,
                source="wsa_installer",
            )
        except CommandExecutionError as exc:
            raise WsaInstallError(
                f"Failed to execute DISM for '{feature_name}': {exc}"
            ) from exc

        if result.returncode == DISM_EXIT_REBOOT_REQUIRED:
            reboot_required = True
            logger.warning(
                f"DISM enabled '{feature_name}' (exit 3010: reboot required).",
                source="wsa_installer",
            )
        elif result.returncode == 0:
            if "restart windows" in result.stdout.lower():
                reboot_required = True
                logger.warning(
                    f"DISM enabled '{feature_name}' and requested a Windows restart.",
                    source="wsa_installer",
                )
            else:
                logger.info(
                    f"DISM enabled '{feature_name}' without requiring a reboot.",
                    source="wsa_installer",
                )
        else:
            raise WsaInstallError(
                f"DISM failed enabling '{feature_name}' with exit code {result.returncode}."
            )

    if reboot_required:
        logger.warning(
            "A system reboot is required before WSA can be registered. "
            "Please restart Windows and run TINAE again.",
            source="wsa_installer",
        )

    return reboot_required


def find_wsa_manifest_dir(extracted_dir: Path) -> Path:
    """Locate the directory containing ``AppxManifest.xml`` inside ``extracted_dir``."""
    direct = extracted_dir / "AppxManifest.xml"
    if direct.is_file():
        return extracted_dir

    matches = sorted(extracted_dir.rglob("AppxManifest.xml"))
    if not matches:
        raise WsaInstallError(
            f"Could not find AppxManifest.xml inside extracted directory: {extracted_dir}"
        )
    return matches[0].parent


def stage_wsa_files(
    extracted_dir: Path,
    logger: DualLogger,
    *,
    install_dir: Optional[Path] = None,
) -> Path:
    """Copy extracted WSA files to a persistent directory that is never deleted.

    WSA runs directly from the registered folder, so files must reside in a
    persistent location such as ``%LOCALAPPDATA%\\TINAE\\WSA``.
    """
    source_dir = find_wsa_manifest_dir(extracted_dir)
    target_dir = install_dir if install_dir is not None else get_wsa_install_dir()

    if source_dir.resolve() == target_dir.resolve():
        logger.info(
            f"WSA files already staged in persistent directory: {target_dir}",
            source="wsa_installer",
        )
        return target_dir

    logger.info(
        f"Copying WSA files to persistent directory {target_dir}...",
        source="wsa_installer",
    )

    if target_dir.exists():
        shutil.rmtree(target_dir)
    shutil.copytree(source_dir, target_dir)

    manifest = target_dir / "AppxManifest.xml"
    if not manifest.is_file():
        raise WsaInstallError(
            f"Staging incomplete: AppxManifest.xml missing at {manifest}"
        )

    logger.info("WSA files staged persistently.", source="wsa_installer")
    return target_dir


def ensure_sideloading_enabled(logger: DualLogger) -> None:
    """Enable AppX sideloading and developer unlock in the Windows registry.

    Sets ``AllowAllTrustedApps = 1`` and ``AllowDevelopmentWithoutDevLicense = 1``
    under ``HKLM\\SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\AppModelUnlock``
    to prevent ``0x80073CFF`` errors on LTSC/Enterprise editions.
    """
    if winreg is None:
        logger.warning(
            "winreg unavailable; skipping AppModelUnlock registry configuration.",
            source="wsa_installer",
        )
        return

    logger.info(
        "Ensuring AppX sideloading and developer mode are enabled in registry...",
        source="wsa_installer",
    )
    try:
        with winreg.CreateKeyEx(
            winreg.HKEY_LOCAL_MACHINE,
            APP_MODEL_UNLOCK_KEY,
            0,
            winreg.KEY_SET_VALUE,
        ) as key:
            winreg.SetValueEx(key, "AllowAllTrustedApps", 0, winreg.REG_DWORD, 1)
            winreg.SetValueEx(
                key, "AllowDevelopmentWithoutDevLicense", 0, winreg.REG_DWORD, 1
            )
    except OSError as exc:
        raise WsaInstallError(
            f"Failed to enable AppModelUnlock sideloading keys in registry: {exc}"
        ) from exc

    logger.info(
        "Enabled AllowAllTrustedApps=1 and AllowDevelopmentWithoutDevLicense=1.",
        source="wsa_installer",
    )


def strip_apk_file_association_from_manifest(
    manifest_path: Path,
    logger: DualLogger,
) -> bool:
    """Remove any ``.apk`` ``windows.fileTypeAssociation`` from ``AppxManifest.xml``.

    Preserves all other extensions such as ``windows.protocol`` (``wsa://``)
    so Windows 11 does not show an app-chooser prompt between WSA and TINAE.
    """
    raw_xml = manifest_path.read_text(encoding="utf-8")
    for prefix, uri in re.findall(r'xmlns:([A-Za-z0-9_.-]+)="([^"]+)"', raw_xml):
        ET.register_namespace(prefix, uri)
    default_ns = re.search(r'xmlns="([^"]+)"', raw_xml)
    if default_ns:
        ET.register_namespace("", default_ns.group(1))

    tree = ET.parse(manifest_path)
    root = tree.getroot()
    removed = False

    for parent in root.iter():
        for child in list(parent):
            if not child.tag.endswith("Extension"):
                continue
            if child.attrib.get("Category") != "windows.fileTypeAssociation":
                continue
            file_types = [
                (elem.text or "").strip().lower()
                for elem in child.iter()
                if elem.tag.endswith("FileType")
            ]
            if any(ft in {".apk", "apk", ".xapk", "xapk"} for ft in file_types):
                parent.remove(child)
                removed = True

    if removed:
        tree.write(manifest_path, encoding="utf-8", xml_declaration=True)
        logger.info(
            "Removed competing .apk fileTypeAssociation from AppxManifest.xml.",
            source="wsa_installer",
        )
    return removed


def register_wsa_package(
    wsa_dir: Path,
    runner: CommandRunner,
    logger: DualLogger,
) -> None:
    """Register the staged WSA package via PowerShell ``Add-AppxPackage``."""
    manifest_path = wsa_dir / "AppxManifest.xml"
    if not manifest_path.is_file():
        raise WsaInstallError(f"AppxManifest.xml not found at {manifest_path}")

    ensure_sideloading_enabled(logger)
    strip_apk_file_association_from_manifest(manifest_path, logger)

    logger.info(
        f"Registering WSA package from {manifest_path}...",
        source="wsa_installer",
    )
    escaped_manifest = str(manifest_path).replace("'", "''")
    ps_command = (
        f"Add-AppxPackage -Register '{escaped_manifest}' -ForceApplicationShutdown"
    )

    try:
        runner.run(
            [
                "powershell",
                "-NoProfile",
                "-Command",
                ps_command,
            ],
            cwd=wsa_dir,
            timeout=300.0,
            source="wsa_installer",
            check=True,
        )
    except CommandExecutionError as exc:
        raise WsaInstallError(f"Failed to register WSA package: {exc}") from exc

    verify_wsa_registered(runner, logger)
    logger.info("WSA package registered and verified successfully.", source="wsa_installer")


def verify_wsa_registered(
    runner: CommandRunner,
    logger: DualLogger,
) -> str:
    """Verify that ``MicrosoftCorporationII.WindowsSubsystemForAndroid`` is installed."""
    logger.info("Verifying WSA AppX package registration...", source="wsa_installer")
    ps_verify = (
        "(Get-AppxPackage -Name 'MicrosoftCorporationII.WindowsSubsystemForAndroid' "
        "-ErrorAction SilentlyContinue).PackageFullName"
    )
    try:
        result = runner.run(
            ["powershell", "-NoProfile", "-Command", ps_verify],
            timeout=30.0,
            source="wsa_installer",
            check=True,
        )
    except CommandExecutionError as exc:
        raise WsaInstallError(
            f"Failed to verify WSA package registration: {exc}"
        ) from exc

    package_full_name = result.stdout.strip()
    if not package_full_name:
        raise WsaInstallError(
            "WSA registration verification failed: "
            "MicrosoftCorporationII.WindowsSubsystemForAndroid was not found."
        )

    logger.info(
        f"Verified installed WSA package: {package_full_name}",
        source="wsa_installer",
    )
    return package_full_name


def is_wsa_installed(runner: CommandRunner, logger: DualLogger) -> bool:
    """Return True if ``MicrosoftCorporationII.WindowsSubsystemForAndroid`` is registered."""
    ps_check = (
        "(Get-AppxPackage -Name 'MicrosoftCorporationII.WindowsSubsystemForAndroid' "
        "-ErrorAction SilentlyContinue).PackageFullName"
    )
    try:
        result = runner.run(
            ["powershell", "-NoProfile", "-Command", ps_check],
            timeout=15.0,
            source="wsa_installer",
        )
        return result.succeeded and bool(result.stdout.strip())
    except CommandExecutionError as exc:
        logger.warning(f"Failed checking WSA package state: {exc}", source="wsa_installer")
        return False


WSA_PACKAGE_FAMILY = "MicrosoftCorporationII.WindowsSubsystemForAndroid_8wekyb3d8bbwe"
WSA_DEFAULT_APP_ID = "SettingsApp"
WSA_APP_USER_MODEL_ID = rf"shell:AppsFolder\{WSA_PACKAGE_FAMILY}!{WSA_DEFAULT_APP_ID}"
WSA_SETTINGS_HIVE = r"HKU\TINAE_WSA_SETTINGS"


def get_wsa_aumid(wsa_dir: Optional[Path] = None) -> str:
    """Read the first ``<Application Id="...">`` from ``AppxManifest.xml``."""
    root = wsa_dir if wsa_dir is not None else get_wsa_install_dir()
    manifest_path = root / "AppxManifest.xml"
    app_id = WSA_DEFAULT_APP_ID
    if manifest_path.is_file():
        try:
            tree = ET.parse(manifest_path)
            for elem in tree.getroot().iter():
                if elem.tag.endswith("Application") and elem.attrib.get("Id"):
                    app_id = elem.attrib["Id"].strip()
                    break
        except (ET.ParseError, OSError):
            pass
    return rf"shell:AppsFolder\{WSA_PACKAGE_FAMILY}!{app_id}"


def get_wsa_settings_dat_path() -> Path:
    """Return the path to WSA's UWP ``settings.dat`` file."""
    local_app_data = os.environ.get("LOCALAPPDATA")
    base = Path(local_app_data) if local_app_data else (Path.home() / "AppData" / "Local")
    return (
        base
        / "Packages"
        / "MicrosoftCorporationII.WindowsSubsystemForAndroid_8wekyb3d8bbwe"
        / "Settings"
        / "settings.dat"
    )


def _is_wsa_client_running(runner: CommandRunner) -> bool:
    """Return True if ``WsaClient.exe`` is currently running."""
    try:
        res = runner.run(
            ["tasklist", "/FI", "IMAGENAME eq WsaClient.exe", "/NH"],
            timeout=10.0,
            source="wsa_installer",
        )
        return res.succeeded and "wsaclient.exe" in res.stdout.lower()
    except CommandExecutionError:
        return False


def _find_wsa_settings_shortcut() -> Optional[Path]:
    """Find the WSA Settings ``.lnk`` under Start Menu\\Programs as fallback."""
    app_data = os.environ.get("APPDATA")
    base = Path(app_data) if app_data else (Path.home() / "AppData" / "Roaming")
    smenu = base / "Microsoft" / "Windows" / "Start Menu" / "Programs"
    if not smenu.is_dir():
        return None
    for lnk in sorted(smenu.rglob("*.lnk")):
        if "windows subsystem for android" in lnk.stem.lower():
            return lnk
    return None


def wake_wsa_android_vm(logger: Optional[DualLogger] = None) -> bool:
    """Launch ``WsaClient.exe /launch wsa://com.android.settings`` and minimize it."""
    local_app_data = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    wsa_client = (
        Path(local_app_data)
        / "Microsoft"
        / "WindowsApps"
        / WSA_PACKAGE_FAMILY
        / "WsaClient.exe"
    )
    if logger is not None:
        logger.info(
            "Waking WSA Android VM via WsaClient.exe /launch wsa://com.android.settings...",
            source="wsa_installer",
        )
    launched = False
    if wsa_client.is_file():
        try:
            subprocess.Popen(
                [str(wsa_client), "/launch", "wsa://com.android.settings"],
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            launched = True
        except OSError:
            pass
    if not launched:
        try:
            os.startfile("wsa://com.android.settings")  # type: ignore[attr-defined]
            launched = True
        except OSError as exc:
            if logger is not None:
                logger.warning(
                    f"Could not wake WSA Android VM: {exc}",
                    source="wsa_installer",
                )
            return False

    time.sleep(2.0)
    try:
        subprocess.run(
            [
                "powershell",
                "-NoProfile",
                "-Command",
                "Add-Type -AssemblyName UIAutomationClient; "
                "Add-Type -AssemblyName UIAutomationTypes; "
                "Add-Type -TypeDefinition 'using System; using System.Runtime.InteropServices; "
                "public class Win32Min { [DllImport(\"user32.dll\")] public static extern bool ShowWindowAsync(IntPtr hWnd, int nCmdShow); }'; "
                "$wins = [System.Windows.Automation.AutomationElement]::RootElement.FindAll("
                "[System.Windows.Automation.TreeScope]::Children, "
                "[System.Windows.Automation.Condition]::TrueCondition); "
                "foreach ($w in $wins) { "
                "$n = $w.Current.Name; "
                "if ($n -eq 'Settings' -or $n -eq 'Configuración') { "
                "$wp = $null; "
                "if ($w.TryGetCurrentPattern([System.Windows.Automation.WindowPattern]::Pattern, [ref]$wp)) { "
                "$wp.Close() } "
                "else { "
                "$h = [IntPtr]$w.Current.NativeWindowHandle; "
                "if ($h -ne [IntPtr]::Zero) { [Win32Min]::ShowWindowAsync($h, 6) | Out-Null } "
                "} "
                "} "
                "}",
            ],
            check=False,
            capture_output=True,
            timeout=5.0,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (OSError, subprocess.SubprocessError):
        pass
    return True


def launch_wsa(logger: DualLogger, *, wsa_dir: Optional[Path] = None) -> bool:
    """Wake WSA Android VM via ``WsaClient.exe /launch wsa://com.android.settings``."""
    del wsa_dir
    if wake_wsa_android_vm(logger):
        return True
    shortcut = _find_wsa_settings_shortcut()
    if shortcut is not None:
        try:
            os.startfile(str(shortcut))  # type: ignore[attr-defined]
            return True
        except OSError as lnk_exc:
            logger.warning(
                f"Could not launch WSA Start Menu shortcut: {lnk_exc}",
                source="wsa_installer",
            )
    return False


def is_wsa_adb_port_open(
    host: str = "127.0.0.1",
    port: int = 58526,
    timeout: float = 1.0,
) -> bool:
    """Return True if WSA's local Developer Mode ADB port is listening."""
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def close_android_settings_window(
    runner: CommandRunner,
    logger: DualLogger,
) -> None:
    """Close any open Android 'Settings' / 'Configuración' window via UI Automation."""
    ps_cmd = (
        "Add-Type -AssemblyName UIAutomationClient; "
        "Add-Type -AssemblyName UIAutomationTypes; "
        "Add-Type -TypeDefinition 'using System; using System.Runtime.InteropServices; "
        "public class Win32Close { [DllImport(\"user32.dll\")] public static extern bool PostMessage(IntPtr hWnd, uint Msg, IntPtr wParam, IntPtr lParam); }'; "
        "$wins = [System.Windows.Automation.AutomationElement]::RootElement.FindAll("
        "[System.Windows.Automation.TreeScope]::Children, "
        "[System.Windows.Automation.Condition]::TrueCondition); "
        "foreach ($w in $wins) { "
        "$n = $w.Current.Name; "
        "if ($n -eq 'Settings' -or $n -eq 'Configuración') { "
        "$wp = $null; "
        "if ($w.TryGetCurrentPattern([System.Windows.Automation.WindowPattern]::Pattern, [ref]$wp)) { "
        "$wp.Close() } "
        "else { "
        "$h = [IntPtr]$w.Current.NativeWindowHandle; "
        "if ($h -ne [IntPtr]::Zero) { [Win32Close]::PostMessage($h, 0x0010, [IntPtr]::Zero, [IntPtr]::Zero) | Out-Null } "
        "} "
        "} "
        "}"
    )
    try:
        runner.run(
            ["powershell", "-NoProfile", "-Command", ps_cmd],
            timeout=8.0,
            source="wsa_installer",
        )
    except CommandExecutionError as exc:
        logger.warning(
            f"Could not close Android Settings window: {exc}",
            source="wsa_installer",
        )


def enable_developer_mode_via_ui(
    runner: CommandRunner,
    logger: DualLogger,
    *,
    wsa_dir: Optional[Path] = None,
    app_data_dir: Optional[Path] = None,
    window_wait_seconds: float = 15.0,
    retry_interval: float = 6.0,
    port_wait_seconds: float = 15.0,
    on_before_adb_connect: Optional[Callable[[], None]] = None,
) -> bool:
    """Toggle official WSA Developer Mode via UI Automation and wait for ADB port."""
    try:
        if not is_wsa_adb_port_open():
            try:
                os.startfile("wsa-settings://")  # type: ignore[attr-defined]
            except OSError:
                launch_wsa(logger, wsa_dir=wsa_dir)
            time.sleep(2.5)

            ps_script = (
                "Add-Type -AssemblyName UIAutomationClient; "
                "Add-Type -AssemblyName UIAutomationTypes; "
                "Add-Type -AssemblyName System.Windows.Forms; "
                "$root = [System.Windows.Automation.AutomationElement]::RootElement; "
                "Add-Type -TypeDefinition 'using System; using System.Runtime.InteropServices; "
                "public class Win32Wsa { "
                "[DllImport(\"user32.dll\")] public static extern bool ShowWindowAsync(IntPtr hWnd, int nCmdShow); "
                "[DllImport(\"user32.dll\")] public static extern bool SetForegroundWindow(IntPtr hWnd); "
                "}'; "
                "$wsa = $null; $adv = $null; $hwnd = [IntPtr]::Zero; "
                "$deadline = (Get-Date).AddSeconds(10); "
                "while ((Get-Date) -lt $deadline -and -not $adv) { "
                "$wins = $root.FindAll([System.Windows.Automation.TreeScope]::Children, "
                "[System.Windows.Automation.Condition]::TrueCondition); "
                "foreach ($w in $wins) { "
                "$n = $w.Current.Name; "
                "if ($n -notlike '*Windows Subsystem for Android*' -and "
                "$n -notlike '*Subsistema de Windows para Android*') { continue }; "
                "$candHwnd = [IntPtr]$w.Current.NativeWindowHandle; "
                "if ($candHwnd -ne [IntPtr]::Zero) { "
                "[Win32Wsa]::ShowWindowAsync($candHwnd, 9) | Out-Null; "
                "[Win32Wsa]::SetForegroundWindow($candHwnd) | Out-Null; "
                "Start-Sleep -Milliseconds 900 "
                "}; "
                "$all = $w.FindAll([System.Windows.Automation.TreeScope]::Descendants, "
                "[System.Windows.Automation.Condition]::TrueCondition); "
                "foreach ($el in $all) { "
                "$name = $el.Current.Name; "
                "if ($name -eq 'Continue' -or $name -eq 'Continuar') { "
                "$cinv = $null; "
                "if ($el.TryGetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern, [ref]$cinv)) { "
                "$cinv.Invoke(); Start-Sleep -Seconds 1; "
                "$all = $w.FindAll([System.Windows.Automation.TreeScope]::Descendants, "
                "[System.Windows.Automation.Condition]::TrueCondition); "
                "break } "
                "} "
                "}; "
                "foreach ($el in $all) { "
                "$name = $el.Current.Name; "
                "if ($name -like '*Advanced settings*' -or $name -like '*Configuración avanzada*' -or "
                "$name -like '*Дополнительные параметры*' -or $name -like '*詳細設定*' -or "
                "$name -like '*고급 설정*' -or $name -like '*Configurações avançadas*' -or "
                "$name -like '*Paramètres avancés*' -or $name -like '*Erweiterte Einstellungen*' -or "
                "$name -like '*Impostazioni avanzate*' -or $name -like '*Ustawienia zaawansowane*' -or "
                "$name -like '*高级设置*' -or $name -like '*進階設定*' -or $name -like '*उन्नत सेटिंग्स*') "
                "{ $wsa = $w; $adv = $el; $hwnd = $candHwnd; break } "
                "}; "
                "if ($adv) { break } "
                "}; "
                "if (-not $adv) { Start-Sleep -Milliseconds 500 } "
                "}; "
                "if (-not $wsa -or -not $adv) { throw 'Advanced settings nav item not found' }; "
                "try { "
                "$sel = $null; "
                "if ($adv.TryGetCurrentPattern([System.Windows.Automation.SelectionItemPattern]::Pattern, [ref]$sel)) { "
                "$sel.Select() } "
                "else { "
                "$inv = $null; "
                "if ($adv.TryGetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern, [ref]$inv)) { "
                "$inv.Invoke() } "
                "}; "
                "Start-Sleep -Seconds 1; "
                "$all2 = $wsa.FindAll([System.Windows.Automation.TreeScope]::Descendants, "
                "[System.Windows.Automation.Condition]::TrueCondition); "
                "$devEl = $null; $dev = $null; "
                "foreach ($el in $all2) { "
                "$name = $el.Current.Name; "
                "if ($name -like '*Developer mode*' -or $name -like '*Modo de desarrollador*' -or "
                "$name -like '*Modo desarrollador*' -or $name -like '*Режим разработчика*' -or "
                "$name -like '*開発者モード*' -or $name -like '*개발자 모드*' -or "
                "$name -like '*Modo de desenvolvedor*' -or $name -like '*Mode développeur*' -or "
                "$name -like '*Entwicklermodus*' -or $name -like '*Modalità sviluppatore*' -or "
                "$name -like '*Tryb dewelopera*' -or $name -like '*开发人员模式*' -or "
                "$name -like '*開發人員模式*' -or $name -like '*डेवलपर मोड*') { "
                "$tp = $null; "
                "if ($el.TryGetCurrentPattern([System.Windows.Automation.TogglePattern]::Pattern, [ref]$tp)) { "
                "$devEl = $el; $dev = $tp; break } "
                "} "
                "}; "
                "if (-not $dev) { throw 'Developer mode toggle not found' }; "
                "try { $devEl.SetFocus() } catch {}; "
                "if ($dev.Current.ToggleState -eq [System.Windows.Automation.ToggleState]::Off) { "
                "$dev.Toggle(); "
                "Start-Sleep -Milliseconds 300; "
                "if ($dev.Current.ToggleState -eq [System.Windows.Automation.ToggleState]::Off) { "
                "[System.Windows.Forms.SendKeys]::SendWait(' ') } "
                "} "
                "} finally { "
                "if ($hwnd -ne [IntPtr]::Zero) { "
                "[Win32Wsa]::ShowWindowAsync($hwnd, 6) | Out-Null "
                "} else { "
                "$wp = $null; "
                "if ($wsa.TryGetCurrentPattern([System.Windows.Automation.WindowPattern]::Pattern, [ref]$wp)) { "
                "$wp.SetWindowVisualState([System.Windows.Automation.WindowVisualState]::Minimized) } "
                "} "
                "}"
            )

            ui_ok = False
            for attempt in range(3):
                if is_wsa_adb_port_open():
                    ui_ok = True
                    break
                res = runner.run(
                    ["powershell", "-NoProfile", "-Command", ps_script],
                    timeout=15.0,
                    source="wsa_installer",
                )
                if res.succeeded:
                    ui_ok = True
                    break
                if attempt < 2 and retry_interval > 0:
                    time.sleep(retry_interval)

            if ui_ok and not is_wsa_adb_port_open():
                wake_wsa_android_vm(logger)

            deadline = time.monotonic() + max(0.0, port_wait_seconds)
            while not is_wsa_adb_port_open() and time.monotonic() < deadline:
                time.sleep(1.5)

        if on_before_adb_connect is not None:
            on_before_adb_connect()

        if not is_wsa_adb_port_open():
            logger.warning(
                "WSA Developer Mode port 127.0.0.1:58526 is still closed.",
                source="wsa_installer",
            )
            return ui_ok

        logger.info(
            "WSA Developer Mode is ON (127.0.0.1:58526 listening).",
            source="wsa_installer",
        )

        data_root = app_data_dir if app_data_dir is not None else get_app_data_dir()
        adb_exe = data_root / "wsa-pacman" / "embedded-tools" / "adb.exe"
        if adb_exe.is_file():
            try:
                runner.run(
                    [str(adb_exe), "connect", "127.0.0.1:58526"],
                    timeout=5.0,
                    source="wsa_installer",
                )
            except CommandExecutionError as exc:
                logger.warning(
                    f"adb connect 127.0.0.1:58526 failed: {exc}",
                    source="wsa_installer",
                )
        return True
    except Exception as exc:  # noqa: BLE001 - non-blocking UI automation helper
        logger.warning(
            f"enable_developer_mode_via_ui failed: {exc}",
            source="wsa_installer",
        )
        return False
