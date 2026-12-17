"""Runs one orchestrator request through the Agent SDK and keeps what it cost.

Shared by main.py (one request) and evals.py (the cases in evals/cases.yaml).
The SDK is imported inside the functions so the rest of the package works without it.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Callable

from call_cap import CallCap
from gates import Gates
from loader import (BASE, active_agents, apply_poc, apply_profile, load_orchestrator, load_poc, load_subagents,
                    model_overrides, poc_specialist, poc_writer, profile_name, with_from_env)
from protocol import sdk_hooks
from run_state import RunLog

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
    # One entry per subagent report: {"agent", "status", "failed_checks"}; status "invalid"
    # when the report is not valid JSON. A quality signal for comparing model profiles.
    reports: list[dict[str, Any]] = field(default_factory=list)
    agent_call_ids: dict[str, str] = field(default_factory=dict)  # tool_use id -> agent
    # Gates still open when the run ended (orchestration/gates.py): the orchestrator stopped
    # twice with a review missing or blocker/major findings unhandled.
    gate_warnings: list[str] = field(default_factory=list)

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

    def report_stats(self) -> dict[str, int]:
        return {
            "reports": len(self.reports),
            "not_done": sum(r["status"] != "done" for r in self.reports),
            "failed_checks": sum(r["failed_checks"] for r in self.reports),
        }

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d.pop("agent_call_ids")
        d["report_stats"] = self.report_stats()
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


def tool_texts(content: Any) -> list[str]:
    """Text parts of a tool result, given as a string or a list of content blocks."""
    if isinstance(content, str):
        return [content]
    texts = []
    for block in content or []:
        text = block.get("text") if isinstance(block, dict) else getattr(block, "text", None)
        if text:
            texts.append(text)
    return texts


def summarize_report(agent: str, content: Any) -> dict[str, Any]:
    """Status and failed checks of a subagent's JSON report. The CLI may add its own text
    block (usage, agent id) to the Agent tool result, so each block is tried on its own."""
    from protocol import ProtocolError, parse_report
    for text in tool_texts(content):
        try:
            report = parse_report(text)
        except ProtocolError:
            continue
        failed = sum(not c.get("ok") for c in report.get("checks", []))
        return {"agent": agent, "status": report["status"], "failed_checks": failed}
    return {"agent": agent, "status": "invalid", "failed_checks": 0}


def optional(**fields) -> dict:
    """Drop unset fields so the SDK/CLI defaults apply."""
    return {k: v for k, v in fields.items() if v is not None}


MODES = ("with-approval", "autonomous", "poc")


def run_settings(mode: str, max_turns: int | None = None, max_budget_usd: float | None = None,
                 max_agent_calls: int | None = None, profile: str | None = None,
                 models: list[str] | None = None, request: str | None = None,
                 with_agents: list[str] | None = None, allow_spend: bool = False) -> dict:
    """Plain settings for one run, without the SDK, so they can be tested offline.

    Every mode, POC included, starts at the orchestrator: it is the system prompt and the
    only agent with the Agent tool. Models come from agents/*/config.yaml, then the model
    profile (config/models.yaml), then POC mode (workflows/poc.yaml), which swaps in cheap
    settings, narrows the subagents to the implementers listed there plus the POC record
    writer, caps the specialist calls and reserves one call for the writer, and last the per-agent overrides (TEAM_MODEL_<AGENT> env vars, `models` as AGENT=MODEL).
    On-demand specialists (`on_demand` in config.yaml) join only when the request needs
    them or `with_agents`/TEAM_WITH names them (loader.active_agents). `allow_spend` is the
    human's --allow-spend: only then may the orchestrator run the tools/ subcommands that
    spend money or reach customers (config/tools.yaml, orchestration/spend_gate.py).
    """
    if mode not in MODES:
        raise ValueError(f"mode must be one of {MODES}")
    profile = profile_name(profile)
    with_agents = [*with_from_env(), *(with_agents or [])]
    subs = active_agents(load_subagents(), request, with_agents)
    team = apply_profile({"orchestrator": load_orchestrator(), **subs}, profile)
    orch = team.pop("orchestrator")
    subagents = team
    budget = max_budget_usd
    reserved = {}
    if mode == "poc":
        poc = load_poc()
        orch = apply_poc(orch, poc["orchestrator"])
        writer = poc["writer_agent"]
        subagents = {**{n: poc_specialist(subagents[n], poc["specialist"])
                        for n in poc["specialists"] if n in subagents},
                     writer: poc_writer(subagents[writer], poc["writer"])}
        reserved = {writer: 1}
        budget = budget if budget is not None else poc["max_budget_usd"]
        if max_agent_calls is None or max_agent_calls > poc["max_agent_calls"]:
            max_agent_calls = poc["max_agent_calls"]
    for name, model in model_overrides(models).items():
        if name == "orchestrator":
            orch = {**orch, "model": model}
        elif name in subagents:
            subagents[name] = {**subagents[name], "model": model}
    return {
        "mode": mode,
        "profile": profile,
        "orchestrator": orch,
        "subagents": subagents,
        "max_turns": max_turns if max_turns is not None else orch["max_turns"],
        "max_budget_usd": budget,
        "max_agent_calls": max_agent_calls,
        "reserved_calls": reserved,
        "allow_spend": allow_spend,
    }


def build_options(cwd: Path = BASE, mode: str = "with-approval", max_turns: int | None = None,
                  max_budget_usd: float | None = None, max_agent_calls: int | None = None,
                  profile: str | None = None, models: list[str] | None = None,
                  request: str | None = None, with_agents: list[str] | None = None,
                  allow_spend: bool = False, state: dict | None = None):
    """The only place a run's SDK options are built: always the orchestrator, with its
    subagents, the protocol, run-state and gate hooks and the optional limits. `state`, if
    given, receives the run's RunLog and Gates so the caller can read them after the run."""
    from claude_agent_sdk import AgentDefinition, ClaudeAgentOptions, HookMatcher
    from bash_policy import sdk_hook
    import spend_gate

    s = run_settings(mode, max_turns, max_budget_usd, max_agent_calls, profile, models,
                     request, with_agents, allow_spend)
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
    # `tools` cannot hold patterns like Bash(git diff *), so the Bash deny-list
    # (every agent with Bash) and the per-agent allow-lists are enforced by a
    # session hook that also sees subagent calls. The orchestrator's own Bash is
    # limited to the scripts in tools/ (its bash_allow).
    policies = {n: a["bash_allow"] for n, a in subagents.items() if "Bash" in a["tools"]}
    if "Bash" in orch["tools"]:
        policies["orchestrator"] = orch["bash_allow"]
    # JSON brief/report protocol (docs/protocol.md), the run-state log
    # (docs/runs/<slug>/tasks.json and the status.md table), then the optional limits.
    log = RunLog(cwd)
    hooks = {**sdk_hooks(), **log.sdk_hooks()}
    # Review gate, open findings and the fix-loop cap (orchestration/gates.py); POC mode has no reviews.
    gates = None if mode == "poc" else Gates(log)
    if gates:
        for event, matchers in gates.sdk_hooks().items():
            hooks.setdefault(event, []).extend(matchers)
    if state is not None:
        state.update(run_log=log, gates=gates)
    pre_tool = hooks["PreToolUse"]
    if policies:
        pre_tool.append(HookMatcher(matcher="Bash", hooks=[sdk_hook(policies)]))
    # tools/ subcommands that spend money or reach customers (config/tools.yaml, spend_gate.py).
    tools = spend_gate.load_tools()
    if tools:
        pre_tool.append(HookMatcher(matcher="Bash", hooks=[spend_gate.sdk_hook(tools, s["allow_spend"])]))
    if s["max_agent_calls"] is not None:
        pre_tool.append(HookMatcher(matcher="Agent|Task", hooks=[CallCap(s["max_agent_calls"], s["reserved_calls"]).sdk_hook()]))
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
        # The scripts check it too: the second lock of the spend gate. "0" overrides a stale export.
        env={"TEAM_ALLOW_SPEND": "1" if s["allow_spend"] else "0"},
    )


def apply_message(record: RunRecord, message: Any) -> None:
    """Fold one SDK message into the record. Kept separate so it can be tested without the SDK."""
    kind = type(message).__name__
    if kind == "AssistantMessage":
        # Includes messages from inside subagents (parent_tool_use_id set), so nested
        # delegation is captured too.
        record.agents_invoked.extend(agent_calls(message.content))
        for block in message.content or []:
            if getattr(block, "name", None) in AGENT_TOOL_NAMES and getattr(block, "id", None):
                record.agent_call_ids[block.id] = (block.input or {}).get("subagent_type", "general-purpose")
    elif kind == "UserMessage":
        for block in message.content if isinstance(message.content, list) else []:
            agent = record.agent_call_ids.pop(getattr(block, "tool_use_id", None) or "", None)
            if agent:
                record.reports.append(summarize_report(agent, getattr(block, "content", None)))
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
                      max_agent_calls: int | None = None, profile: str | None = None,
                      models: list[str] | None = None,
                      with_agents: list[str] | None = None, allow_spend: bool = False) -> RunRecord:
    """Run one request through the orchestrator. `mode` is with-approval, autonomous or
    poc (see workflows/poc.md); the orchestrator receives it in the prompt."""
    from claude_agent_sdk import query

    state: dict = {}
    options = build_options(cwd, mode, max_turns, max_budget_usd, max_agent_calls, profile, models,
                            request, with_agents, allow_spend, state)
    prompt = f"Mode: {mode}\n\nRequest:\n{request}"
    record = RunRecord()
    async for message in query(prompt=prompt, options=options):
        apply_message(record, message)
        if on_message:
            on_message(message)
    if state.get("gates"):
        record.gate_warnings = list(state["gates"].warnings)
    return record


def format_usage(record: RunRecord) -> str:
    t = record.total_tokens()
    cost = "n/a" if record.total_cost_usd is None else f"${record.total_cost_usd:.4f}"
    return (
        f"cost={cost} turns={record.num_turns} time={record.duration_ms / 1000:.1f}s "
        f"in={t['inputTokens']} out={t['outputTokens']} "
        f"cache_read={t['cacheReadInputTokens']} cache_write={t['cacheCreationInputTokens']}"
    )
