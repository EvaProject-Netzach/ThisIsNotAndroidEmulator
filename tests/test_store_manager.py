"""Unit tests for core.store_manager portable WSA PacMan and APK deployment."""

from __future__ import annotations

import io
import zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

from tinae.core import store_manager
from tinae.core.logger import DualLogger
from tinae.core.models import InstallConfig, TargetPlatform
from tinae.core.store_manager import (
    APK_PROGID,
    deploy_post_install_apps,
    install_wsa_pacman_portable,
    resolve_aurora_apk_url,
    unregister_apk_association,
)


def test_resolve_aurora_apk_url_parses_gitlab_releases(tmp_path: Path) -> None:
    """resolve_aurora_apk_url extracts the first .apk asset URL from GitLab JSON."""
    logger = DualLogger(log_file=tmp_path / "store.log")
    resp = MagicMock()
    resp.json.return_value = [
        {
            "tag_name": "4.6.2",
            "assets": {
                "links": [
                    {
                        "name": "AuroraStore-4.6.2.apk",
                        "direct_asset_url": "https://gitlab.example/AuroraStore-4.6.2.apk",
                    }
                ]
            },
        }
    ]
    session = MagicMock()
    session.get.return_value = resp

    url = resolve_aurora_apk_url(logger, session=session)
    logger.close()
    assert url == "https://gitlab.example/AuroraStore-4.6.2.apk"


def test_deploy_post_install_apps_opens_apks_in_wsa_pacman(
    monkeypatch, tmp_path: Path
) -> None:
    """deploy_post_install_apps saves APKs to cache/apks and opens WSA-pacman.exe."""
    logger = DualLogger(log_file=tmp_path / "deploy.log")
    app_data = tmp_path / "AppData" / "TINAE"
    pacman_exe = app_data / "wsa-pacman" / "WSA-pacman.exe"
    pacman_exe.parent.mkdir(parents=True)
    pacman_exe.write_bytes(b"pacman")

    custom_apk = tmp_path / "custom.apk"
    custom_apk.write_bytes(b"custom-apk-bytes")

    dl_resp = MagicMock()
    dl_resp.headers = {"Content-Length": "4"}
    dl_resp.iter_content.side_effect = [iter([b"fdro"]), iter([b"auro"])]
    dl_resp.__enter__ = MagicMock(return_value=dl_resp)
    dl_resp.__exit__ = MagicMock(return_value=False)

    api_resp = MagicMock()
    api_resp.json.return_value = [
        {
            "assets": {
                "links": [
                    {
                        "name": "AuroraStore.apk",
                        "direct_asset_url": "https://gitlab.example/AuroraStore.apk",
                    }
                ]
            }
        }
    ]

    session = MagicMock()
    session.get.side_effect = [dl_resp, api_resp, dl_resp]

    run_calls: list[list[str]] = []
    monkeypatch.setattr(
        "tinae.core.store_manager.subprocess.run",
        lambda cmd, **_kwargs: run_calls.append(cmd),
    )

    config = InstallConfig(
        target=TargetPlatform.WIN11_X64,
        install_fdroid=True,
        install_aurora=True,
        custom_apk_paths=[custom_apk],
    )
    opened = deploy_post_install_apps(
        config,
        logger,
        app_data_dir=app_data,
        session=session,
    )
    logger.close()

    assert [p.name for p in opened] == [
        "F-Droid.apk",
        "AuroraStore.apk",
        "custom.apk",
    ]
    assert (app_data / "cache" / "apks" / "F-Droid.apk").is_file()
    assert (app_data / "cache" / "apks" / "AuroraStore.apk").is_file()
    assert run_calls == [
        [str(pacman_exe), str(app_data / "cache" / "apks" / "F-Droid.apk")],
        [str(pacman_exe), str(app_data / "cache" / "apks" / "AuroraStore.apk")],
        [str(pacman_exe), str(custom_apk)],
    ]


