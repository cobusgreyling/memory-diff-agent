from __future__ import annotations

import difflib

from rich.console import Console
from rich.panel import Panel
from rich.text import Text

from .schemas import MemoryOp

ACTION_COLOR = {"create": "green", "update": "yellow", "delete": "red"}
ACTION_SIGIL = {"create": "+", "update": "~", "delete": "-"}


def render_ops(
    ops: list[MemoryOp],
    before: dict[str, str],
    after: dict[str, str],
    console: Console,
) -> None:
    if not ops:
        console.print(
            Panel(
                "[dim]no memory changes this turn[/dim]",
                title="memory diff",
                border_style="dim",
            )
        )
        return

    blocks: list[Text] = []
    for op in ops:
        color = ACTION_COLOR[op.action]
        sigil = ACTION_SIGIL[op.action]

        block = Text()
        block.append(f"{sigil} {op.action.upper():6} ", style=f"bold {color}")
        block.append(f"[{op.type}] ", style="cyan")
        block.append(op.name, style="bold white")
        block.append(f"\n  {op.title}\n", style="white")
        block.append(f"  why: {op.reason}\n", style="dim italic")

        if op.action == "update":
            old = before.get(op.name, "")
            new = after.get(op.name, op.content)
            diff_lines = list(
                difflib.unified_diff(
                    old.splitlines(),
                    new.splitlines(),
                    lineterm="",
                    n=1,
                )
            )
            for dl in diff_lines[2:]:
                if dl.startswith("@@"):
                    block.append(f"    {dl}\n", style="dim cyan")
                elif dl.startswith("+"):
                    block.append(f"    {dl}\n", style="green")
                elif dl.startswith("-"):
                    block.append(f"    {dl}\n", style="red")
                else:
                    block.append(f"    {dl}\n", style="dim")
        elif op.action == "create":
            for line in op.content.splitlines()[:6]:
                block.append(f"    + {line}\n", style="green")
            extra = max(0, len(op.content.splitlines()) - 6)
            if extra:
                block.append(f"    [dim]…and {extra} more lines[/dim]\n")

        blocks.append(block)

    body = Text("\n").join(blocks)
    console.print(Panel(body, title="memory diff", border_style="cyan"))
