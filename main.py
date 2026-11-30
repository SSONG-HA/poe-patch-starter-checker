"""PoE-Patch-Starter-Checker 진입점.

인자 없이 실행하면 GUI, 인자가 있으면 CLI 로 동작한다.
`--browser` / `--window` / `--smoke` / `--smoke-gui` 는 화면 쪽 옵션이다.
"""
from __future__ import annotations

import sys

GUI_FLAGS = ("--browser", "--window", "--smoke", "--smoke-gui")


def main() -> int:
    import os

    for name in ("stdout", "stderr"):
        if getattr(sys, name) is None:
            setattr(sys, name, open(os.devnull, "w", encoding="utf-8"))
    argv = sys.argv[1:]
    if not argv:
        from poe_checker import gui

        return gui.launch()
    if argv[0] in GUI_FLAGS:
        from poe_checker import gui

        if argv[0] == "--smoke":
            return gui.smoke()
        if argv[0] == "--smoke-gui":
            return gui.smoke_gui()
        return gui.launch(
            prefer_browser=argv[0] == "--browser",
            force_window=argv[0] == "--window",
        )
    from poe_checker.cli import main as cli_main

    return cli_main(argv)


if __name__ == "__main__":
    raise SystemExit(main())
