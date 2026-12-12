"""Compare the code, the lockfile and today's date."""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date

from .lockfile import Entry


@dataclass(frozen=True)
class Finding:
    level: str  # "error" or "warning"
    model: str
    message: str

    def __str__(self) -> str:
        return f"{self.level}: {self.model}: {self.message}"


def _retirement(key: str, entry: Entry, today: date, fail: int, warn: int) -> Finding | None:
    if not entry.retires_at:
        return None
    days = (date.fromisoformat(entry.retires_at) - today).days
    if days > warn:
        return None
    when = f"retired on {entry.retires_at}" if days < 0 else f"retires on {entry.retires_at}, in {days} days"
    return Finding("error" if days <= fail else "warning", key, when)


def check(
    used: Iterable[str], locked: dict[str, Entry], today: date, fail_within: int = 30, warn_within: int = 90
) -> list[Finding]:
    """Check without any network call."""
    used = list(used)
    findings = []
    for key in used:
        if key not in locked:
            findings.append(Finding("error", key, "not in the lockfile, run: llm-model-lock lock"))
        elif found := _retirement(key, locked[key], today, fail_within, warn_within):
            findings.append(found)
    findings += [Finding("warning", key, "locked but no longer used") for key in locked if key not in used]
    return findings


def compare(locked: dict[str, Entry], current: dict[str, Entry | None]) -> list[Finding]:
    """Compare locked entries with what the providers say now. None means gone."""
    findings = []
    for key, now in current.items():
        before = locked.get(key)
        if now is None:
            findings.append(Finding("error", key, "the provider no longer serves this model"))
        elif before and before.resolved != now.resolved:
            findings.append(Finding("error", key, f"now points to {now.resolved}, it was {before.resolved}"))
    return findings
