"""Midnight Mansion on LangGraph, with the practice model: rules, pauses, saved games and streaming."""

import json
from pathlib import Path
import re
import shutil
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage

from mystery import case, llm
from mystery.games import Cases, GameError

ROOT = Path(__file__).resolve().parents[2]
SECRET = "local-integration-test-secret"


class RecordingModel:
    """A practice model that remembers every prompt it was given."""

    def __init__(self, prompts):
        self.prompts = prompts

    def invoke(self, messages):
        self.prompts.append([message.content for message in messages])
        return AIMessage("I remember nothing useful.")


def play_script(cases, owner="p1", suspect="s1", weapon="w1"):
    """A fixed case: two questions, a search, a file search, then a confirmed accusation."""
    game_id = cases.create(owner)["id"]
    for move in [
        {"action": "ask", "suspect": "s2", "question": "Where were you at eleven?"},
        {"action": "search", "room": "r1"},
        {"action": "ask", "suspect": "s1", "question": "What do you know about the clock?"},
        {"action": "files", "question": "study clock"},
        {"action": "accuse", "suspect": suspect, "weapon": weapon},
        {"action": "confirm", "confirm": True},
    ]:
        state = cases.action(owner, game_id, move)
    return game_id, state


class GraphTests(unittest.TestCase):
    def setUp(self):
        self.directory = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.dict("os.environ", {"LLM_PROVIDER": "fake"}))
        llm.reset_models()
        self.addCleanup(llm.reset_models)
        self.cases = self.open_cases()

    def open_cases(self, name="m.sqlite"):
        cases = Cases(str(self.directory / name))
        self.addCleanup(cases.close)
        return cases

    def test_full_game_through_the_graph_is_won(self):
        _, state = play_script(self.cases)
        self.assertEqual(state["status"], "won")
        self.assertEqual(state["questions_used"], 2)
        self.assertEqual(state["history"][-1], {"speaker": "Verdict", "text": "You solved the case."})

    def test_wrong_accusation_is_lost(self):
        _, state = play_script(self.cases, suspect="s2", weapon="w1")
        self.assertEqual(state["status"], "lost")
        with self.assertRaises(GameError) as finished:
            self.cases.action("p1", state["id"], {"action": "search", "room": "r2"})
        self.assertEqual(finished.exception.status, 409)

    def test_accusation_pauses_the_graph_and_withdrawing_keeps_playing(self):
        game_id = self.cases.create("p1")["id"]
        state = self.cases.action("p1", game_id, {"action": "accuse", "suspect": "s1", "weapon": "w1"})
        self.assertEqual((state["status"], state["pending_accusation"]), ("playing", {"suspect": "s1", "weapon": "w1"}))
        snapshot = self.cases.graph.get_state(Cases.config(game_id))
        self.assertEqual(snapshot.next, ("confirm",))
        self.assertEqual(snapshot.tasks[0].interrupts[0].value["question"], "Are you sure?")
        with self.assertRaises(GameError) as blocked:
            self.cases.action("p1", game_id, {"action": "ask", "suspect": "s2", "question": "Hello?"})
        self.assertEqual(blocked.exception.status, 409)
        state = self.cases.action("p1", game_id, {"action": "confirm", "confirm": False})
        self.assertEqual((state["status"], state["pending_accusation"]), ("playing", None))
        self.assertEqual(state["history"][-1]["text"], "You withdraw the accusation.")
        self.assertEqual(self.cases.action("p1", game_id, {"action": "ask", "suspect": "s2", "question": "Hi?"})["questions_used"], 1)

    def test_question_limit_is_code(self):
        game_id = self.cases.create("p1")["id"]
        ask = {"action": "ask", "suspect": "s3", "question": "Again?"}
        for _ in range(case.MAX_QUESTIONS):
            state = self.cases.action("p1", game_id, ask)
        self.assertEqual(state["questions_left"], 0)
        with self.assertRaises(GameError) as limit:
            self.cases.action("p1", game_id, ask)
        self.assertEqual((limit.exception.status, str(limit.exception)), (409, "No questions left."))

    def test_restart_continues_the_same_case(self):
        game_id = self.cases.create("p1")["id"]
        before = self.cases.action("p1", game_id, {"action": "ask", "suspect": "s2", "question": "Where were you?"})
        self.cases.close()
        rebuilt = self.open_cases()
        self.assertEqual(rebuilt.get("p1", game_id)["history"], before["history"])
        after = rebuilt.action("p1", game_id, {"action": "ask", "suspect": "s4", "question": "And you?"})
        self.assertEqual(after["questions_used"], 2)
        self.assertEqual(after["history"][:2], before["history"])
        with self.assertRaises(GameError) as other:
            rebuilt.get("someone-else", game_id)
        self.assertEqual(other.exception.status, 404)

    def test_restart_keeps_a_pending_accusation(self):
        game_id = self.cases.create("p1")["id"]
        self.cases.action("p1", game_id, {"action": "accuse", "suspect": "s1", "weapon": "w1"})
        self.cases.close()
        rebuilt = self.open_cases()
        self.assertEqual(rebuilt.action("p1", game_id, {"action": "confirm", "confirm": True})["status"], "won")

    def test_cases_saved_before_the_graph_are_kept(self):
        path = self.directory / "old.sqlite"
        history = [{"speaker": "You", "text": "Where were you?"}, {"speaker": "Silas Reed", "text": "Counting linens."}]
        with sqlite3.connect(path) as old:
            old.execute("CREATE TABLE cases (id TEXT PRIMARY KEY, owner TEXT NOT NULL, state TEXT NOT NULL)")
            for game_id, pending in (("a" * 32, None), ("b" * 32, {"suspect": "s1", "weapon": "w1"})):
                old.execute("INSERT INTO cases VALUES (?, ?, ?)", (game_id, "p1", json.dumps({
                    "id": game_id, "status": "playing", "questions_used": 1, "clues": [case.ROOMS["r1"]["clues"][0]],
                    "searched": ["r1"], "history": history, "pending_accusation": pending,
                })))
        with patch.object(llm, "get_llm", side_effect=AssertionError("moving old cases must not call the model")):
            cases = self.open_cases("old.sqlite")
        kept = cases.get("p1", "a" * 32)
        self.assertEqual((kept["questions_used"], kept["history"], kept["searched"]), (1, history, ["r1"]))
        self.assertEqual(cases.action("p1", "a" * 32, {"action": "ask", "suspect": "s2", "question": "And then?"})["questions_used"], 2)
        paused = cases.get("p1", "b" * 32)
        self.assertEqual(paused["pending_accusation"], {"suspect": "s1", "weapon": "w1"})
        self.assertEqual(cases.action("p1", "b" * 32, {"action": "confirm", "confirm": True})["status"], "won")
        self.assertEqual(self.open_cases("old.sqlite").get("p1", "a" * 32)["questions_used"], 2)   # moved once only

    def test_swapping_the_solution_changes_no_prompt(self):
        def prompts_with(data_dir):
            prompts = []
            with patch.object(case, "DATA", data_dir), patch.object(llm, "get_llm", return_value=RecordingModel(prompts)):
                _, state = play_script(self.open_cases(f"{data_dir.name}.sqlite"))
            return prompts, state["status"]

        original = self.directory / "original"
        swapped = self.directory / "swapped"
        shutil.copytree(case.DATA, original)
        shutil.copytree(case.DATA, swapped)
        (swapped / "solution.json").write_text(json.dumps({"killer": "s3", "weapon": "w2"}), encoding="utf-8")

        first, first_status = prompts_with(original)
        second, second_status = prompts_with(swapped)
        self.assertEqual((first_status, second_status), ("won", "lost"))   # the swap really changed the verdict
        self.assertEqual(len(first), 4)                                    # two questions, a search, a file search
        self.assertEqual(first, second)                                    # and not one word of any prompt

    def test_only_case_py_opens_the_solution(self):
        readers = []
        for service in ("gateway", "mystery", "kitchen", "quiz", "shared"):
            for path in sorted((ROOT / service).rglob("*.py")):
                if {".venv", "tests"} & set(path.relative_to(ROOT).parts):
                    continue
                if re.search(r"solution\.json|[\"']solution[\"']", path.read_text(encoding="utf-8")):
                    readers.append(path.relative_to(ROOT).as_posix())
        self.assertEqual(readers, ["mystery/case.py"])
        source = (ROOT / "mystery" / "case.py").read_text(encoding="utf-8")
        reader = re.search(r"def (\w+)\([^)]*\):(?:\n(?:    .*|\s*))*?.*solution\.json", source)
        self.assertEqual(reader.group(1), "judge")

    def test_model_timeout_leaves_questions_used_unchanged(self):
        game_id = self.cases.create("p1")["id"]
        self.cases.action("p1", game_id, {"action": "ask", "suspect": "s2", "question": "First?"})
        with patch.object(llm, "get_llm", side_effect=TimeoutError("model timed out")):
            with self.assertRaises(GameError) as failed:
                self.cases.action("p1", game_id, {"action": "ask", "suspect": "s2", "question": "Second?"})
        self.assertEqual(failed.exception.status, 503)
        state = self.cases.get("p1", game_id)
        self.assertEqual((state["questions_used"], len(state["history"])), (1, 2))

    def test_file_search_cites_sources_and_skips_the_model_without_a_match(self):
        game_id = self.cases.create("p1")["id"]
        state = self.cases.action("p1", game_id, {"action": "files", "question": "study clock"})
        self.assertIn("(Sources: police_notes.md)", state["history"][-1]["text"])
        with patch.object(llm, "get_llm", side_effect=AssertionError("the model must not be called")):
            state = self.cases.action("p1", game_id, {"action": "files", "question": "spaceship"})
        self.assertEqual(state["history"][-1]["text"], "No matching passage was found in the case files.")

    def test_search_adds_clues_by_code_even_when_the_model_fails(self):
        game_id = self.cases.create("p1")["id"]
        with patch.object(llm, "get_llm", side_effect=TimeoutError("model timed out")):
            state = self.cases.action("p1", game_id, {"action": "search", "room": "r2"})
        self.assertEqual([clue["id"] for clue in state["clues"]], ["c3", "c4"])
        self.assertEqual(state["history"][-1]["text"], "You searched the Workshop.")


