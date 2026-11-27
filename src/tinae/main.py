"""Application entrypoint for TINAE."""

from __future__ import annotations

from tinae.gui.app import TinaeApp


def main() -> int:
    """Launch the TINAE CustomTkinter desktop application."""
    app = TinaeApp()
    app.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
