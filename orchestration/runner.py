"""Runs one orchestrator request through the Agent SDK and keeps what it cost.

Shared by main.py (one request) and evals.py (the cases in evals/cases.yaml).
The SDK is imported inside the functions so the rest of the package works without it.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Callable

from call_cap import CallCap
from loader import BASE, apply_poc, load_orchestrator, load_poc, load_subagents, poc_specialist
from protocol import sdk_hooks

# The subagent tool was called "Task" in older Claude Code versions.
AGENT_TOOL_NAMES = {"Agent", "Task"}


@dataclass
class RunRecord:
    """What one run did and cost. Every field is JSON-serializable."""

    agents_invoked: list[str] = field(default_factory=list)  # in call order, may repeat
    result: str | None = None
    subtype: str | None = None  # "success", "error_max_turns", "error_max_budget_usd", ...
    is_error: bool = False
    num_turns: int = 0
    duration_ms: int = 0
    total_cost_usd: float | None = None
    usage: dict[str, Any] = field(default_factory=dict)  # orchestrator tokens, API shape
    model_usage: dict[str, Any] = field(default_factory=dict)  # per model, includes subagents
    permission_denials: int = 0
    session_id: str | None = None

    @property
    def unique_agents(self) -> list[str]:
        return sorted(set(self.agents_invoked))

    def total_tokens(self) -> dict[str, int]:
        """Token totals across all models, so subagent usage is included."""
        keys = ("inputTokens", "outputTokens", "cacheReadInputTokens", "cacheCreationInputTokens")
        totals = {k: 0 for k in keys}
        for m in self.model_usage.values():
            for k in keys:
                totals[k] += int(m.get(k) or 0)
        return totals

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["unique_agents"] = self.unique_agents
        d["total_tokens"] = self.total_tokens()
        return d


def agent_calls(content: list[Any]) -> list[str]:
    """Return the subagent_type of every Agent tool call in a list of content blocks."""
    names = []
    for block in content or []:
        if getattr(block, "name", None) in AGENT_TOOL_NAMES:
            names.append((getattr(block, "input", None) or {}).get("subagent_type", "general-purpose"))
    return names


def optional(**fields) -> dict:
    """Drop unset fields so the SDK/CLI defaults apply."""
    return {k: v for k, v in fields.items() if v is not None}


MODES = ("with-approval", "autonomous", "poc")


def run_settings(mode: str, max_turns: int | None = None, max_budget_usd: float | None = None,
                 max_agent_calls: int | None = None) -> dict:
    """Plain settings for one run, without the SDK, so they can be tested offline.

    Every mode, POC included, starts at the orchestrator: it is the system prompt and the
    only agent with the Agent tool. POC mode (workflows/poc.yaml) swaps in cheap settings,
    narrows the subagents to the implementers listed there and caps the calls.
    """
    if mode not in MODES:
        raise ValueError(f"mode must be one of {MODES}")
    orch = load_orchestrator()
    subagents = load_subagents()
    budget = max_budget_usd
    if mode == "poc":
        poc = load_poc()
        orch = apply_poc(orch, poc["orchestrator"])
        subagents = {n: poc_specialist(subagents[n], poc["specialist"]) for n in poc["specialists"]}
        budget = budget if budget is not None else poc["max_budget_usd"]
        if max_agent_calls is None or max_agent_calls > poc["max_agent_calls"]:
            max_agent_calls = poc["max_agent_calls"]
    return {
        "mode": mode,
        "orchestrator": orch,
        "subagents": subagents,
        "max_turns": max_turns if max_turns is not None else orch["max_turns"],
        "max_budget_usd": budget,
        "max_agent_calls": max_agent_calls,
    }


def build_options(cwd: Path = BASE, mode: str = "with-approval", max_turns: int | None = None,
                  max_budget_usd: float | None = None, max_agent_calls: int | None = None):
    """The only place a run's SDK options are built: always the orchestrator, with its
    subagents, the protocol hooks and the optional limits."""
    from claude_agent_sdk import AgentDefinition, ClaudeAgentOptions, HookMatcher
    from bash_policy import sdk_hook

    s = run_settings(mode, max_turns, max_budget_usd, max_agent_calls)
    orch, subagents = s["orchestrator"], s["subagents"]
    agents = {
        name: AgentDefinition(
            description=a["description"],
            prompt=a["prompt"],
            tools=a["tools"],
            model=a["model"],
            **optional(maxTurns=a["max_turns"], effort=a["effort"]),
        )
        for name, a in subagents.items()
    }
    # `tools` cannot hold patterns like Bash(git diff *), so per-agent Bash
    # allow-lists are enforced by a session hook that also sees subagent calls.
    policies = {n: a["bash_allow"] for n, a in subagents.items() if a["bash_allow"]}
    # JSON brief/report protocol (docs/protocol.md), then the optional limits.
    hooks = sdk_hooks()
    pre_tool = hooks["PreToolUse"]
    if policies:
        pre_tool.append(HookMatcher(matcher="Bash", hooks=[sdk_hook(policies)]))
    if s["max_agent_calls"] is not None:
        pre_tool.append(HookMatcher(matcher="Agent|Task", hooks=[CallCap(s["max_agent_calls"]).sdk_hook()]))
    return ClaudeAgentOptions(
        system_prompt=orch["prompt"],
        agents=agents,
        allowed_tools=orch["tools"],
        model=orch["model"],
        cwd=str(cwd),
        **optional(
            max_turns=s["max_turns"],
            max_budget_usd=s["max_budget_usd"],
            effort=orch["effort"],
        ),
        hooks=hooks,
    )


def apply_message(record: RunRecord, message: Any) -> None:
    """Fold one SDK message into the record. Kept separate so it can be tested without the SDK."""
    kind = type(message).__name__
    if kind == "AssistantMessage":
        # Includes messages from inside subagents (parent_tool_use_id set), so nested
        # delegation is captured too.
        record.agents_invoked.extend(agent_calls(message.content))
    elif kind == "ResultMessage":
        record.result = message.result
        record.subtype = message.subtype
        record.is_error = bool(message.is_error)
        record.num_turns = message.num_turns
        record.duration_ms = message.duration_ms
        record.total_cost_usd = message.total_cost_usd
        record.usage = message.usage or {}
        record.model_usage = dict(message.model_usage or {})
        record.permission_denials = len(message.permission_denials or [])
        record.session_id = message.session_id


async def run_request(request: str, mode: str, cwd: Path = BASE,
                      max_turns: int | None = None, max_budget_usd: float | None = None,
                      on_message: Callable[[Any], None] | None = None,
                      max_agent_calls: int | None = None) -> RunRecord:
    """Run one request through the orchestrator. `mode` is with-approval, autonomous or
    poc (see workflows/poc.md); the orchestrator receives it in the prompt."""
    from claude_agent_sdk import query

    options = build_options(cwd, mode, max_turns, max_budget_usd, max_agent_calls)
    prompt = f"Mode: {mode}\n\nRequest:\n{request}"
    record = RunRecord()
    async for message in query(prompt=prompt, options=options):
        apply_message(record, message)
        if on_message:
            on_message(message)
    return record


def format_usage(record: RunRecord) -> str:
    t = record.total_tokens()
    cost = "n/a" if record.total_cost_usd is None else f"${record.total_cost_usd:.4f}"
    return (
        f"cost={cost} turns={record.num_turns} time={record.duration_ms / 1000:.1f}s "
        f"in={t['inputTokens']} out={t['outputTokens']} "
        f"cache_read={t['cacheReadInputTokens']} cache_write={t['cacheCreationInputTokens']}"
    )
