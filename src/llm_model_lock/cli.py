"""Command line: scan the code, write llm.lock, and check it in CI."""

import argparse
import sys
from datetime import UTC, date, datetime
from pathlib import Path

from . import __version__
from .checker import Finding, check, compare
from .lockfile import Entry, read, write
from .providers import LookupFailed, resolve
from .scanner import scan


def _lookup(keys: list[str], today: date) -> tuple[dict[str, Entry | None], list[str]]:
    """Return what the providers say, and the lookups that failed."""
    found, failed = {}, []
    for key in keys:
        try:
            found[key] = resolve(key, today)
        except LookupFailed as error:
            failed.append(f"{key}: {error}")
    return found, failed


def _lock(args: argparse.Namespace, used: dict[str, list[str]], today: date) -> int:
    """Add new IDs and drop unused ones. --update also refreshes known IDs."""
    old = read(args.lockfile) if args.lockfile.exists() else {}
    wanted = [key for key in used if args.update or key not in old]
    found, failed = _lookup(wanted, today)
    entries = {key: entry for key, entry in old.items() if key in used}
    gone = [key for key, entry in found.items() if entry is None]
    entries.update({key: entry for key, entry in found.items() if entry is not None})
    for key in gone:
        entries.pop(key, None)
        print(f"error: {key}: the provider does not serve this model ({', '.join(used[key])})", file=sys.stderr)
    for message in failed:
        print(f"error: {message}", file=sys.stderr)
    write(args.lockfile, entries)
    print(f"{args.lockfile}: {len(entries)} model(s) locked")
    return 3 if failed else 1 if gone else 0


def _check(args: argparse.Namespace, used: dict[str, list[str]], today: date) -> int:
    if not args.lockfile.exists():
        raise ValueError(f"{args.lockfile} is missing, run: llm-model-lock lock")
    locked = read(args.lockfile)
    failed: list[str] = []
    changes: list[Finding] = []
    if args.online:
        found, failed = _lookup([key for key in used if key in locked], today)
        changes = compare(locked, found)
        # trust a newer retirement date over the locked one
        locked = locked | {key: entry for key, entry in found.items() if entry is not None}
    findings = changes + check(used, locked, today, args.fail_within, args.warn_within)
    for finding in findings:
        if args.format == "github":
            print(f"::{finding.level}::{finding.model}: {finding.message}")
        else:
            print(finding)
    for message in failed:
        print(f"error: {message}", file=sys.stderr)
    if any(finding.level == "error" for finding in findings):
        return 1
    if not findings and not failed:
        print(f"ok: {len(used)} model(s)")
    return 3 if failed else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="llm-model-lock", description=__doc__)
    parser.add_argument("--version", action="version", version=__version__)
    commands = parser.add_subparsers(dest="command", required=True)
    scanner = commands.add_parser("scan", help="list the model IDs in your code")
    locker = commands.add_parser("lock", help="look up new model IDs and write llm.lock")
    locker.add_argument("--update", action="store_true", help="look up every ID again")
    checker = commands.add_parser("check", help="fail when a model is unlocked, changed or retiring")
    checker.add_argument("--online", action="store_true", help="also ask the providers (needs API keys)")
    checker.add_argument("--fail-within", type=int, default=30, metavar="DAYS")
    checker.add_argument("--warn-within", type=int, default=90, metavar="DAYS")
    checker.add_argument("--format", default="text", choices=("text", "github"))
    for sub in (scanner, locker, checker):
        sub.add_argument("path", nargs="?", default=".", type=Path)
        sub.add_argument("--exclude", action="append", default=[], metavar="GLOB", help="skip files")
        sub.add_argument("--ignore", action="append", default=[], metavar="MODEL", help="skip a model ID")
    for sub in (locker, checker):
        sub.add_argument("--lockfile", type=Path, help="default: llm.lock in PATH")
    args = parser.parse_args(argv)

    try:
        if not args.path.is_dir():
            raise ValueError(f"not a folder: {args.path}")
        used = scan(args.path, args.exclude, args.ignore)
        if args.command == "scan":
            for key, files in used.items():
                print(f"{key}  ({', '.join(files)})")
            return 0
        args.lockfile = args.lockfile or args.path / "llm.lock"
        today = datetime.now(UTC).date()
        return _lock(args, used, today) if args.command == "lock" else _check(args, used, today)
    except (OSError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
