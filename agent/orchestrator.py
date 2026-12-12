# -*- coding: utf-8 -*-
"""Deep Agents orchestrator.  /  Deep Agents 오케스트레이터.

create_deep_agent(model, tools, system_prompt) with the five tools in agent/tools.py.
The rule engine stays the source of truth: the model reads the new designations, calls
the tools, settles what the rule table could not, and writes one ledger row per event.
It has no tool that sends anything outside; alerts go out after a person approves
(agent/approval.py).
"""
import ast
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "agent"))
import tools as T  # noqa: E402
import ledger  # noqa: E402

MODEL = os.environ.get("ODD_MODEL", "claude-opus-5-5")
PROJECT = os.environ.get("LANGSMITH_PROJECT") or os.environ.get("LANGCHAIN_PROJECT") or "odd-bridge"

SYSTEM_PROMPT = """You run ODD Bridge for one Korean investor. Each run you check the FDA orphan drug
designations that are new since the last run, find the Korean listed company behind each one, and
record whether the designation is already known in Korea. A designation counts as a buy signal only
when it is from 2025 or later and neither Korean news nor a DART disclosure has reported it.

How to work:
1. Call fetch_fda_diff first. If new_count is 0, call no other tool and answer exactly: SILENT
2. For every event: call lookup_rules. If it returns a ticker (or you settle one, see 3), call
   search_korean_news with the Korean company name and search_dart. Then call write_ledger once.
   Events without a ticker need only lookup_rules and write_ledger.
3. lookup_rules is the rule engine. When its status is "confirmed", that link is final: do not
   argue with it. Only when the status is "fallback" (the table did not match) do you judge.
   If you know the sponsor is tied to a Korean listed company (for example a foreign subsidiary of
   one), pass that ticker as agent_ticker, but only from known_listed. If you are not sure,
   leave it empty: an unlinked event costs less than a wrong link.
4. search_dart marks filings "designation", "ambiguous" or "other". For an ambiguous filing, read
   body_head. If the body shows the filing is about something else (another trial, another drug),
   put its rcept_no in dart_unrelated. If you cannot tell, leave it out; it then counts as a
   disclosure. If search_dart or search_korean_news returns status "error", say so in agent_reason;
   never treat a failed check as "nothing found".
5. write_ledger computes the verdict from the evidence. In agent_reason write one line in Korean:
   what you decided and why. When you set agent_ticker or dart_unrelated, the reason must name the
   evidence (the sponsor name, the words in the filing body).
6. You never send alerts, reports or messages. The ledger marks alert-worthy rows awaiting_approval
   and a person decides. Do not process an event twice: if write_ledger says duplicate, move on.

When every event is written, answer with one short Korean line per event: event_id, verdict, and
for any event where you used agent_ticker or dart_unrelated, the reason."""


def wrapped_tools():
    from langchain_core.tools import tool
    return [tool(f, parse_docstring=True) for f in T.TOOLS]


def make_model(name=MODEL):
    """Claude via langchain-anthropic. Effort medium (Opus 5.5 default), adaptive thinking is on by
    default. Server-side refusal fallback is on: if the model declines, the API retries the request on
    a fallback model chosen by refusal category."""
    from langchain_anthropic import ChatAnthropic
    return ChatAnthropic(model=name, max_tokens=16000, reasoning_effort="medium",
                         betas=["server-side-fallback-2026-07-01"], model_kwargs={"fallbacks": "default"},
                         max_retries=3, timeout=600)


def build(model):
    from deepagents import create_deep_agent
    return create_deep_agent(model=model, tools=wrapped_tools(), system_prompt=SYSTEM_PROMPT,
                             name="odd-bridge")


def tracing_on():
    v = (os.environ.get("LANGSMITH_TRACING") or os.environ.get("LANGCHAIN_TRACING_V2") or "").lower()
    return v in ("1", "true", "yes")


def trace_url(runs):
    if not tracing_on() or not runs:
        return ""
    try:
        from langchain_core.tracers.langchain import wait_for_all_tracers
        from langsmith import Client
        wait_for_all_tracers()
        root = runs[0]
        return Client().get_run_url(run=root, project_name=PROJECT)
    except Exception as err:  # tracing must never break a run
        return f"(trace URL unavailable: {type(err).__name__})"


