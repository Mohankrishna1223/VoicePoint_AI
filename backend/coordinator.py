"""Plan tasks, validate actions, request confirmation and route to specialists."""
from .workflow import dispatch
from collections import deque
import re
import time

from .agents import REGISTRY
from .config import settings
from .schemas import Step
from .services.autocorrect import autocorrect_command, autocorrect_text
from .services.ollama import Brain
from .skills.sites import SEARCH_URLS, destination

CONTEXT_TTL = 180  # seconds (3 minutes)
CONTEXT_LIMIT = 6
_history: deque[tuple[float, str, list[str]]] = deque(maxlen=CONTEXT_LIMIT)


def _recent_context() -> str:
    cutoff = time.monotonic() - CONTEXT_TTL
    while _history and _history[0][0] < cutoff:
        _history.popleft()
    if not _history:
        return ""
    lines = [f"- User: {text!r} => {', '.join(actions)}" for _, text, actions in _history]
    return "Recent conversation context:\n" + "\n".join(lines) + "\n\n"


def _record_context(text: str, steps: list[Step]) -> None:
    actions = [f"{s.action} {s.value}".strip() for s in steps]
    _history.append((time.monotonic(), text, actions))


class Coordinator:
    planned = ("open", "search", "switch", "list tabs", "new tab", "next tab", "previous tab",
               "close", "close tab", "close all tabs", "reopen tab", "back", "forward", "reload", "scroll down",
               "scroll up", "scroll to top", "scroll to bottom", "show controls", "answer",
               "find text", "locate", "type", "enter", "unsupported")
    needs_value = {"open", "switch", "close", "type", "search", "locate", "find text", "label", "choose"}

    def __init__(self, request, control, report, confirm, brain=None):
        self.request, self.control = request, control
        self.report, self.confirm = report, confirm
        self.brain = brain or Brain()
        self.provider = None

    async def plan(self, text=None):
        text = (self.request.text if text is None else text).strip()
        # Current-page questions need evidence, not a model-invented destination.
        tab = re.search(r"\b(?:my|the|to)\s+([\w.-]+(?: [\w.-]+)?) tab\b", text, re.I)
        reading = re.search(r"\b(summari[sz]e|summary|explain|tell me what|what does|what is on)\b", text, re.I)
        if reading and tab and tab[1].lower() not in {"current", "active", "this", "new"}:
            question = re.split(r"\b(?:and|then)\b", text, flags=re.I)[-1].strip()
            return [Step(action="switch", value=tab[1]), Step(action="answer", value=question)]
        if reading and not re.search(r"\b(open|visit|search|switch|go to|look up)\b", text, re.I):
            return [Step(action="answer", value=text)]
        await self.report("Planner", "Planning with " + settings.model)
        schema = {"type": "object", "properties": {"steps": {"type": "array",
                  "minItems": 1, "maxItems": 5, "items": {"type": "object",
                  "properties": {"action": {"type": "string", "enum": list(self.planned)},
                                 "value": {"type": "string"}},
                  "required": ["action", "value"]}}}, "required": ["steps"]}
        data = await self.brain.ask(
            "You plan Chrome browser commands. Return only the minimum ordered steps explicitly "
            "requested. Use empty value for actions without arguments. open takes a website name "
            "or bare domain, search takes a query, switch takes an existing tab title or number, "
            "close takes a tab title or number, close tab means the current tab. answer takes "
            "a question or summary request about the visible page. locate clicks a visible control "
            "by description. type takes exact text. Never add submit or enter unless requested. "
            "Never invent a URL or destination. Use answer for questions about this page without opening any site. "
            "If unclear, unrelated to Chrome or unsupported, use unsupported. "
            "Use recent conversation context to resolve references like 'it', 'that', 'there', or 'that tab'. Examples: "
            "Bring up my GitHub tab and tell me what it says => switch GitHub, answer summarize. "
            "Look up recipes for rice => search recipes for rice. "
            "What does this article say? => answer summarize this article.",
            _recent_context() + "Current request: " + text, schema)
        if not isinstance(data, dict) or not isinstance(data.get("steps"), list) or not 1 <= len(data["steps"]) <= 5:
            raise ValueError("No clear Chrome actions. Please rephrase.")
        steps = [Step.model_validate(s) for s in data["steps"]]
        for step in steps:
            if step.action == "open":
                step.value = re.sub(r"^https?://", "", step.value, flags=re.I).rstrip("/")
        if any(s.action not in self.planned or s.action == "unsupported" for s in steps):
            raise ValueError("I couldn't map that request to Chrome. Please rephrase.")
        return steps

    async def run(self):
        inferred = not self.request.steps
        text = self.request.text.strip()
        if (inferred and re.match(
                r"^(?:who|why|when|where|what|how|explain|tell me|describe|can you explain|"
                r"could you explain|can you tell me)\b", text, re.I)
                and not re.search(r"\b(?:tabs?|this page|current page|this site|on screen|"
                                  r"this article|this website|my screen|this video|selected text)\b", text, re.I)):
            await self.report("Jarvis", "Thinking…")
            answer = await self.brain.ask(
                "You are Jarvis, a friendly voice assistant. Answer conversationally in one "
                "or two short sentences suitable for speaking aloud. Use plain text. You "
                "cannot see the screen, browse, or perform actions in this conversation.",
                text,
            )
            yield {"agent": "Jarvis", "action": "answer", "parallel": False,
                   "items": [answer], "warning": None}
            return
        corrected_text, corrected_steps = autocorrect_command(self.request.text)
        if corrected_text and corrected_text.lower() != self.request.text.strip().lower():
            await self.report("Autocorrect", f"“{self.request.text}” → “{corrected_text}”")
        if corrected_steps and corrected_steps[0].action == "site home":
            # Older portals send "home page" as a label or a domain.
            steps = corrected_steps
        else:
            steps = self.request.steps or corrected_steps or await self.plan(corrected_text)
        source_text = corrected_text or self.request.text
        # An "open YouTube, then search" plan should stay on YouTube.
        if len(steps) >= 2 and steps[0].action == "open" and steps[1].action == "search":
            host = destination(steps[0].value).removeprefix("https://").removeprefix("www.").rstrip("/")
            provider = next((p for p in SEARCH_URLS if destination(p) == "https://"+host+"/"), None)
            if provider and provider in source_text.lower().replace(" ", ""):
                self.provider = provider
                steps = steps[1:]
        routes = []
        for step in steps:
            agent = REGISTRY.get(step.action)
            if not agent or (step.action in self.needs_value and not step.value.strip()):
                raise ValueError("Missing or unsupported browser action. Please rephrase.")
            if step.action == "open":
                step.value = autocorrect_text(step.value)
                destination(step.value)
            if step.action in {"switch", "close"}:
                step.value = autocorrect_text(step.value)
            if step.action in {"scroll up", "scroll down"}:
                step.value = ""
            routes.append((agent, step))
        if inferred:
            # Do not let an interpretation silently close, type, submit or visit an invented site.
            def literal(value):
                return re.sub(r"[^a-z0-9]", "", value.lower())
            if any(s.action in {"close", "close tab", "close all tabs", "type", "enter"} or
                   (s.action in {"open", "search"} and literal(s.value) not in literal(source_text))
                   for s in steps):
                if len(steps) == 1 and steps[0].action == "close all tabs":
                    await self.confirm("Close all tabs in this Chrome window except VoicePoint?")
                else:
                    await self.confirm("Then ".join(f"{s.action} {s.value}. " for s in steps))
        async for result in dispatch(self, routes):
            yield result
        _record_context(source_text, [step for _, step in routes])
