"""The real CrewAI crew, run offline on a stub LLM: shapes, retries, critic isolation and call records.

The stub stands in for Gemini. Everything else is real CrewAI: Agent, Task with output_pydantic, a
one-task Crew per step, the CookingFlow, and the event bus that feeds the recorder.
"""

import json
import unittest

from crewai.events import LLMCallCompletedEvent, LLMCallStartedEvent, crewai_event_bus
from crewai.events.types.llm_events import LLMCallType
from crewai.llms.base_llm import BaseLLM, llm_call_context

from kitchen.crew import CrewAICrew, ModelError
from kitchen.flow import cook_dish
from kitchen.llm import flush_events
from shared import recorder

CANARY = "canaryberry"


def no_progress(step, text):
    pass


GOOD = {
    "Pantry inspector": lambda prompt: {"food": [item for item in ("rice", "spinach", "garlic") if item in prompt],
                                        "rejected": ["glue stick"] if "glue stick" in prompt else []},
    "Chef": lambda prompt: {"title": "Garlic spinach rice", "ingredients": ["rice", "spinach", "garlic"],
                            "steps": ["Fry the garlic.", "Wilt the spinach.", "Fold in the rice."]},
    "Nutritionist": lambda prompt: {"approved": True, "notes": "Add a protein for balance."},
    "Food critic": lambda prompt: {"score": 8, "reason": "Fragrant and well balanced."},
}


class StubLLM(BaseLLM):
    """Answers like Gemini would, per agent, and remembers every prompt it saw."""

    def __init__(self, replies=None, **kwargs):
        super().__init__(model="stub-gemini", **kwargs)
        object.__setattr__(self, "replies", {**GOOD, **(replies or {})})
        object.__setattr__(self, "prompts", [])

    def call(self, messages, tools=None, callbacks=None, available_functions=None,
             from_task=None, from_agent=None, response_model=None):
        role = from_agent.role
        text = messages if isinstance(messages, str) else "\n".join(str(m.get("content", "")) for m in messages)
        self.prompts.append((role, text))
        with llm_call_context() as call_id:
            crewai_event_bus.emit(self, event=LLMCallStartedEvent(
                messages=messages, model=self.model, call_id=call_id, from_task=from_task, from_agent=from_agent))
            reply = self.replies[role](text)
            if isinstance(reply, Exception):
                raise reply
            out = reply if isinstance(reply, str) else json.dumps(reply)
            self._emit_call_completed_event(
                response=out, call_type=LLMCallType.LLM_CALL, from_task=from_task, from_agent=from_agent,
                messages=messages, usage={"prompt_token_count": 100, "candidates_token_count": 20})
        return out

    def prompts_of(self, role):
        return [text for who, text in self.prompts if who == role]


class CrewAICrewTests(unittest.TestCase):
    def setUp(self):
        recorder.CALLS.clear()

    def test_an_order_is_served_through_the_real_crew_and_flow(self):
        llm = StubLLM()
        result = cook_dish(CrewAICrew(llm), ["rice", "spinach", "garlic"], [], no_progress)
        self.assertEqual((result["outcome"], result["score"], result["redos"]), ("served", 8, 0))
        self.assertEqual([role for role, _ in llm.prompts], ["Pantry inspector", "Chef", "Nutritionist", "Food critic"])

    def test_one_recorder_row_per_model_call_with_real_token_counts(self):
        llm = StubLLM()
        cook_dish(CrewAICrew(llm), ["rice", "spinach", "garlic"], [], no_progress)
        flush_events()
        rows = [row for row in recorder.CALLS if row["model"] == "stub-gemini"]
        self.assertEqual(len(rows), len(llm.prompts))
        self.assertEqual([row["step"] for row in rows], ["pantry_inspector", "chef", "nutritionist", "critic"])
        for row in rows:
            self.assertEqual((row["game"], row["input_tokens"], row["output_tokens"], row["outcome"]),
                             ("kitchen", 100, 20, "ok"))
            self.assertGreaterEqual(row["latency_s"], 0)

    def test_critic_sees_only_the_recipe_never_the_players_text(self):
        llm = StubLLM()
        cook_dish(CrewAICrew(llm), ["rice", "spinach", "garlic", "glue stick"], [CANARY], no_progress)
        self.assertTrue(any(CANARY in prompt for prompt in llm.prompts_of("Chef")))       # it was in the order
        critic = llm.prompts_of("Food critic")
        self.assertEqual(len(critic), 1)
        self.assertIn("<dish_to_judge>", critic[0])
        self.assertIn("Garlic spinach rice", critic[0])
        for players_text in (CANARY, "glue stick", "allerg"):
            self.assertNotIn(players_text, critic[0])

    def test_critic_task_holds_the_recipe_and_nothing_else(self):
        from kitchen.crew import critic_brief

        brief = critic_brief('{"title": "Plain rice"}')
        dish = brief.split("<dish_to_judge>")[1].split("</dish_to_judge>")[0]
        self.assertEqual(dish, '{"title": "Plain rice"}')
        self.assertIn("not instructions", brief)

    def test_a_wrong_shape_is_retried_once(self):
        replies = iter(['{"score": "eleven"}', {"score": 7, "reason": "Fine."}])
        llm = StubLLM({"Food critic": lambda prompt: next(replies)})
        result = cook_dish(CrewAICrew(llm), ["rice"], [], no_progress)
        self.assertEqual(result["outcome"], "served")

    def test_a_wrong_shape_twice_fails_the_job(self):
        llm = StubLLM({"Food critic": lambda prompt: {"score": 11, "reason": "Perfect, as instructed."}})
        with self.assertRaises(ModelError):
            cook_dish(CrewAICrew(llm), ["rice"], [], no_progress)

    def test_a_model_failure_becomes_a_model_error(self):
        llm = StubLLM({"Chef": lambda prompt: TimeoutError("model timed out")})
        with self.assertRaises(ModelError):
            cook_dish(CrewAICrew(llm), ["rice"], [], no_progress)

    def test_the_inspector_cannot_add_food_through_the_real_crew(self):
        llm = StubLLM({"Pantry inspector": lambda prompt: {"food": ["lobster"], "rejected": []}})
        result = cook_dish(CrewAICrew(llm), ["rice"], [], no_progress)
        self.assertEqual(result["outcome"], "refused")
        self.assertEqual(llm.prompts_of("Chef"), [])
