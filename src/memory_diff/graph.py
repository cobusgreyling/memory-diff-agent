from __future__ import annotations

from typing import TypedDict

from langchain_anthropic import ChatAnthropic
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage
from langgraph.graph import END, StateGraph

from .schemas import MemoryPatch
from .store import MemoryStore

SYSTEM_PROMPT = """You are a research partner helping the user explore a topic over many sessions.

You have a persistent memory composed of four kinds of records:
  - user: who the user is — background, expertise, role, stated goals
  - feedback: HOW the user wants you to collaborate — response style, format preferences, things to avoid, approaches they've validated
  - project: the current line of inquiry — hypotheses, sources tracked, open questions, findings
  - reference: pointers to external resources (URLs, papers, datasets, tools)

Current memory:
---
{memory_snapshot}
---

Respond as a thoughtful research partner. Apply the user's stated preferences (especially anything in `feedback`) consistently.
If the user contradicts something in memory, surface the contradiction explicitly rather than silently overwriting it.

IMPORTANT — never narrate memory operations. Do NOT say things like "Saving that to memory", "Got it, I'll remember that", or "*Saving: …*". The system shows the user a diff of memory changes after every turn, so any self-announcement is noise. Just answer the question."""

PATCH_PROMPT = """You just had this exchange. Decide what (if anything) is worth remembering for future sessions.

Current memory:
---
{memory_snapshot}
---

Latest exchange:
USER: {user_msg}
YOU:  {agent_msg}

Type taxonomy — pick carefully:
  - user      : facts about WHO the user is (role, expertise, background, stated goals)
                  e.g. "10y Go background", "PhD in NLP", "works at a fintech"
  - feedback  : HOW the user wants you to collaborate (style, format, length, tone, things to avoid,
                approaches they've validated). Anything that should change your future behavior, not your
                future knowledge, goes here.
                  e.g. "wants terse answers, no qualifiers", "prefers code examples over prose",
                       "validated: use bullet lists for comparisons"
  - project   : the substance of the current inquiry — hypotheses, findings, open questions, sources tracked
  - reference : pointers to external resources (papers, URLs, datasets, tools)

A common mistake is filing collaboration preferences ("be terse", "skip the qualifiers") under `user`.
They are NEVER user — they are always `feedback`. If in doubt, ask: "is this about who they are, or how they
want me to behave?" Behavior → feedback.

Rules:
- Only propose changes for information that is non-obvious AND useful in future turns.
- Never propose changes that merely restate the user's message.
- Prefer updating an existing record over creating a near-duplicate.
- Do NOT mix categories within one record (e.g. don't put a style preference inside a user-background record).
- For create/update, provide the COMPLETE new body — not a diff.
- Names are kebab-case: 'user-background', 'feedback-tone', 'project-hypothesis-x', 'ref-paper-xyz'.
- Each op MUST include a 'reason' explaining the motivation.
- If nothing meaningful was learned, return an empty ops list.
"""


class AgentState(TypedDict):
    messages: list[BaseMessage]
    memory_snapshot: str
    before: dict[str, str]
    proposed_patch: MemoryPatch | None


def _snapshot(store: MemoryStore) -> tuple[str, dict[str, str]]:
    records = store.load_all()
    if not records:
        return "(empty)", {}
    bodies = {r.name: r.content for r in records}
    chunks: list[str] = []
    for r in records:
        chunks.append(
            f"### [{r.type}] {r.name}: {r.title}\n{r.description}\n\n{r.content}".rstrip()
        )
    return "\n\n".join(chunks), bodies


def build_graph(store: MemoryStore, model: str = "claude-sonnet-4-6"):
    llm = ChatAnthropic(model=model, temperature=0.2)
    patch_llm = llm.with_structured_output(MemoryPatch)

    def respond(state: AgentState) -> dict:
        snap, before = _snapshot(store)
        sys = SystemMessage(content=SYSTEM_PROMPT.format(memory_snapshot=snap))
        reply = llm.invoke([sys, *state["messages"]])
        return {
            "messages": [*state["messages"], reply],
            "memory_snapshot": snap,
            "before": before,
        }

    def propose(state: AgentState) -> dict:
        last_user = next(
            (m for m in reversed(state["messages"]) if isinstance(m, HumanMessage)),
            None,
        )
        last_ai = next(
            (m for m in reversed(state["messages"]) if isinstance(m, AIMessage)),
            None,
        )
        prompt = PATCH_PROMPT.format(
            memory_snapshot=state["memory_snapshot"],
            user_msg=last_user.content if last_user else "",
            agent_msg=last_ai.content if last_ai else "",
        )
        patch = patch_llm.invoke(prompt)
        return {"proposed_patch": patch}

    g: StateGraph = StateGraph(AgentState)
    g.add_node("respond", respond)
    g.add_node("propose", propose)
    g.set_entry_point("respond")
    g.add_edge("respond", "propose")
    g.add_edge("propose", END)
    return g.compile()