class StreamTests(unittest.TestCase):
    def setUp(self):
        directory = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.dict("os.environ", {
            "LLM_PROVIDER": "fake",
            "INTERNAL_SECRET": SECRET,
            "MYSTERY_DB_PATH": str(directory / "mystery.sqlite"),
        }))
        llm.reset_models()
        self.addCleanup(llm.reset_models)
        from mystery.main import app

        self.client = self.enterContext(TestClient(app))
        self.headers = {"X-Internal-Secret": SECRET, "X-Player-ID": "p1"}
        self.game_id = self.client.post("/games", headers=self.headers).json()["id"]

    def stream(self, body, headers=None):
        events = []
        with self.client.stream("POST", f"/games/{self.game_id}/ask/stream", json=body, headers=headers or self.headers) as response:
            status = response.status_code
            event = None
            for raw in response.iter_lines():
                if raw.startswith("event:"):
                    event = raw.split(":", 1)[1].strip()
                elif raw.startswith("data:") and event:
                    events.append((event, raw[5:].removeprefix(" ")))
        return status, events

    def test_stream_sends_the_reply_in_several_chunks_then_the_case(self):
        status, events = self.stream({"suspect": "s2", "question": "Where were you?"})
        self.assertEqual(status, 200)
        tokens = [data for event, data in events if event == "token"]
        self.assertGreater(len(tokens), 1)
        self.assertEqual(events[-1][0], "done")
        state = json.loads(events[-1][1])
        self.assertEqual(state["questions_used"], 1)
        self.assertEqual("".join(tokens), state["history"][-1]["text"])

    def test_stream_sends_usage_before_the_case(self):
        status, events = self.stream({"suspect": "s2", "question": "Where were you?"})
        names = [event for event, _ in events]
        self.assertEqual(names[-2:], ["usage", "done"])
        self.assertEqual(json.loads(events[-2][1]), {"tokens": 0})   # the practice model reports no usage

    def test_action_reports_tokens_and_stamps_the_run_tag(self):
        class CountingModel:
            def invoke(self, messages):
                return AIMessage("Dust everywhere.", usage_metadata={"input_tokens": 40, "output_tokens": 9, "total_tokens": 49})

        from shared import recorder

        recorder.CALLS.clear()
        llm._models["search_room"] = CountingModel()
        headers = {**self.headers, "X-Run-Tag": "baseline-02", "X-Request-ID": "req_" + "c" * 32}
        response = self.client.post(f"/games/{self.game_id}/action", json={"action": "search", "room": "r1"}, headers=headers)
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.headers["X-Tokens-Used"], "49")
        row = recorder.CALLS[-1]
        self.assertEqual((row["step"], row["player"], row["run"], row["run_tag"], row["input_tokens"]),
                         ("search_room", "p1", 2, "baseline-02", 40))
        # A move that needs no model sends no header.
        again = self.client.post(f"/games/{self.game_id}/action", json={"action": "search", "room": "r1"}, headers=headers)
        self.assertNotIn("X-Tokens-Used", again.headers)

    def test_missing_model_setting_still_leaves_an_error_row(self):
        from shared import recorder

        recorder.CALLS.clear()
        llm.reset_models()
        with patch.dict("os.environ", {"LLM_PROVIDER": "gemini", "LLM_MODEL": "", "LLM_API_KEY": ""}):   # empty = unset
            response = self.client.post(f"/games/{self.game_id}/action", json={"action": "search", "room": "r1"}, headers=self.headers)
        llm.reset_models()
        self.assertEqual(response.status_code, 200)        # the atmosphere is decoration; the search still works
        self.assertEqual([(row["step"], row["outcome"], row["model"]) for row in recorder.CALLS],
                         [("search_room", "error", "unset")])
        self.assertEqual(response.headers["X-Tokens-Used"], "0")

    def test_stream_refuses_bad_moves_before_streaming(self):
        self.assertEqual(self.stream({"suspect": "nobody", "question": "Hi?"})[0], 400)
        self.assertEqual(self.stream({"suspect": "s2", "question": "Hi?"}, {"X-Player-ID": "p1"})[0], 403)
        self.assertEqual(self.stream({"suspect": "s2", "question": "Hi?"}, {**self.headers, "X-Player-ID": "p2"})[0], 404)

    def test_stream_reports_a_model_failure_and_keeps_the_case(self):
        with patch.object(llm, "get_llm", side_effect=TimeoutError("model timed out")):
            status, events = self.stream({"suspect": "s2", "question": "Where were you?"})
        self.assertEqual(status, 200)
        self.assertEqual(events[-1][0], "error")
        self.assertEqual(json.loads(events[-1][1])["detail"], "The suspect stares blankly. Try again.")
        state = self.client.get(f"/games/{self.game_id}", headers=self.headers).json()
        self.assertEqual(state["questions_used"], 0)
