"""Application entrypoint for TINAE."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Optional, Sequence

from tinae.gui.apk_installer_window import ApkInstallerWindow
from tinae.gui.app import TinaeApp


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Launch either the lightweight APK installer or the main TINAE window."""
    parser = argparse.ArgumentParser(prog="TINAE", add_help=False)
    parser.add_argument("--install-apk", dest="install_apk", default=None)
    args, _ = parser.parse_known_args(argv)

    if args.install_apk:
        apk_app = ApkInstallerWindow(Path(args.install_apk))
        apk_app.mainloop()
        return 0

    app = TinaeApp()
    app.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
