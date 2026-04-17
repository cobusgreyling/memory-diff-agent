from __future__ import annotations

import os
from pathlib import Path

import typer
from langchain_core.messages import HumanMessage
from rich.console import Console
from rich.markdown import Markdown
from rich.panel import Panel

from .diff import render_ops
from .graph import build_graph
from .store import MemoryStore

app = typer.Typer(add_completion=False, help="Memory-diff research partner")
console = Console()

DEFAULT_STORE = Path("memory_store")
DEFAULT_MODEL = "claude-sonnet-4-6"


@app.command()
def chat(
    store_path: Path = typer.Option(DEFAULT_STORE, "--store", help="Directory for the memory store."),
    model: str = typer.Option(DEFAULT_MODEL, "--model", help="Anthropic model id."),
    auto_apply: bool = typer.Option(
        False, "--auto-apply/--ask", help="Apply proposed patches without prompting."
    ),
) -> None:
    """Start an interactive research chat with visible memory diffs."""
    if not os.environ.get("ANTHROPIC_API_KEY"):
        console.print("[red]ANTHROPIC_API_KEY is not set.[/red]")
        raise typer.Exit(1)

    store = MemoryStore(store_path)
    graph = build_graph(store, model=model)
    messages: list = []

    console.print(
        Panel.fit(
            "[bold cyan]memory-diff[/bold cyan] research partner\n"
            f"[dim]store: {store_path} · model: {model}[/dim]\n"
            "[dim]/log = memory history · /mem = current memory · /exit = quit[/dim]",
            border_style="cyan",
        )
    )

    while True:
        try:
            user_input = console.input("\n[bold]you[/bold] › ").strip()
        except (EOFError, KeyboardInterrupt):
            console.print()
            break
        if not user_input:
            continue
        if user_input == "/exit":
            break
        if user_input == "/log":
            console.print(Panel(store.log(), title="memory log", border_style="dim"))
            continue
        if user_input == "/mem":
            idx = store.root / "MEMORY.md"
            if idx.exists():
                console.print(Markdown(idx.read_text()))
            else:
                console.print("[dim]memory is empty[/dim]")
            continue

        messages.append(HumanMessage(content=user_input))
        state = graph.invoke(
            {
                "messages": messages,
                "memory_snapshot": "",
                "before": {},
                "proposed_patch": None,
            }
        )
        messages = state["messages"]

        reply = state["messages"][-1]
        console.print("\n[bold green]agent[/bold green] ›")
        console.print(Markdown(reply.content))

        patch = state["proposed_patch"]
        if not (patch and patch.ops):
            continue

        if patch.notes:
            console.print(f"\n[dim italic]{patch.notes}[/dim italic]")

        if not auto_apply:
            console.print()
            for op in patch.ops:
                console.print(
                    f"  [yellow]{op.action}[/yellow] [{op.type}] [bold]{op.name}[/bold] — {op.reason}"
                )
            choice = console.input("\napply? [Y/n/s(elective)] ").strip().lower()
            if choice == "n":
                continue
            if choice == "s":
                kept = []
                for op in patch.ops:
                    a = console.input(f"  apply {op.action} {op.name}? [Y/n] ").strip().lower()
                    if a != "n":
                        kept.append(op)
                patch.ops = kept

        if not patch.ops:
            continue

        store.apply(patch.ops)
        after = store.snapshot_bodies()
        render_ops(patch.ops, state["before"], after, console)
        sha = store.commit(f"turn: {user_input[:60]}")
        if sha:
            console.print(f"[dim]committed {sha}[/dim]")


@app.command()
def log(
    store_path: Path = typer.Option(DEFAULT_STORE, "--store"),
    n: int = typer.Option(20, "-n"),
) -> None:
    """Show the memory commit history."""
    store = MemoryStore(store_path)
    console.print(store.log(n))


@app.command()
def mem(store_path: Path = typer.Option(DEFAULT_STORE, "--store")) -> None:
    """Print the current memory index."""
    store = MemoryStore(store_path)
    idx = store.root / "MEMORY.md"
    if idx.exists():
        console.print(Markdown(idx.read_text()))
    else:
        console.print("[dim]memory is empty[/dim]")


if __name__ == "__main__":
    app()
