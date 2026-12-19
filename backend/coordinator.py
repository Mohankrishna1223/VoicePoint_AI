"""Plan tasks, validate actions, request confirmation and route to specialists."""
from .workflow import dispatch
import re

from .agents import REGISTRY
from .config import settings
from .schemas import Step
from .services.ollama import Brain
from .skills.sites import SEARCH_URLS, destination


class Coordinator:
    planned = ("open", "search", "switch", "list tabs", "new tab", "next tab", "previous tab",
               "close", "close tab", "reopen tab", "back", "forward", "reload", "scroll down",
               "scroll up", "scroll to top", "scroll to bottom", "show controls", "answer",
               "find text", "locate", "type", "enter", "unsupported")
    needs_value = {"open", "switch", "close", "type", "search", "locate", "find text", "label", "choose"}

    def __init__(self, request, control, report, confirm, brain=None):
        self.request, self.control = request, control
        self.report, self.confirm = report, confirm
        self.brain = brain or Brain()
        self.provider = None

    async def plan(self):
        text = self.request.text.strip()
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
            "If unclear, unrelated to Chrome or unsupported, use unsupported. Examples: "
            "Bring up my GitHub tab and tell me what it says => switch GitHub, answer summarize. "
            "Look up recipes for rice => search recipes for rice. "
            "What does this article say? => answer summarize this article.",
            self.request.text, schema)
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
        steps = self.request.steps or await self.plan()
        # An "open YouTube, then search" plan should stay on YouTube.
        if len(steps) >= 2 and steps[0].action == "open" and steps[1].action == "search":
            host = destination(steps[0].value).removeprefix("https://").removeprefix("www.").rstrip("/")
            provider = next((p for p in SEARCH_URLS if destination(p) == "https://"+host+"/"), None)
            if provider and provider in self.request.text.lower().replace(" ", ""):
                self.provider = provider
                steps = steps[1:]
        routes = []
        for step in steps:
            agent = REGISTRY.get(step.action)
            if not agent or (step.action in self.needs_value and not step.value.strip()):
                raise ValueError("Missing or unsupported browser action. Please rephrase.")
            if step.action == "open":
                destination(step.value)
            if step.action in {"scroll up", "scroll down"}:
                step.value = ""
            routes.append((agent, step))
        if inferred:
            # Do not let an interpretation silently close, type, submit or visit an invented site.
            def literal(value):
                return re.sub(r"[^a-z0-9]", "", value.lower())
            if any(s.action in {"close", "close tab", "type", "enter"} or
                   (s.action in {"open", "search"} and literal(s.value) not in literal(self.request.text))
                   for s in steps):
                await self.confirm("Then ".join(f"{s.action} {s.value}. " for s in steps))
        async for result in dispatch(self, routes):
            yield result
