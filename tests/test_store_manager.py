"""Unit tests for core.store_manager official store resolution and APK queuing."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

from tinae.core import store_manager
from tinae.core.logger import DualLogger
from tinae.core.models import InstallConfig, TargetPlatform
from tinae.core.runner import CommandResult
from tinae.core.store_manager import (
    APK_PROGID,
    deploy_post_install_apps,
    get_running_executable_path,
    register_apk_association,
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


def test_deploy_post_install_apps_queues_stores_and_custom_apk(tmp_path: Path) -> None:
    """deploy_post_install_apps downloads selected stores and installs all APKs."""
    logger = DualLogger(log_file=tmp_path / "deploy.log")
    adb = tmp_path / "adb.exe"
    adb.write_bytes(b"stub")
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

    runner = MagicMock()
    runner.run.return_value = CommandResult(
        command=["adb"], returncode=0, stdout="Success", stderr=""
    )

    config = InstallConfig(
        target=TargetPlatform.WIN11_X64,
        install_fdroid=True,
        install_aurora=True,
        custom_apk_paths=[custom_apk],
    )
    installed = deploy_post_install_apps(
        config,
        adb,
        runner,
        logger,
        downloads_dir=tmp_path / "downloads",
        session=session,
    )
    logger.close()

    assert [p.name for p in installed] == [
        "F-Droid.apk",
        "AuroraStore.apk",
        "custom.apk",
    ]
    assert runner.run.call_count == 3


def test_get_running_executable_path_prefers_nuitka_env(
    monkeypatch, tmp_path: Path
) -> None:
    """get_running_executable_path uses NUITKA_ONEFILE_BINARY when set."""
    real_exe = tmp_path / "Downloads" / "TINAE.exe"
    real_exe.parent.mkdir(parents=True)
    real_exe.write_bytes(b"exe")
    monkeypatch.setenv("NUITKA_ONEFILE_BINARY", str(real_exe))

    assert get_running_executable_path() == real_exe.resolve()


def test_register_and_unregister_apk_association(
    monkeypatch, tmp_path: Path
) -> None:
    """register_apk_association copies exe, registers .apk/.xapk, and notifies shell."""
    source_exe = tmp_path / "Downloads" / "TINAE.exe"
    source_exe.parent.mkdir(parents=True)
    source_exe.write_bytes(b"tinae-binary")
    persistent_dir = tmp_path / "AppData" / "TINAE"

    fake_key = MagicMock()
    fake_key.__enter__ = MagicMock(return_value=fake_key)
    fake_key.__exit__ = MagicMock(return_value=False)

    created_keys: list[str] = []
    set_values: list[str] = []
    deleted_keys: list[str] = []
    notify_spy = MagicMock()

    def fake_create_key_ex(_hive, subkey, _res, _access):
        created_keys.append(subkey)
        return fake_key

    fake_winreg = SimpleNamespace(
        HKEY_CURRENT_USER="HKCU",
        KEY_SET_VALUE=2,
        KEY_QUERY_VALUE=1,
        KEY_READ=0x20019,
        REG_SZ=1,
        CreateKeyEx=fake_create_key_ex,
        SetValueEx=lambda _k, _name, _res, _type, val: set_values.append(str(val)),
        DeleteKey=lambda _hive, subkey: deleted_keys.append(subkey),
        OpenKey=MagicMock(side_effect=OSError("not present")),
        QueryValueEx=MagicMock(),
        DeleteValue=MagicMock(),
    )
    monkeypatch.setattr(store_manager, "winreg", fake_winreg)
    monkeypatch.setattr(store_manager, "_notify_shell_assoc_changed", notify_spy)

    deleted_trees: list[str] = []
    monkeypatch.setattr(
        store_manager,
        "_delete_registry_tree",
        lambda _hive, subkey: deleted_trees.append(subkey),
    )

    logger = DualLogger(log_file=tmp_path / "assoc.log")
    register_apk_association(
        logger, target_dir=persistent_dir, source_exe=source_exe
    )
    unregister_apk_association(logger)
    logger.close()

    expected_exe = (persistent_dir / "TINAE.exe").resolve()
    assert expected_exe.is_file()
    assert expected_exe.read_bytes() == b"tinae-binary"
    assert r"Software\Classes\.apk" in created_keys
    assert r"Software\Classes\.xapk" in created_keys
    assert rf"Software\Classes\{APK_PROGID}\shell\open\command" in created_keys
    assert f'"{expected_exe}" --install-apk "%1"' in set_values
    assert f"{expected_exe},0" in set_values
    assert notify_spy.call_count == 2
    assert r"Software\Classes\.apk" in deleted_trees
    assert r"Software\Classes\.xapk" in deleted_trees
    assert rf"Software\Classes\{APK_PROGID}" in deleted_trees
    assert rf"{store_manager.EXPLORER_FILE_EXTS_BASE}\.apk" in deleted_trees
    assert rf"{store_manager.EXPLORER_FILE_EXTS_BASE}\.xapk" in deleted_trees
