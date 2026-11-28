"""Application entrypoint for TINAE."""

from __future__ import annotations

import ctypes
import os
import subprocess
import sys
import time
import traceback
from pathlib import Path


def _report_startup_crash(exc: BaseException) -> None:
    """Persist traceback to startup_crash.log and display a Win32 error box."""
    tb = traceback.format_exc()
    local_app_data = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    log_dir = Path(local_app_data) / "TINAE" / "logs"
    try:
        log_dir.mkdir(parents=True, exist_ok=True)
        (log_dir / "startup_crash.log").write_text(tb, encoding="utf-8")
    except OSError:
        pass
    if sys.platform == "win32":
        try:
            ctypes.windll.user32.MessageBoxW(
                None,
                f"TINAE failed to start:\n\n{exc}\n\nDetails saved to:\n{log_dir / 'startup_crash.log'}",
                "TINAE Startup Error",
                0x10,
            )
        except Exception:  # noqa: BLE001
            pass


def _handle_open_apk(apk_path: Path) -> int:
    """Wake WSA if needed, connect ADB silently, and open ``WSA-pacman.exe``."""
    from tinae.core.logger import DualLogger
    from tinae.core.paths import get_app_data_dir
    from tinae.core.store_manager import install_wsa_pacman_portable
    from tinae.core.wsa_installer import WSA_PACKAGE_FAMILY, is_wsa_adb_port_open

    data_root = get_app_data_dir()
    log_dir = data_root / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    log_file = log_dir / "open_apk.log"

    def _log(msg: str) -> None:
        with open(log_file, "a", encoding="utf-8") as fh:
            fh.write(f"{msg}\n")

    abs_apk = os.path.abspath(str(apk_path))
    _log(f"Opening APK: {abs_apk}")

    if not is_wsa_adb_port_open():
        _log("Port 127.0.0.1:58526 closed; waking WSA...")
        local_app_data = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        wsa_client = (
            Path(local_app_data)
            / "Microsoft"
            / "WindowsApps"
            / WSA_PACKAGE_FAMILY
            / "WsaClient.exe"
        )
        launched = False
        if wsa_client.is_file():
            try:
                subprocess.Popen(
                    [str(wsa_client), "/launch", "wsa://com.android.vending"],
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
                launched = True
            except OSError:
                pass
        if not launched:
            os.startfile("wsa://com.android.vending")  # type: ignore[attr-defined]

        deadline = time.monotonic() + 25.0
        while not is_wsa_adb_port_open() and time.monotonic() < deadline:
            time.sleep(0.5)
        _log(f"Port 58526 open: {is_wsa_adb_port_open()}")

    pacman_exe = next(data_root.rglob("WSA-pacman.exe"), None)
    if pacman_exe is None:
        _log("WSA-pacman.exe not found; installing portable WSA PacMan...")
        logger = DualLogger(log_file=log_file)
        try:
            install_wsa_pacman_portable(logger, app_data_dir=data_root)
        finally:
            logger.close()
        pacman_exe = next(data_root.rglob("WSA-pacman.exe"), None)
    if pacman_exe is None:
        raise FileNotFoundError(f"WSA-pacman.exe not found under {data_root}")

    adb_exe = next(pacman_exe.parent.rglob("adb.exe"), None) or next(
        data_root.rglob("adb.exe"), None
    )
    if adb_exe is not None and adb_exe.is_file():
        _log(f"Running adb connect via {adb_exe}...")
        subprocess.run(
            [str(adb_exe), "connect", "127.0.0.1:58526"],
            check=False,
            capture_output=True,
            timeout=5.0,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )

    _log(f"Launching {pacman_exe} (cwd={pacman_exe.parent})...")
    subprocess.Popen(
        [str(pacman_exe), abs_apk],
        cwd=str(pacman_exe.parent),
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    return 0


def main() -> int:
    """Launch the TINAE CustomTkinter desktop application."""
    if "--open-apk" in sys.argv:
        try:
            idx = sys.argv.index("--open-apk")
            if idx + 1 >= len(sys.argv):
                raise ValueError("Missing APK path after --open-apk")
            return _handle_open_apk(Path(sys.argv[idx + 1]))
        except Exception as exc:  # noqa: BLE001
            _report_startup_crash(exc)
            return 1
    try:
        from tinae.gui.app import TinaeApp

        app = TinaeApp()
        app.mainloop()
        return 0
    except Exception as exc:  # noqa: BLE001
        _report_startup_crash(exc)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