def run(session, model, note=""):
    """One agent run over the session's events. Returns a summary dict."""
    from langchain_core.tracers.context import collect_runs
    T.configure(session)
    agent = build(model)
    msg = (f"Run {session.run_id} ({session.mode}). Profile: {session.profile.get('name')}. "
           f"Today is {session.today.isoformat()}. {note}").strip()
    cfg = {"recursion_limit": 500, "run_name": f"odd-bridge {session.mode} {session.run_id}",
           "tags": ["odd-bridge", session.mode], "metadata": {"run_id": session.run_id,
                                                              "profile": session.profile.get("name")}}
    pending = [eid for eid in session.events if eid not in ledger.processed_ids(session.ledger_path)]
    with collect_runs() as cb:
        result = agent.invoke({"messages": [{"role": "user", "content": msg}]}, config=cfg)
    final = result["messages"][-1]
    text = final.content if isinstance(final.content, str) else " ".join(
        b.get("text", "") for b in final.content if isinstance(b, dict))
    done = ledger.processed_ids(session.ledger_path)
    fetched = any(t == "fetch_fda_diff" for t, _ in session.calls)
    missed = [eid for eid in session.events if eid not in done] if fetched else []
    for eid in missed:   # safety net: the agent skipped an event, record it with the rule verdict
        T.write_ledger(eid, agent_reason="[safety-net] 에이전트가 기록하지 않아 코드가 규칙 판정으로 기록")
    url = trace_url(cb.traced_runs)
    silent = not pending                      # decided by the data, not by how the model phrased it
    tool_calls = [t for t, _ in session.calls]
    ledger.append({"kind": "run", "run_id": session.run_id, "mode": session.mode,
                   "profile": session.profile.get("name"), "events": len(session.events),
                   "result": "SILENT" if silent else "DONE", "safety_net": missed,
                   "tool_calls": len(tool_calls), "model_reply": text.strip()[:300], "trace_url": url},
                  session.ledger_path)
    return {"text": text, "silent": silent, "missed": missed, "trace_url": url, "tool_calls": tool_calls}


# ------------------------------------------------------------------ offline test double

def scripted_model():
    """A stand-in chat model for offline runs and tests. It is NOT an LLM: it follows the
    procedure in SYSTEM_PROMPT mechanically (never sets agent_ticker or dart_unrelated) so the
    Deep Agents graph, the tools and the ledger can be exercised without an API key."""
    from langchain_core.language_models.chat_models import BaseChatModel
    from langchain_core.messages import AIMessage, ToolMessage
    from langchain_core.outputs import ChatGeneration, ChatResult

    def parse(content):
        if isinstance(content, list):
            content = " ".join(c.get("text", "") if isinstance(c, dict) else str(c) for c in content)
        try:
            return json.loads(content)
        except (TypeError, ValueError):
            try:
                return ast.literal_eval(content)
            except (ValueError, SyntaxError):
                return {}

    class Scripted(BaseChatModel):
        @property
        def _llm_type(self):
            return "odd-bridge-scripted"

        def bind_tools(self, tools, **kw):
            return self

        def _generate(self, messages, stop=None, run_manager=None, **kw):
            n = sum(isinstance(m, AIMessage) for m in messages)

            def call(name, args):
                return ChatResult(generations=[ChatGeneration(message=AIMessage(
                    content="", tool_calls=[{"name": name, "args": args, "id": f"c{n}"}]))])

            def say(text):
                return ChatResult(generations=[ChatGeneration(message=AIMessage(content=text))])

            results = [(m.name, parse(m.content)) for m in messages if isinstance(m, ToolMessage)]
            if not results:
                return call("fetch_fda_diff", {})
            diff = next(r for name, r in results if name == "fetch_fda_diff")
            if diff.get("new_count", 0) == 0:
                return say("SILENT")
            last_name, last = results[-1]
            events = [e["event_id"] for e in diff["events"]]
            written = [r.get("event_id") for name, r in results if name == "write_ledger"]
            todo = [e for e in events if e not in written]
            if not todo:
                rows = [r for name, r in results if name == "write_ledger"]
                return say("\n".join(f"{r.get('event_id')}: {r.get('verdict')}" for r in rows))
            eid = todo[0]
            if last_name in ("fetch_fda_diff", "write_ledger"):
                return call("lookup_rules", {"event_id": eid})
            if last_name == "lookup_rules":
                if last.get("ticker"):
                    return call("search_korean_news", {"event_id": eid, "name": last.get("name", "")})
                return call("write_ledger", {"event_id": eid, "agent_reason": "오프라인 재생(스크립트 모델): 상장사 연결 없음",
                                             "agent_verdict": "no_target" if last.get("link") != "INVALID_INPUT" else "invalid_input"})
            if last_name == "search_korean_news":
                return call("search_dart", {"event_id": eid})
            return call("write_ledger", {"event_id": eid, "agent_reason": "오프라인 재생(스크립트 모델): 규칙 판정 그대로"})

    return Scripted()
