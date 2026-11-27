"""Application entrypoint for TINAE."""

from __future__ import annotations

import argparse
from typing import Optional, Sequence

from tinae.gui.app import TinaeApp


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Launch the TINAE CustomTkinter desktop application."""
    parser = argparse.ArgumentParser(prog="TINAE", add_help=False)
    parser.add_argument("--resume", action="store_true")
    args, _ = parser.parse_known_args(argv)

    app = TinaeApp(resume=args.resume)
    app.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
