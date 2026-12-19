"""Per-request ADK workflow. Only adjacent observations may share a stage."""
import asyncio
from collections.abc import Awaitable, Callable
from functools import partial
from uuid import uuid4

from google.adk.agents import BaseAgent, ParallelAgent, SequentialAgent
from google.adk.agents.invocation_context import InvocationContext
from google.adk.events import Event, EventActions
from google.adk.sessions import InMemorySessionService

OBSERVATIONS = {"list tabs", "read page", "show controls", "answer"}
APP_NAME = "voicepoint"
USER_ID = "local"

_session_service = InMemorySessionService()
_active_session_id: str | None = None


async def get_session():
    """Return the active ADK session, creating one only if none is active."""
    global _active_session_id
    if _active_session_id is not None:
        existing = await _session_service.get_session(
            app_name=APP_NAME, user_id=USER_ID, session_id=_active_session_id
        )
        if existing is not None:
            return existing
    session = await _session_service.create_session(
        app_name=APP_NAME,
        user_id=USER_ID,
        state={"history": [], "last_action": "", "last_value": "", "last_agent": ""},
    )
    _active_session_id = session.id
    return session


def reset_session() -> None:
    """End the current task session so the next input starts a fresh one."""
    global _active_session_id
    _active_session_id = None


class BrowserAgent(BaseAgent):
    execute: Callable[[], Awaitable]
    delay: float
    parallel: bool

    async def _run_async_impl(self, ctx):
        if self.delay:
            await asyncio.sleep(self.delay)
        try:
            result = await self.execute()
        except ValueError as exc:
            if not self.parallel:
                raise
            # Keep successful siblings visible when one observation is unavailable.
            result = {"error": str(exc)}
        yield Event(author=self.name, invocation_id=ctx.invocation_id,
                    actions=EventActions(state_delta={self.name: result}))


async def dispatch(coordinator, routes):
    incomplete = False
    stages = []
    labels = {}
    i = 0
    while i < len(routes):
        end = i + 1
        if routes[i][1].action in OBSERVATIONS:
            while end < len(routes) and routes[end][1].action in OBSERVATIONS:
                end += 1
        parallel = end > i + 1
        previous = routes[i-1][1].action if i else None
        delay = 1.2 if previous in {"open", "search", "locate"} else .35 if i else 0
        workers = []
        for index in range(i, end):
            agent, step = routes[index]
            name = f"{agent.name}_{index+1}"
            labels[name] = (agent.name, step.action, parallel)
            workers.append(BrowserAgent(name=name, delay=delay, parallel=parallel,
                                        execute=partial(agent.run, coordinator, step)))
        stage = ParallelAgent(name=f"Overview_{i}", sub_agents=workers) if parallel else workers[0]
        title = "ADK parallel" if parallel else labels[stage.name][0]
        message = " + ".join(labels[m.name][1] for m in workers)

        async def announce(callback_context, title=title, message=message):
            if incomplete:
                raise ValueError("An observation failed. Remaining steps stopped.")
            await coordinator.report(title, message)

        stage.before_agent_callback = announce
        stages.append(stage)
        i = end

    root = SequentialAgent(name="VoicePoint", sub_agents=stages)
    session = await get_session()
    ctx = InvocationContext(invocation_id=uuid4().hex, agent=root,
                            session=session, session_service=_session_service)
    async for event in root.run_async(ctx):
        if event.author not in labels:
            continue
        agent, action, parallel = labels[event.author]
        result = event.actions.state_delta[event.author]
        incomplete |= isinstance(result, dict) and "error" in result
        history = list(session.state.get("history", []))
        history.append({"agent": agent, "action": action, "error": result.get("error") if isinstance(result, dict) else None})
        state_update = {
            "history": history[-10:],
            "last_agent": agent,
            "last_action": action,
        }
        await _session_service.append_event(
            session,
            Event(author="VoicePoint", invocation_id=ctx.invocation_id,
                  actions=EventActions(state_delta=state_update)),
        )
        yield {"agent": agent, "action": action, "parallel": parallel,
               "items": result if isinstance(result, list) else [],
               "warning": result.get("error") if isinstance(result, dict) else None}

