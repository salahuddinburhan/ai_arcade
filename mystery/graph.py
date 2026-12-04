"""Midnight Mansion as a LangGraph graph.

A router sends each player action to its own node. Every node updates one shared, typed state, and a
checkpointer saves that state after every step, one thread per case. An accusation pauses the graph
to ask "Are you sure?" before code judges it. The model only writes words: who is guilty, the question
limit and whether an accusation is right are all decided here, in code.
"""

import operator
from typing import Annotated, Any, TypedDict

from langchain_core.messages import HumanMessage
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt

from mystery import case
from mystery.llm import call_model
from mystery.prompts import files_prompt, room_prompt, suspect_prompt

NO_MATCH = "No matching passage was found in the case files."


class GameState(TypedDict, total=False):
    turn: dict[str, Any]                      # the player's current action, already checked by code
    history: Annotated[list[dict], operator.add]
    clues: list[dict]
    searched: list[str]
    questions_used: int
    tokens_used: int
    status: str                               # playing, awaiting_confirm, judging, won or lost
    pending_accusation: dict | None


def line(speaker, text):
    return [{"speaker": speaker, "text": text}]


def interrogate(state: GameState):
    turn = state["turn"]
    suspect = case.SUSPECTS[turn["suspect"]]
    dialogue = [f"{item['speaker']}: {item['text']}" for item in state["history"][-4:]]
    found = [clue["id"] for clue in state["clues"]]
    prompt = suspect_prompt(turn["suspect"], turn["question"], found, dialogue)
    reply, tokens = call_model("interrogate", [HumanMessage(prompt)])
    return {
        "history": line("You", turn["question"]) + line(suspect["name"], reply),
        "questions_used": state["questions_used"] + 1,
        "tokens_used": state["tokens_used"] + tokens,
    }


def search_room(state: GameState):
    room = case.ROOMS[state["turn"]["room"]]
    try:
        atmosphere, tokens = call_model("search_room", [HumanMessage(room_prompt(room["name"]))])
    except Exception:
        # The atmosphere line is decoration. The clues come from code, so a failed call changes nothing.
        atmosphere, tokens = "", 0
    note = f"You searched the {room['name']}." + (f" {atmosphere}" if atmosphere else "")
    return {
        "searched": state["searched"] + [room["id"]],
        "clues": state["clues"] + room["clues"],
        "history": line("Case notes", note),
        "tokens_used": state["tokens_used"] + tokens,
    }


def consult_files(state: GameState):
    question = state["turn"]["question"]
    passages = case.search_case_files(question)
    if not passages:
        return {"history": line("Case files", NO_MATCH)}
    answer, tokens = call_model("consult_files", [HumanMessage(files_prompt(question, passages))])
    sources = ", ".join(dict.fromkeys(item["source"] for item in passages))
    return {
        "history": line("Case files", f"{answer} (Sources: {sources})"),
        "tokens_used": state["tokens_used"] + tokens,
    }


def accuse(state: GameState):
    turn = state["turn"]
    return {
        "pending_accusation": {"suspect": turn["suspect"], "weapon": turn["weapon"]},
        "status": "awaiting_confirm",
    }


def confirm(state: GameState):
    # This node runs again from the top when the graph resumes, so it does nothing before interrupt().
    sure = interrupt({"question": "Are you sure?", "accusation": state["pending_accusation"]})
    if sure:
        return {"status": "judging"}
    return {
        "status": "playing",
        "pending_accusation": None,
        "history": line("Case notes", "You withdraw the accusation."),
    }


def judge(state: GameState):
    pending = state["pending_accusation"]
    won = case.judge(pending["suspect"], pending["weapon"])
    return {
        "status": "won" if won else "lost",
        "pending_accusation": None,
        "history": line("Verdict", "You solved the case." if won else "The accusation was incorrect."),
    }


ROUTES = {"ask": "interrogate", "search": "search_room", "files": "consult_files", "accuse": "accuse", "open": END}


def route(state: GameState):
    return ROUTES[state["turn"]["action"]]


def after_confirm(state: GameState):
    return "judge" if state["status"] == "judging" else END


def build_graph(checkpointer):
    graph = StateGraph(GameState)
    for name, node in [
        ("interrogate", interrogate),
        ("search_room", search_room),
        ("consult_files", consult_files),
        ("accuse", accuse),
        ("confirm", confirm),
        ("judge", judge),
    ]:
        graph.add_node(name, node)
    graph.add_conditional_edges(START, route, list(set(ROUTES.values())))
    for name in ("interrogate", "search_room", "consult_files"):
        graph.add_edge(name, END)
    graph.add_edge("accuse", "confirm")
    graph.add_conditional_edges("confirm", after_confirm, ["judge", END])
    graph.add_edge("judge", END)
    return graph.compile(checkpointer=checkpointer)
