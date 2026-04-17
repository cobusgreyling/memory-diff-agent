# memory-diff-agent

A LangGraph research partner whose memory is **visible**, **reviewable**, and **git-backed**.

After every turn, the agent proposes patches to its own memory store — and shows you a colored diff before applying. The store is a folder of markdown files with its own private git history, so you can `git log` your agent's mind.

## Why

Most LLM agents have memory that is one of:
- **Opaque** — vector blobs you can't inspect
- **Append-only** — chat logs that pile up forever
- **Silent** — written without your awareness

This project takes the opposite stance:
- **Structured** — four typed kinds of records (user, feedback, project, reference)
- **Reviewable** — every change is proposed, shown, and approved (or auto-applied)
- **Diffable** — `git log`, `git blame`, `git checkout` all work on memory
- **Editable** — it's just markdown; open the files in your editor

## Install

```bash
pip install -e .
export ANTHROPIC_API_KEY=...
```

## Use

```bash
memory-diff chat                  # interactive REPL with approval prompts
memory-diff chat --auto-apply     # write memory without asking
memory-diff log                   # show memory commit history
memory-diff mem                   # print the memory index
```

## What a turn looks like

```
you › I'm researching how transformer KV-caches behave under long-context inference.

agent ›
KV-cache behavior under long-context is one of the more interesting bottlenecks…

  create [user] user-research-focus — captures the user's stated research area
  create [project] project-question-kv-cache — defines the central question

apply? [Y/n/s] y

╭──────────── memory diff ─────────────╮
│ + CREATE [user] user-research-focus  │
│   User research focus                │
│   why: captures the user's stated …  │
│     + Researching transformer KV-…   │
│                                      │
│ + CREATE [project] project-question… │
│   Central question                   │
│   why: defines the central question  │
│     + How do KV-caches behave at …   │
╰──────────────────────────────────────╯
committed a1b2c3d
```

## Anatomy

```
src/memory_diff/
  schemas.py   # MemoryOp, MemoryPatch (Pydantic)
  store.py     # markdown + git store
  diff.py      # rich-rendered colored diff
  graph.py     # LangGraph: respond → propose
  cli.py       # typer CLI: chat, log, mem
```

The graph has two nodes:

1. **respond** — calls the model with the full memory snapshot in the system prompt
2. **propose** — asks the model, via `with_structured_output(MemoryPatch)`, what (if anything) should change about the memory

The CLI shows the proposed patch, takes your approval, applies it to disk, rebuilds the index, and creates a git commit.

## Memory taxonomy

| type | what it is |
|------|------------|
| `user` | who the user is — background, expertise, goals |
| `feedback` | how to collaborate — style, things to avoid, validated approaches |
| `project` | the current line of inquiry — hypotheses, sources tracked, findings |
| `reference` | pointers to external resources (URLs, papers, datasets) |

## License

MIT
