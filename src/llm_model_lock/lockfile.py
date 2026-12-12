"""Read and write llm.lock."""

import json
import os
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path

VERSION = 1


@dataclass(frozen=True)
class Entry:
    resolved: str  # the model the ID pointed to
    retires_at: str | None  # YYYY-MM-DD, when the provider publishes one
    checked_at: str


def read(path: str | Path) -> dict[str, Entry]:
    try:
        data = json.loads(Path(path).read_text("utf-8"))
    except json.JSONDecodeError as error:
        raise ValueError(f"{path} is not valid JSON: {error}") from error
    if not isinstance(data, dict) or data.get("version") != VERSION:
        raise ValueError(f"{path} has an unknown lockfile version")
    try:
        entries = {key: Entry(**value) for key, value in data["models"].items()}
        for entry in entries.values():
            if entry.retires_at:
                date.fromisoformat(entry.retires_at)
    except (KeyError, TypeError, AttributeError, ValueError) as error:
        raise ValueError(f"{path} is damaged: {error}") from error
    return entries


def write(path: str | Path, entries: dict[str, Entry]) -> None:
    """Replace the file in one step, so a crash can't leave half a lockfile."""
    models = {key: asdict(entries[key]) for key in sorted(entries)}
    temporary = Path(f"{path}.tmp")
    temporary.write_text(json.dumps({"version": VERSION, "models": models}, indent=2) + "\n", "utf-8")
    os.replace(temporary, path)
