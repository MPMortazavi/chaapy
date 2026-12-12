"""Command line tool: ``chaapy new <name>`` creates a ready-to-run bot project."""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path
from typing import Sequence

from . import __version__

_SYNC_BOT = '''import os

from chaapar import Bot, Dispatcher, F
from chaapar.types import Message

dp = Dispatcher()


@dp.message(F.text == "/start")
def start(message: Message) -> None:
    message.answer("سلام! من {name} هستم.")


@dp.message(F.text)
def echo(message: Message) -> None:
    message.answer(message.text)


if __name__ == "__main__":
    dp.run_polling(Bot(os.environ["CHAAPAR_TOKEN"]))
'''

_ASYNC_BOT = '''import asyncio
import os

from chaapar import AsyncBot, Dispatcher, F
from chaapar.types import Message

dp = Dispatcher()


@dp.message(F.text == "/start")
async def start(message: Message) -> None:
    await message.answer("سلام! من {name} هستم.")


@dp.message(F.text)
async def echo(message: Message) -> None:
    await message.answer(message.text)


async def main() -> None:
    bot = AsyncBot(os.environ["CHAAPAR_TOKEN"])
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
'''

_TEST = '''from chaapar.testing import {tester}

from bot import dp


{deco}def test_start() -> None:
    tester = {tester}(dp)
    result = {aw}tester.send_text("/start")
    assert "سلام" in result.text
'''

_NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_-]*$")


def create_project(name: str, *, use_async: bool = False, path: Path | None = None) -> Path:
    """Create ``<path>/<name>`` with bot.py, a test, requirements and .env.example."""
    if not _NAME_RE.match(name):
        raise ValueError(f"invalid project name: {name!r}")
    root = (path or Path.cwd()) / name
    if root.exists():
        raise FileExistsError(f"{root} already exists")
    (root / "tests").mkdir(parents=True)
    (root / "bot.py").write_text((_ASYNC_BOT if use_async else _SYNC_BOT).replace("{name}", name), encoding="utf-8")
    test = _TEST.format(
        tester="AsyncBotTester" if use_async else "BotTester",
        deco="import pytest\n\n\n@pytest.mark.asyncio\nasync " if use_async else "",
        aw="await " if use_async else "",
    )
    (root / "tests" / "test_bot.py").write_text(test, encoding="utf-8")
    (root / "tests" / "conftest.py").write_text(
        "import sys\nfrom pathlib import Path\n\nsys.path.insert(0, str(Path(__file__).resolve().parents[1]))\n",
        encoding="utf-8",
    )
    reqs = "chaapy\npytest\n" + ("pytest-asyncio\n" if use_async else "")
    (root / "requirements.txt").write_text(reqs, encoding="utf-8")
    (root / ".env.example").write_text("CHAAPAR_TOKEN=\n", encoding="utf-8")
    (root / ".gitignore").write_text(".env\n__pycache__/\n.venv/\n", encoding="utf-8")
    return root


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="chaapy", description="Chaapar bot framework tools")
    sub = parser.add_subparsers(dest="command", required=True)
    new = sub.add_parser("new", help="create a new bot project")
    new.add_argument("name")
    mode = new.add_mutually_exclusive_group()
    mode.add_argument("--async", dest="use_async", action="store_true", help="use AsyncBot")
    mode.add_argument("--sync", dest="use_async", action="store_false", help="use Bot (default)")
    sub.add_parser("version", help="print the version")
    args = parser.parse_args(argv)

    if args.command == "version":
        print(__version__)
        return 0
    try:
        root = create_project(args.name, use_async=args.use_async)
    except (ValueError, FileExistsError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(f"Created {root}\n\n  cd {args.name}\n  export CHAAPAR_TOKEN=...\n  python bot.py")
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
