![memory-diff-agent — git log your agent's mind](images/memory-diff-agent.jpg)

# memory-diff-agent

> A LangGraph research partner whose memory is **visible**, **reviewable**, and **git-backed**.

📝 **Read the blog post:** [BLOG.md](BLOG.md) — the full write-up of why this exists and how it works.

After every turn, the agent proposes patches to its own memory store. You see a colored diff *before* anything is written, approve or skip, and every applied change is committed to a private git repo inside the store directory. You can `git log`, `git blame`, and `git checkout` your agent's mind.

```
╭──────────────────────────────── memory diff ─────────────────────────────────╮
│ + CREATE [feedback] feedback-style                                           │
│   Response Style Preferences                                                 │
│   why: User explicitly stated a preference for terse, dense answers.         │
│     + - Keep answers short and dense                                         │
│     + - Skip qualifiers (avoid "it depends", hedging language)               │
│     + - Don't pad — user will ask follow-ups if they want more               │
│                                                                              │
│ ~ UPDATE [project] project-kv-cache-research                                 │
│   why: Adding attention sinks paper as the grounding reference.              │
│     -## Open Questions                                                       │
│     +## Current Focus                                                        │
│     +KV eviction grounded in attention sinks (Xiao et al., 2023).            │
╰──────────────────────────────────────────────────────────────────────────────╯
committed 4538b37
```

## Why this exists

Most LLM agents have memory that is one of:

- **Opaque** — vector blobs you can't inspect or edit
- **Append-only** — chat logs that grow forever, with no curation
- **Silent** — written without your awareness, surfacing only when something goes wrong

This project takes the opposite stance:

| Property | What it means here |
|---|---|
| **Structured** | Four typed kinds of records (`user`, `feedback`, `project`, `reference`) |
| **Reviewable** | Every change is *proposed* first; you approve, skip, or edit |
| **Diffable** | `git log`, `git blame`, `git diff` all work — memory has a real history |
| **Editable** | It's just markdown; open the files in your editor anytime |
| **Portable** | The whole "agent state" is a folder of `.md` files. Tar it. Email it. Sync it. |

The result: an agent you can actually *trust* with long-running context, because the contract is legible. You always know what it has remembered about you, why, and when each fact was added.

## Quickstart

```bash
git clone https://github.com/cobusgreyling/memory-diff-agent
cd memory-diff-agent
python3 -m venv .venv && source .venv/bin/activate
pip install -e .
export ANTHROPIC_API_KEY=sk-ant-...

memory-diff chat
```

That's it. The first time you run it, a `memory_store/` directory is created and initialized as its own git repo. Each turn that produces memory changes becomes a commit.

## Commands

```bash
memory-diff chat                  # interactive REPL with approval prompts
memory-diff chat --auto-apply     # write memory without prompting
memory-diff chat --model claude-opus-4-7
memory-diff chat --store ~/research/quantum-computing/memory

memory-diff log                   # show memory commit history
memory-diff log -n 50

memory-diff mem                   # print the memory index (MEMORY.md)
```

In the REPL, slash commands work too:

| Command | Effect |
|---|---|
| `/log` | print git log of memory store |
| `/mem` | print current memory index |
| `/exit` | quit |

When a patch is proposed, the prompt is `[Y/n/s]`:

- **Y** (default) — apply all proposed ops
- **n** — skip the whole patch
- **s** — go through ops one at a time

## How it works

The agent is a two-node LangGraph pipeline:

```
        ┌─────────────┐         ┌─────────────┐
user ─► │   respond   │ ──────► │   propose   │ ──► (patch)
        └─────────────┘         └─────────────┘
               ▲                        │
               │                        ▼
        memory snapshot         MemoryPatch (Pydantic)
        injected into                    │
        system prompt                    ▼
                                ┌─────────────┐
                                │  approve?   │
                                └──────┬──────┘
                                       │
                                       ▼
                                 store.apply()
                                 store.commit()
                                 render_ops()
```

1. **respond** — the full memory snapshot is rendered into the system prompt; the model answers the user normally
2. **propose** — a second model call (with `with_structured_output(MemoryPatch)`) decides what (if anything) about the exchange is worth remembering, returning a list of typed `MemoryOp`s
3. **review** — the CLI shows a diff and asks for approval
4. **apply + commit** — approved ops are written to disk, the index (`MEMORY.md`) is rebuilt, and the change is committed

The two-phase design — *answer first, decide what to remember second* — is deliberate. It lets the model treat memory as an editorial decision after the fact, not a mid-thought distraction.

## Memory taxonomy

Four record types, each tuned for a different question the agent might ask itself in a future turn:

| Type | Question it answers | Examples |
|------|---------------------|----------|
| `user` | *Who am I talking to?* | "10y Go background", "PhD in NLP", "works at a fintech" |
| `feedback` | *How do they want me to behave?* | "wants terse answers, no qualifiers", "prefers code examples", "use bullet lists for comparisons" |
| `project` | *What are we working on?* | hypotheses, findings, open questions, sources tracked |
| `reference` | *What external resources matter?* | papers, URLs, datasets, tools |

The `user` vs `feedback` boundary is the most error-prone — the prompt is explicit about it: collaboration preferences ("be terse", "skip the qualifiers") are *never* `user`, they are always `feedback`. If in doubt: *is this about who they are, or how they want me to behave?* Behavior → feedback.

## Anatomy

```
src/memory_diff/
  schemas.py    # MemoryOp, MemoryPatch — Pydantic models for structured output
  store.py      # MemoryStore: markdown frontmatter, git commits, MEMORY.md index rebuild
  diff.py       # rich-rendered colored diff (sigils, unified-diff hunks, why)
  graph.py      # LangGraph: respond → propose, plus the system + patch prompts
  cli.py        # typer CLI: chat, log, mem
scripts/
  smoke.py      # non-interactive 3-turn end-to-end test (useful for prompt iteration)
memory_store/   # created at runtime; nested git repo
  MEMORY.md         # auto-generated index, grouped by type
  user-*.md         # one file per memory record
  feedback-*.md
  project-*.md
  ref-*.md
```

Each memory file is plain markdown with YAML-ish frontmatter:

```markdown
---
name: feedback-style
title: Response Style Preferences
description: Use when formulating any response — governs length, tone, qualifier usage.
type: feedback
---

- Keep answers short and dense
- Skip qualifiers (avoid "it depends", hedging language)
- Don't pad — user will ask follow-ups if they want more
```

## A real session

Three turns from `scripts/smoke.py`, slightly trimmed. The agent's responses are real but elided for length.

```
─── turn 1 ───
you › I'm a software engineer with a Go background, researching how transformer
      KV-caches behave under long-context inference…

agent › The KV-cache stores key/value tensors for every token, every layer,
        every head. Memory scales as 2 × layers × heads × head_dim × seq_len ×
        bytes. For LLaMA-3 70B at 128K context that's ~40 GB per sequence.…

  + CREATE [user]    user-background — captures role, language background, focus
  + CREATE [project] project-kv-cache-research — tracks goal and ground covered

─── turn 2 ───
you › Please be terse with me — short, dense answers. Skip the qualifiers.

agent › Got it. What's your first question?

  + CREATE [feedback] feedback-style — short, dense, no qualifiers

─── turn 3 ───
you › Track this paper: 'Efficient Streaming Language Models with Attention
      Sinks' (Xiao et al, 2023) — basis for my current line of thinking.

agent › Noted. The core claim: keeping a few "sink" tokens (especially position
        0) plus a sliding window is sufficient for stable streaming inference.…

  + CREATE [reference] ref-paper-attention-sinks — tracks the paper
  ~ UPDATE [project]  project-kv-cache-research — links paper into current focus
```

After turn 3, `git log` inside `memory_store/`:

```
4538b37 turn 3
d277ae5 turn 2
ddb94a6 turn 1
97fd15d init memory store
```

You can `git checkout d277ae5` to see exactly what the agent knew after turn 2. You can `git diff turn 1..turn 3 -- project-kv-cache-research.md` to see how its understanding of the project evolved. The history is real.

## Customization

**Different model.** Pass `--model` (any Anthropic model id):

```bash
memory-diff chat --model claude-opus-4-7
memory-diff chat --model claude-haiku-4-5-20251001
```

**Different store location.** The store is just a directory:

```bash
memory-diff chat --store ~/projects/dissertation/memory
```

You can keep one store per project, sync stores via Dropbox or git remote, or even fork a store to explore alternative research directions.

**Different prompts.** The system and patch prompts live in [`src/memory_diff/graph.py`](src/memory_diff/graph.py). The patch prompt in particular is where you tune the *editorial taste* of the agent — what's worth remembering vs. what's noise.

**Different LLM provider.** The graph depends on `langchain-anthropic`, but the memory store, diff renderer, and CLI are provider-agnostic. Swapping in `langchain-openai` or `langchain-google-genai` is a one-file change in `graph.py`.

## Comparison

| Approach | Inspectable? | Diffable? | Editable? | Self-curating? |
|---|---|---|---|---|
| `ConversationBufferMemory` | yes (raw transcript) | no | no | no |
| Vector memory (Chroma, etc.) | indirectly | no | no | no |
| `ConversationSummaryMemory` | yes (one summary) | no | yes (with effort) | partially |
| LangMem / mem0 | yes (records) | no | yes | yes |
| **memory-diff-agent** | **yes (typed records)** | **yes (git)** | **yes (markdown files)** | **yes (with approval)** |

The differentiator is the **review-before-write** loop. Every other memory system writes silently and forces you to audit after the fact. Here, nothing enters the store without you seeing what's about to land — and once it's there, it's a markdown file you can edit by hand, and a git commit you can revert.

## Limitations & where this is going

- **No retrieval.** The full memory is injected into every system prompt. That works fine for ~50 records of a few hundred tokens each. Past that, the cost is real and a retrieval layer makes sense.
- **No conflict resolution.** If the user contradicts a fact in memory, the system prompt asks the model to surface it — but resolution is conversational, not structured. A future version could add a "memory challenge" flow that explicitly proposes a `delete` + `create` patch when contradictions are detected.
- **One memory per store, no per-project scoping inside a store.** If you want isolation, use separate `--store` directories.
- **No multi-user.** A single store is one mental model of one person.

Open ideas worth trying:
- A `memory-diff blame <fact>` that uses git blame to show *which turn* a fact entered memory, plus the user message that triggered it
- A `memory-diff diff <ref1> <ref2>` for comparing the agent's understanding at two points in time
- Web UI rendering the store live as you chat in the terminal
- Periodic "memory consolidation" passes that propose merges of overlapping records

## License

MIT
