from unittest import mock

import pytest
from fastapi.testclient import TestClient

from rag_assistant.generation import llm_client
from rag_assistant.generation.llm_client import LLMError, LLMResponse
from rag_assistant.generation.system_prompts import NOT_FOUND_ANSWER
from rag_assistant.main import app
from rag_assistant.services import agent_service
from rag_assistant.storage.vector_store import SearchResult

client = TestClient(app)


def make_result(heading: str, text: str, page: int) -> SearchResult:
    return SearchResult(
        text=text,
        heading=heading,
        page_number=page,
        end_page=page,
        document_id="handbook.pdf",
        score=0.7,
        chunk_id=f"handbook.pdf--{page}",
        parent_id="",
    )


def tool_call(query: str, name: str = "search_documents") -> dict:
    # same shape choose_next_action returns for a tool request
    return {"kind": "tool", "name": name, "args": {"query": query}}


def answer(text: str) -> dict:
    # same shape choose_next_action returns for an answer
    return {"kind": "answer", "text": text}


def run_with(actions: list, search: mock.Mock):
    # fake Gemini decisions, fake search tool; no real model or vector store
    with (
        mock.patch.object(agent_service, "choose_next_action", side_effect=actions),
        mock.patch.dict(agent_service.TOOLS, {"search_documents": search}),
    ):
        return agent_service.run_agent("How many leaves can I take?", 5, "handbook.pdf")


# Agent loop: search on the first step, then return a cited answer on the next step
def test_search_then_cited_answer_returns_source() -> None:
    chunks = [make_result("Leave", "Employees get 20 days of annual leave.", 12)]
    search = mock.Mock(return_value=chunks)  # fake search returns the chunks above
    

    result = run_with(
        [tool_call("annual leave entitlement"), answer("Employees get 20 days [1].")],
        search,
    )

    assert result.found is True
    assert result.answer == "Employees get 20 days [1]."
    assert len(result.sources) == 1
    assert result.sources[0].heading == "Leave"
    assert result.sources[0].page_number == 12
    # search uses the query Gemini chose, not the original question
    search.assert_called_once_with("annual leave entitlement", 5, "handbook.pdf")


def test_answer_before_any_search_is_not_found() -> None:
    search = mock.Mock(return_value=[])

    result = run_with([answer("Employees get 20 days [1].")], search)

    assert result.found is False
    assert result.answer == NOT_FOUND_ANSWER
    assert result.sources == []
    search.assert_not_called()


# an unknown tool returns not found
def test_unknown_tool_is_not_found() -> None:
    search = mock.Mock(return_value=[])

    result = run_with([tool_call("annual leave", name="delete_documents")], search)

    assert result.found is False
    assert result.sources == []
    search.assert_not_called()


# a repeated query lets Gemini try a different query
def test_repeated_query_lets_gemini_try_a_different_query() -> None:
    chunks = [make_result("Leave", "Employees get 20 days of annual leave.", 12)]
    search = mock.Mock(return_value=chunks)
    decisions = [
        tool_call("annual leave entitlement"),
        tool_call("annual leave entitlement"),  # repeated on step 2
        tool_call("leave carry over"),  # different query on step 3
    ]
    final_answer = LLMResponse(found=True, answer="Employees get 20 days [1].", citations=[1])

    with mock.patch.object(agent_service, "choose_next_action", side_effect=decisions) as decide, \
            mock.patch.dict(agent_service.TOOLS, {"search_documents": search}), \
            mock.patch.object(agent_service, "generate_answer", return_value=final_answer):
        result = agent_service.run_agent("How many leaves can I take?", 5, "handbook.pdf")

    assert decide.call_count == 3
    # the decision after the repeat receives the repeated query
    assert decide.call_args_list[2].args[3] == "annual leave entitlement"
    # the new query on step 3 is searched
    assert [call.args[0] for call in search.call_args_list] == ["annual leave entitlement", "leave carry over"]
    assert result.found is True
    assert result.answer == "Employees get 20 days [1]."


