from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path

from .schemas import MemoryOp, MemoryType

FRONTMATTER_TEMPLATE = """---
name: {name}
title: {title}
description: {description}
type: {type}
---

{content}
"""

_TYPE_ORDER: list[MemoryType] = ["user", "feedback", "project", "reference"]


@dataclass
class MemoryRecord:
    name: str
    type: MemoryType
    title: str
    description: str
    content: str
    path: Path


class MemoryStore:
    """Markdown-on-disk memory store backed by a private git history."""

    def __init__(self, root: Path):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        if not (self.root / ".git").exists():
            self._git("init", "-q", "-b", "main")
            self._git("commit", "--allow-empty", "-q", "-m", "init memory store")

    def _git(self, *args: str) -> str:
        result = subprocess.run(
            ["git", *args],
            cwd=self.root,
            capture_output=True,
            text=True,
            check=False,
        )
        return result.stdout

    def file_path(self, name: str) -> Path:
        return self.root / f"{name}.md"

    def load_all(self) -> list[MemoryRecord]:
        records: list[MemoryRecord] = []
        for md in sorted(self.root.glob("*.md")):
            if md.name == "MEMORY.md":
                continue
            rec = self._parse(md)
            if rec is not None:
                records.append(rec)
        return records

    def snapshot_bodies(self) -> dict[str, str]:
        return {r.name: r.content for r in self.load_all()}

    def _parse(self, path: Path) -> MemoryRecord | None:
        text = path.read_text()
        if not text.startswith("---"):
            return None
        try:
            _, fm, body = text.split("---", 2)
        except ValueError:
            return None
        meta: dict[str, str] = {}
        for line in fm.strip().splitlines():
            if ":" in line:
                k, v = line.split(":", 1)
                meta[k.strip()] = v.strip()
        type_value = meta.get("type", "project")
        if type_value not in _TYPE_ORDER:
            type_value = "project"
        return MemoryRecord(
            name=meta.get("name", path.stem),
            type=type_value,  # type: ignore[arg-type]
            title=meta.get("title", path.stem),
            description=meta.get("description", ""),
            content=body.strip(),
            path=path,
        )

    def apply(self, ops: list[MemoryOp]) -> list[tuple[MemoryOp, str]]:
        """Apply ops to the working tree and rebuild the index. Does not commit."""
        results: list[tuple[MemoryOp, str]] = []
        for op in ops:
            path = self.file_path(op.name)
            if op.action == "delete":
                if path.exists():
                    path.unlink()
                    results.append((op, "deleted"))
                else:
                    results.append((op, "skipped: not found"))
                continue
            text = FRONTMATTER_TEMPLATE.format(
                name=op.name,
                title=op.title,
                description=op.description,
                type=op.type,
                content=op.content.strip(),
            )
            existed = path.exists()
            path.write_text(text)
            results.append((op, "updated" if existed else "created"))
        self._rebuild_index()
        return results

    def _rebuild_index(self) -> None:
        records = self.load_all()
        by_type: dict[str, list[MemoryRecord]] = {}
        for r in records:
            by_type.setdefault(r.type, []).append(r)
        lines: list[str] = ["# Memory Index", ""]
        for t in _TYPE_ORDER:
            recs = by_type.get(t, [])
            if not recs:
                continue
            lines.append(f"## {t.title()}")
            lines.append("")
            for r in recs:
                lines.append(f"- [{r.title}]({r.name}.md) — {r.description}")
            lines.append("")
        (self.root / "MEMORY.md").write_text("\n".join(lines))

    def commit(self, message: str) -> str | None:
        self._git("add", "-A")
        result = subprocess.run(
            ["git", "commit", "-q", "-m", message],
            cwd=self.root,
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode != 0:
            return None
        return self._git("rev-parse", "--short", "HEAD").strip()

    def log(self, n: int = 20) -> str:
        return self._git("log", f"-{n}", "--oneline").strip() or "(no commits yet)"
