"""Command line for llm-model-lock."""

import argparse
import sys

from . import __version__
from .scanner import scan


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="llm-model-lock", description=__doc__)
    parser.add_argument("--version", action="version", version=__version__)
    commands = parser.add_subparsers(dest="command", required=True)
    scanner = commands.add_parser("scan", help="list the model IDs in your code")
    scanner.add_argument("path", nargs="?", default=".")
    args = parser.parse_args(argv)
    for key, files in scan(args.path).items():
        print(f"{key}  ({', '.join(files)})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