# after a repeated query, Gemini can answer from stored passages
def test_repeated_query_then_cited_answer_returns_source() -> None:
    chunks = [make_result("Leave", "Employees get 20 days of annual leave.", 12)]
    search = mock.Mock(return_value=chunks)

    result = run_with(
        [
            tool_call("annual leave entitlement"),
            tool_call("annual leave entitlement"),
            answer("Employees get 20 days [1]."),
        ],
        search,
    )

    assert result.found is True
    assert result.answer == "Employees get 20 days [1]."
    assert result.sources[0].heading == "Leave"
    search.assert_called_once()  # the repeated query is not searched again


# the decision message names the repeated query
def test_decision_message_names_the_repeated_query() -> None:
    reply = mock.Mock()
    reply.candidates = [mock.Mock(content=mock.Mock(parts=[mock.Mock(function_call=None, text="Employees get 20 days [1].")]))]
    client = mock.Mock()
    client.models.generate_content.return_value = reply

    with mock.patch.object(llm_client, "_get_client", return_value=client):
        action = llm_client.choose_next_action(
            "How many leaves can I take?",
            [make_result("Leave", "Employees get 20 days of annual leave.", 12)],
            ["annual leave entitlement"],
            "annual leave entitlement",
        )

    message = client.models.generate_content.call_args.kwargs["contents"]
    assert "The previous request repeated a query already tried: annual leave entitlement." in message
    assert action == {"kind": "answer", "text": "Employees get 20 days [1]."}


# a repeated query on the last step answers from stored passages
def test_repeated_query_on_last_step_answers_from_stored_passages() -> None:
    chunks = [make_result("Leave", "Employees get 20 days of annual leave.", 12)]
    search = mock.Mock(return_value=chunks)
    final_answer = LLMResponse(found=True, answer="Employees get 20 days [1].", citations=[1])

    with mock.patch.object(agent_service, "generate_answer", return_value=final_answer) as fake_answer:
        result = run_with(
            [
                tool_call("annual leave entitlement"),
                tool_call("annual leave entitlement"),
                tool_call("annual leave entitlement"),
            ],
            search,
        )

    assert result.found is True
    assert result.answer == "Employees get 20 days [1]."
    assert result.sources[0].page_number == 12
    search.assert_called_once()
    fake_answer.assert_called_once()


# passages from the first search are still there after the second
def test_second_search_keeps_the_first_passage() -> None:
    entitlement = make_result("Leave", "Employees get 20 days of annual leave.", 12)
    carry_over = make_result("Carry over", "Five days can be carried over.", 14)
    search = mock.Mock(side_effect=[[entitlement], [carry_over]])

    result = run_with(
        [
            tool_call("annual leave entitlement"),
            tool_call("leave carry over"),
            answer("You get 20 days [1] and can carry over five [2]."),
        ],
        search,
    )

    assert result.found is True
    assert [source.page_number for source in result.sources] == [12, 14]


# the same chunk is stored once
def test_merge_skips_a_chunk_already_stored() -> None:
    chunk = make_result("Leave", "Employees get 20 days of annual leave.", 12)

    assert agent_service._merge_passages([chunk], [chunk]) == [chunk]


# two chunks that carry the same parent section are stored once
def test_merge_keeps_one_passage_per_parent_section() -> None:
    first = {**make_result("Leave", "Full leave section.", 12), "parent_id": "leave"}
    second = {**make_result("Leave", "Full leave section.", 13), "parent_id": "leave"}

    # both within one search, and across two searches
    assert agent_service._merge_passages([], [first, second]) == [first]
    assert agent_service._merge_passages([first], [second]) == [first]


# a search error returns not found
def test_tool_failure_is_not_found() -> None:
    search = mock.Mock(side_effect=RuntimeError("search failed"))

    result = run_with([tool_call("annual leave entitlement")], search)

    assert result.found is False
    assert result.answer == NOT_FOUND_ANSWER
    assert result.sources == []


def test_citation_outside_passages_is_not_found() -> None:
    chunks = [make_result("Leave", "Employees get 20 days of annual leave.", 12)]
    search = mock.Mock(return_value=chunks)

    result = run_with(
        [tool_call("annual leave entitlement"), answer("Employees get 20 days [9].")],
        search,
    )

    assert result.found is False
    assert result.sources == []


