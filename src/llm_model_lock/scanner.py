"""Find model IDs inside quoted strings."""

import os
import re
from collections.abc import Iterator
from fnmatch import fnmatch
from pathlib import Path

# Names such as "claude-code" and "gemini-cli" must not match.
_MODELS = {
    "openai": r"(?:gpt-\d[\w.-]*|chatgpt-[\w.-]+|chat-latest|o[134](?:-[\w.-]+)?)",
    "anthropic": r"claude-(?:opus|sonnet|haiku|fable|instant|\d)[\w.-]*",
    "gemini": r"gemini-(?:\d|flash|pro)[\w.-]*",
}
_PREFIXES = {"openai": "openai/", "anthropic": "anthropic/", "gemini": "(?:google/|gemini/|models/)"}
_PATTERNS = {
    provider: re.compile(rf"""(["'`])(?:{_PREFIXES[provider]})?({model})\1""")
    for provider, model in _MODELS.items()
}
_SUFFIXES = {
    ".py", ".ipynb", ".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx", ".json", ".yaml", ".yml",
    ".toml", ".go", ".rb", ".php", ".java", ".kt", ".rs", ".cs", ".swift", ".env",
}  # fmt: skip
_SKIP_DIRS = {".git", ".venv", "venv", "node_modules", "build", "dist", "vendor", "__pycache__"}
_SKIP_FILES = {"package-lock.json", "llm.lock"}
_MAX_BYTES = 1024 * 1024


def _files(root: Path, exclude: list[str]) -> Iterator[tuple[str, Path]]:
    for folder, names, files in os.walk(root):
        names[:] = sorted(name for name in names if name not in _SKIP_DIRS)
        for name in sorted(files):
            path = Path(folder, name)
            relative = path.relative_to(root).as_posix()
            known = path.suffix in _SUFFIXES or name.startswith(".env")
            if not known or name in _SKIP_FILES or any(fnmatch(relative, glob) for glob in exclude):
                continue
            if path.is_file() and path.stat().st_size <= _MAX_BYTES:
                yield relative, path


def scan(root: str | Path, exclude: list[str] = (), ignore: list[str] = ()) -> dict[str, list[str]]:
    """Return ``{"openai:gpt-4.1": ["src/app.py"]}`` for every ID found."""
    found: dict[str, list[str]] = {}
    for relative, path in _files(Path(root), list(exclude)):
        text = path.read_text("utf-8", errors="ignore")
        for provider, pattern in _PATTERNS.items():
            for model in {match[2] for match in pattern.finditer(text)} - set(ignore):
                found.setdefault(f"{provider}:{model}", []).append(relative)
    return dict(sorted(found.items()))
