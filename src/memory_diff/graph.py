from __future__ import annotations

from typing import TypedDict

from langchain_anthropic import ChatAnthropic
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage
from langgraph.graph import END, StateGraph

from .schemas import MemoryPatch
from .store import MemoryStore

SYSTEM_PROMPT = """You are a research partner helping the user explore a topic over many sessions.

You have a persistent memory composed of four kinds of records:
  - user: who the user is — background, expertise, goals
  - feedback: how the user wants you to collaborate (style, what to avoid, validated approaches)
  - project: the current line of inquiry — hypotheses, sources tracked, open questions, findings
  - reference: pointers to external resources (URLs, papers, datasets, tools)

Current memory:
---
{memory_snapshot}
---

Respond as a thoughtful research partner. Cite memory naturally when it bears on the question.
If the user contradicts something in memory, surface the contradiction explicitly rather than silently overwriting it."""

PATCH_PROMPT = """You just had this exchange. Decide what (if anything) is worth remembering for future sessions.

Current memory:
---
{memory_snapshot}
---

Latest exchange:
USER: {user_msg}
YOU:  {agent_msg}

Rules:
- Only propose changes for information that is non-obvious AND useful in future turns.
- Never propose changes that merely restate the user's message.
- Prefer updating an existing record over creating a near-duplicate.
- For create/update, provide the COMPLETE new body — not a diff.
- Names are kebab-case: 'user-background', 'project-hypothesis-x', 'ref-paper-attention-is-all-you-need'.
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