# a failed decision call raises, so the controller can report it
def test_decision_error_is_raised() -> None:
    search = mock.Mock(return_value=[])

    with pytest.raises(LLMError):
        run_with([LLMError("Gemini returned no next action")], search)

    search.assert_not_called()


# a failed final answer call raises too
def test_step_cap_answer_error_is_raised() -> None:
    chunks = [make_result("Leave", "Employees get 20 days of annual leave.", 12)]
    search = mock.Mock(return_value=chunks)

    with mock.patch.object(agent_service, "generate_answer", side_effect=LLMError("boom")):
        with pytest.raises(LLMError):
            run_with([tool_call("leave one"), tool_call("leave two"), tool_call("leave three")], search)


# a Gemini failure inside the search is raised, not reported as not found
def test_llm_error_inside_search_is_raised() -> None:
    search = mock.Mock(side_effect=LLMError("429 quota"))

    with pytest.raises(LLMError):
        run_with([tool_call("annual leave entitlement")], search)


# POST /answer/agent returns the cited answer
def test_agent_route_returns_cited_answer() -> None:
    chunks = [make_result("Leave", "Employees get 20 days of annual leave.", 12)]
    decisions = [tool_call("annual leave entitlement"), answer("Employees get 20 days [1].")]

    with mock.patch.object(agent_service, "choose_next_action", side_effect=decisions), \
            mock.patch.dict(agent_service.TOOLS, {"search_documents": mock.Mock(return_value=chunks)}):
        response = client.post("/answer/agent", json={"question": "How many leaves can I take?", "k": 5})

    assert response.status_code == 200
    assert response.json()["found"] is True
    assert response.json()["sources"][0]["page_number"] == 12


# POST /answer/agent returns 503 when Gemini fails
def test_agent_route_returns_503_when_llm_fails() -> None:
    with mock.patch.object(agent_service, "choose_next_action", side_effect=LLMError("boom")):
        response = client.post("/answer/agent", json={"question": "How many leaves can I take?", "k": 5})

    assert response.status_code == 503


# at the step limit, answer from stored passages when they answer the question
def test_step_cap_answers_from_stored_passages() -> None:
    chunks = [make_result("Leave", "Employees get 20 days of annual leave.", 12)]
    search = mock.Mock(return_value=chunks)
    final_answer = LLMResponse(found=True, answer="Employees get 20 days [1].", citations=[1])

    with mock.patch.object(agent_service, "generate_answer", return_value=final_answer) as fake_answer:
        result = run_with(
            [tool_call("leave one"), tool_call("leave two"), tool_call("leave three"), tool_call("leave four")],
            search,
        )

    assert result.found is True
    assert result.answer == "Employees get 20 days [1]."
    assert result.sources[0].heading == "Leave"
    assert result.sources[0].page_number == 12
    assert search.call_count == agent_service.MAX_STEPS  # never more searches than the cap
    fake_answer.assert_called_once()


# at the step limit, return not found when the passages do not answer
def test_step_cap_not_found_when_passages_do_not_answer() -> None:
    chunks = [make_result("Leave", "Employees get 20 days of annual leave.", 12)]
    search = mock.Mock(return_value=chunks)
    final_answer = LLMResponse(found=False, answer="", citations=[])

    with mock.patch.object(agent_service, "generate_answer", return_value=final_answer):
        result = run_with(
            [tool_call("leave one"), tool_call("leave two"), tool_call("leave three")],
            search,
        )

    assert result.found is False
    assert result.answer == NOT_FOUND_ANSWER
    assert result.sources == []


# at the step limit, skip the final answer when no passages are stored
def test_step_cap_with_no_passages_skips_final_answer() -> None:
    search = mock.Mock(return_value=[])

    with mock.patch.object(agent_service, "generate_answer") as fake_answer:
        result = run_with(
            [tool_call("leave one"), tool_call("leave two"), tool_call("leave three")],
            search,
        )

    assert result.found is False
    assert result.sources == []
    fake_answer.assert_not_called()