def test_install_wsa_pacman_portable_extracts_and_registers_winreg(
    monkeypatch, tmp_path: Path
) -> None:
    """install_wsa_pacman_portable extracts zip and points .apk/.xapk to wsa_pacman.exe."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("WSA-pacman/WSA-pacman.exe", b"portable-pacman")
    zip_bytes = buf.getvalue()

    api_resp = MagicMock()
    api_resp.json.return_value = [
        {
            "tag_name": "v1.4.0",
            "draft": False,
            "prerelease": False,
            "assets": [
                {
                    "name": "WSA-pacman-v1.4.0-portable.zip",
                    "browser_download_url": "https://github.example/WSA-pacman-v1.4.0-portable.zip",
                }
            ],
        }
    ]

    dl_resp = MagicMock()
    dl_resp.headers = {"Content-Length": str(len(zip_bytes))}
    dl_resp.iter_content.return_value = iter([zip_bytes])
    dl_resp.__enter__ = MagicMock(return_value=dl_resp)
    dl_resp.__exit__ = MagicMock(return_value=False)

    session = MagicMock()
    session.get.side_effect = [api_resp, dl_resp]

    fake_key = MagicMock()
    fake_key.__enter__ = MagicMock(return_value=fake_key)
    fake_key.__exit__ = MagicMock(return_value=False)

    created_keys: list[str] = []
    set_values: list[str] = []
    deleted_trees: list[str] = []
    notify_spy = MagicMock()

    fake_winreg = SimpleNamespace(
        HKEY_CURRENT_USER="HKCU",
        KEY_SET_VALUE=2,
        KEY_READ=0x20019,
        REG_SZ=1,
        CreateKeyEx=lambda _h, sub, _r, _a: (created_keys.append(sub), fake_key)[1],
        SetValueEx=lambda _k, _n, _r, _t, val: set_values.append(str(val)),
        OpenKey=MagicMock(side_effect=OSError("missing")),
    )
    monkeypatch.setattr(store_manager, "winreg", fake_winreg)
    monkeypatch.setattr(store_manager, "_notify_shell_assoc_changed", notify_spy)
    monkeypatch.setattr(
        store_manager,
        "_delete_registry_tree",
        lambda _h, sub: deleted_trees.append(sub),
    )

    fake_onefile = tmp_path / "Temp" / "onefile_123" / "TINAE.exe"
    fake_onefile.parent.mkdir(parents=True)
    fake_onefile.write_bytes(b"tinae-bin")
    monkeypatch.setenv("NUITKA_ONEFILE_BINARY", str(fake_onefile))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "LocalAppData"))

    app_data = tmp_path / "AppData" / "TINAE"
    logger = DualLogger(log_file=tmp_path / "pacman_portable.log")
    exe_path = install_wsa_pacman_portable(
        logger,
        app_data_dir=app_data,
        downloads_dir=tmp_path / "downloads",
        session=session,
    )
    unregister_apk_association(logger)
    logger.close()

    expected_exe = app_data / "wsa-pacman" / "WSA-pacman" / "WSA-pacman.exe"
    assert exe_path == expected_exe
    assert expected_exe.read_bytes() == b"portable-pacman"
    assert r"Software\Classes\.apk" in created_keys
    assert r"Software\Classes\.xapk" in created_keys
    persistent_tinae = tmp_path / "LocalAppData" / "TINAE" / "TINAE.exe"
    assert persistent_tinae.is_file()
    assert f'"{persistent_tinae}" --open-apk "%1"' in set_values
    assert not any("onefile_" in v for v in set_values)


def test_open_apk_finds_nested_wsa_pacman_and_adb(monkeypatch, tmp_path: Path) -> None:
    """_handle_open_apk locates WSA-pacman.exe and adb.exe recursively."""
    from tinae import main as main_mod

    nested = tmp_path / "wsa-pacman" / "WSA-pacman_v1.5.0_portable"
    (nested / "embedded-tools").mkdir(parents=True)
    pacman_exe = nested / "WSA-pacman.exe"
    pacman_exe.write_bytes(b"pacman")
    adb_exe = nested / "embedded-tools" / "adb.exe"
    adb_exe.write_bytes(b"adb")
    apk = tmp_path / "sample.apk"
    apk.write_bytes(b"apk")

    monkeypatch.setattr("tinae.core.paths.get_app_data_dir", lambda: tmp_path)
    monkeypatch.setattr("tinae.core.wsa_installer.is_wsa_adb_port_open", lambda: True)

    runs: list[list[str]] = []
    popens: list[tuple[list[str], str | None]] = []
    monkeypatch.setattr(
        main_mod.subprocess,
        "run",
        lambda cmd, **_kw: runs.append(cmd),
    )
    monkeypatch.setattr(
        main_mod.subprocess,
        "Popen",
        lambda cmd, **kw: popens.append((cmd, kw.get("cwd"))),
    )

    assert main_mod._handle_open_apk(apk) == 0
    assert runs == [[str(adb_exe), "connect", "127.0.0.1:58526"]]
    assert popens == [([str(pacman_exe), str(apk.resolve())], str(nested))]


def test_apply_apk_association_native_success_and_permission_error(
    monkeypatch, tmp_path: Path
) -> None:
    """apply_apk_association_native deletes UserChoice via winreg or falls back on PermissionError."""
    from tinae.core.store_manager import apply_apk_association_native

    deleted: list[str] = []
    shchange_calls: list[tuple[int, int]] = []

    def fake_delete_ok(_hive, subkey: str) -> None:
        deleted.append(subkey)
        if ".xapk" in subkey:
            raise FileNotFoundError("no xapk UserChoice")

    fake_winreg_ok = SimpleNamespace(
        HKEY_CURRENT_USER="HKCU",
        DeleteKey=fake_delete_ok,
    )
    fake_shell32 = SimpleNamespace(
        SHChangeNotify=lambda evt, flags, _d1, _d2: shchange_calls.append((evt, flags))
    )
    monkeypatch.setattr(store_manager, "winreg", fake_winreg_ok)
    monkeypatch.setattr(store_manager.os, "name", "nt", raising=False)
    monkeypatch.setattr(
        store_manager.ctypes,
        "windll",
        SimpleNamespace(shell32=fake_shell32),
        raising=False,
    )

    logger = DualLogger(log_file=tmp_path / "native_assoc.log")
    assert apply_apk_association_native(logger) is True
    assert len(deleted) == 2
    assert shchange_calls == [(store_manager.SHCNE_ASSOCCHANGED, store_manager.SHCNF_IDLIST)]

    # PermissionError case (Windows blocked UserChoice)
    def fake_delete_denied(_hive, _subkey: str) -> None:
        raise PermissionError("Access is denied")

    monkeypatch.setattr(
        store_manager,
        "winreg",
        SimpleNamespace(HKEY_CURRENT_USER="HKCU", DeleteKey=fake_delete_denied),
    )
    assert apply_apk_association_native(logger) is False
    logger.close()
