"""LangGraph orchestration: retrieve -> model <-> tools (bounded loop) -> end.

LangGraph is used for exactly what it is good at here: an explicit, inspectable tool-calling loop with a
hard step limit. Everything else (persistence, delivery, policy checks) lives in engine.py."""
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph

from ..audit import log_error
from ..db import tenant_tx
from ..kb.retriever import get_retriever
from ..llm.base import LLMError, LLMProvider
from .prompts import build_system_prompt
from .tools import ToolContext, run_tool, tool_specs

MAX_STEPS = 6
MAX_CALLS_PER_STEP = 4


class AgentState(TypedDict, total=False):
    messages: list[dict]
    kb_hits: list[dict]
    steps: int
    reply: str
    failed: bool
    retryable_error: bool
    usage: list[dict]
    tools_used: list[str]


def build_graph(llm: LLMProvider, ctx: ToolContext, llm_context: dict, flagged: bool) -> Any:
    specs = tool_specs(ctx)

    def retrieve(state: AgentState) -> dict:
        if not ctx.config.get("knowledge_enabled", True):
            return {"kb_hits": []}
        try:
            query = state["messages"][-1]["content"]
            with tenant_tx(ctx.tenant_id) as tx:
                hits = [h.dict() for h in get_retriever().search(tx, query, k=4)]
        except Exception as e:  # retrieval problems must degrade gracefully, not kill the reply
            log_error("agent.retrieve", "knowledge retrieval failed", repr(e), ctx.tenant_id)
            hits = []
        return {"kb_hits": hits}

    def model(state: AgentState) -> dict:
        system = build_system_prompt(ctx.tenant, ctx.config, ctx.lang, llm_context["now_label"], state.get("kb_hits", []), flagged)
        llm_context["kb_hits"] = state.get("kb_hits", [])
        steps = state.get("steps", 0)
        offer_tools = specs if steps < MAX_STEPS - 1 else []  # last step must produce text
        resp, err, retryable_error = None, "", False
        for _ in range(2):  # one retry on provider failure
            try:
                resp = llm.generate(system, state["messages"], offer_tools, llm_context)
                break
            except LLMError as e:
                err = str(e)
                retryable_error = e.retryable
        if resp is None:
            log_error("agent.llm", f"{llm.name} failed twice", err, ctx.tenant_id)
            return {"failed": True, "retryable_error": retryable_error, "reply": "", "steps": steps + 1}
        usage = state.get("usage", []) + [{"provider": llm.name, "model": llm.model, "in": resp.input_tokens,
                                           "out": resp.output_tokens, "simulated": llm.simulated}]
        if resp.tool_calls and offer_tools:
            calls = resp.tool_calls[:MAX_CALLS_PER_STEP]
            msgs = state["messages"] + [{"role": "assistant", "content": resp.text, "tool_calls": calls, "raw": resp.raw}]
            return {"messages": msgs, "usage": usage, "steps": steps + 1, "reply": ""}
        return {"reply": resp.text, "usage": usage, "steps": steps + 1}

    def tools(state: AgentState) -> dict:
        msgs = list(state["messages"])
        used = list(state.get("tools_used", []))
        for call in msgs[-1]["tool_calls"]:
            result = run_tool(ctx, call.name, call.args)
            used.append(call.name)
            msgs.append({"role": "tool", "name": call.name, "tool_call_id": call.id, "content": result})
        return {"messages": msgs, "tools_used": used}

    def route(state: AgentState) -> str:
        last = state["messages"][-1]
        return "tools" if last["role"] == "assistant" and last.get("tool_calls") and not state.get("failed") else END

    g = StateGraph(AgentState)
    g.add_node("retrieve", retrieve)
    g.add_node("model", model)
    g.add_node("tools", tools)
    g.add_edge(START, "retrieve")
    g.add_edge("retrieve", "model")
    g.add_conditional_edges("model", route, {"tools": "tools", END: END})
    g.add_edge("tools", "model")
    return g.compile()
