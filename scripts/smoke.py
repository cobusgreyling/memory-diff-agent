"""Non-interactive smoke test: drive the graph through 3 turns and print results."""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

from langchain_core.messages import HumanMessage
from rich.console import Console

from memory_diff.diff import render_ops
from memory_diff.graph import build_graph
from memory_diff.store import MemoryStore

TURNS = [
    "Hi! I'm a software engineer with a Go background, and I'm starting to research how transformer KV-caches behave under long-context inference. I want to understand the practical implications for serving costs.",
    "Please be terse with me — I prefer short, dense answers and I'll dig in if I want more detail. Skip the qualifiers.",
    "A specific reference I want to track: the paper 'Efficient Streaming Language Models with Attention Sinks' (Xiao et al, 2023). It's the basis for my current line of thinking.",
]


def main(store_path: Path) -> None:
    if store_path.exists():
        shutil.rmtree(store_path)
    console = Console()
    store = MemoryStore(store_path)
    graph = build_graph(store)
    messages: list = []

    for i, user_text in enumerate(TURNS, 1):
        console.rule(f"[bold cyan]turn {i}")
        console.print(f"[bold]you ›[/bold] {user_text}\n")
        messages.append(HumanMessage(content=user_text))
        state = graph.invoke(
            {"messages": messages, "memory_snapshot": "", "before": {}, "proposed_patch": None}
        )
        messages = state["messages"]
        console.print(f"[bold green]agent ›[/bold green]\n{messages[-1].content}\n")

        patch = state["proposed_patch"]
        if patch and patch.ops:
            store.apply(patch.ops)
            after = store.snapshot_bodies()
            render_ops(patch.ops, state["before"], after, console)
            sha = store.commit(f"turn {i}")
            console.print(f"[dim]committed {sha}[/dim]")
        else:
            console.print("[dim](no memory changes proposed)[/dim]")

    console.rule("[bold cyan]final memory state")
    idx = (store.root / "MEMORY.md").read_text()
    console.print(idx)
    console.rule("[bold cyan]memory git log")
    console.print(store.log())


if __name__ == "__main__":
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("memory_store")
    main(target)
