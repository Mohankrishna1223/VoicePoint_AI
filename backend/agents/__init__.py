"""Register each browser action with exactly one specialist."""
from .interaction import InteractionAgent
from .navigation import NavigationAgent
from .reader import ReadingAgent
from .search import SearchAgent


def build_registry(agents):
    registry = {}
    for agent in agents:
        for action in agent.actions:
            if action in registry:
                raise ValueError(f"Duplicate action registration: {action}")
            registry[action] = agent
    return registry


REGISTRY = build_registry((NavigationAgent(), SearchAgent(), ReadingAgent(), InteractionAgent()))
