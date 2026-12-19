import unittest
from unittest.mock import AsyncMock

from backend.agents import REGISTRY, build_registry
from backend.coordinator import Coordinator
from backend.schemas import Step, Task
from backend.skills.sites import destination
from backend.skills.tabs import match_tab
from backend.api.routes import local


class Orchestration(unittest.IsolatedAsyncioTestCase):
    async def test_site_search(self):
        control = AsyncMock(return_value=[])
        task = Task(text="open YouTube then search for jazz", steps=[
            Step(action="open", value="YouTube"), Step(action="search", value="jazz")])
        events = [event async for event in Coordinator(task, control, AsyncMock(), AsyncMock()).run()]
        control.assert_awaited_once_with("search:youtube", "jazz")
        self.assertEqual(events[0]["agent"], "Search")

    async def test_plan_and_read(self):
        calls = []
        async def control(action, value):
            calls.append(action)
            return ["Fixture text"] if action == "read page" else []
        brain = AsyncMock()
        brain.ask.side_effect = [
            {"steps": [{"action": "switch", "value": "Docs"}, {"action": "answer", "value": "topic"}]},
            "A short summary."
        ]
        agent = Coordinator(Task(text="Check my documents and tell me the topic"),
                            control, AsyncMock(), AsyncMock(), brain)
        events = [event async for event in agent.run()]
        self.assertEqual(calls, ["switch", "read page"])
        self.assertEqual(events[-1]["items"], ["A short summary."])
        self.assertEqual([e["agent"] for e in events], ["Navigation", "Reader"])

    async def test_reject_before_acting(self):
        control = AsyncMock()
        agent = Coordinator(Task(text="invalid", steps=[Step(action="new tab"), Step(action="shell")]),
                            control, AsyncMock(), AsyncMock())
        with self.assertRaises(ValueError):
            async for _ in agent.run():
                pass
        control.assert_not_awaited()

    async def test_cancel_inferred_action(self):
        brain = AsyncMock()
        brain.ask.return_value = {"steps": [{"action": "close tab", "value": ""}]}
        control = AsyncMock()
        confirm = AsyncMock(side_effect=ValueError("cancelled"))
        agent = Coordinator(Task(text="dismiss this"), control, AsyncMock(), confirm, brain)
        with self.assertRaisesRegex(ValueError, "cancelled"):
            async for _ in agent.run():
                pass
        confirm.assert_awaited_once()
        control.assert_not_awaited()


class Controls(unittest.TestCase):
    def test_sites(self):
        self.assertEqual(destination("example dot co dot in"), "https://example.co.in/")
        self.assertEqual(destination("You Tube"), "https://youtube.com/")
        with self.assertRaises(ValueError):
            destination("javascript:alert(1)")

    def test_tabs(self):
        self.assertEqual(match_tab(["Docs", "GitHub"], "git hub"), 1)
        self.assertEqual(match_tab(["Docs", "GitHub"], "one"), 0)
        with self.assertRaises(ValueError):
            match_tab(["Mail A", "Mail B"], "mail")
        with self.assertRaises(ValueError):
            match_tab(["Docs"], "two")

    def test_origin(self):
        self.assertFalse(local({"host": "localhost:8000", "origin": "https://example.org"}))

    def test_planner_actions_registered(self):
        self.assertLessEqual(set(Coordinator.planned) - {"unsupported"}, REGISTRY.keys())
        with self.assertRaises(ValueError):
            build_registry([REGISTRY["open"], REGISTRY["open"]])

class ParallelWorkflow(unittest.IsolatedAsyncioTestCase):
    async def test_reads_overlap_then_write(self):
        import asyncio
        barrier = asyncio.Barrier(3)
        completed = set()
        reads = {"list tabs", "show controls", "read page"}

        async def control(action, value):
            if action in reads:
                await asyncio.wait_for(barrier.wait(), 3)
                completed.add(action)
                return [action]
            self.assertEqual(completed, reads)

        task = Task(text="overview then scroll", steps=[
            Step(action=a) for a in [*sorted(reads), "scroll down"]])
        events = [e async for e in Coordinator(task, control, AsyncMock(), AsyncMock()).run()]
        self.assertEqual({e["action"] for e in events if e["parallel"]}, reads)
        self.assertEqual(events[-1]["action"], "scroll down")
        self.assertFalse(events[-1]["parallel"])

    async def test_partial_failure_blocks_later_input(self):
        async def control(action, value):
            if action == "read page":
                raise ValueError("No page")
            self.assertEqual(action, "list tabs")
            return ["Docs"]

        task = Task(text="overview then click", steps=[
            Step(action=a) for a in ["read page", "list tabs", "click"]])
        results = {}
        with self.assertRaisesRegex(ValueError, "Remaining steps stopped"):
            async for event in Coordinator(task, control, AsyncMock(), AsyncMock()).run():
                results[event["action"]] = event
        self.assertEqual(results["read page"]["warning"], "No page")
        self.assertEqual(results["list tabs"]["items"], ["Docs"])

class LauncherSocket(unittest.TestCase):
    def test_parallel_results_over_websocket(self):
        from threading import Barrier
        from unittest.mock import patch
        from fastapi.testclient import TestClient
        from backend.app import app

        barrier = Barrier(3)
        actions = ["list tabs", "show controls", "read page"]

        def simulate(action, value):
            barrier.wait(timeout=4)
            return [action]

        with patch("backend.api.routes.perform", side_effect=simulate):
            with TestClient(app, base_url="http://localhost") as client:
                with client.websocket_connect("ws://localhost/ws/task",
                                              headers={"origin": "http://localhost"}) as ws:
                    ws.send_json({"text": "workspace overview",
                                  "steps": [{"action": a} for a in actions]})
                    self.assertEqual(ws.receive_json()["agent"], "ADK parallel")
                    events = [ws.receive_json() for _ in actions]
                    self.assertEqual({e["items"][0] for e in events}, set(actions))
                    self.assertEqual(ws.receive_json(), {"done": True})
