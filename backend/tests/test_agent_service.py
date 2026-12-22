from unittest import mock

from rag_assistant.generation.llm_client import LLMError, LLMResponse
from rag_assistant.generation.system_prompts import NOT_FOUND_ANSWER
from rag_assistant.services import agent_service
from rag_assistant.storage.vector_store import SearchResult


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
    search = mock.Mock(return_value=chunks) # we mock a search function that returns chunks which we have defined in the above line
    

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


# Test tool failures: Gemini asks for a tool that is not in TOOLS
def test_unknown_tool_is_not_found() -> None:
    search = mock.Mock(return_value=[])

    result = run_with([tool_call("annual leave", name="delete_documents")], search)

    assert result.found is False
    assert result.sources == []
    search.assert_not_called()


# Add termination conditions: a repeated query stops the run
def test_repeated_query_stops_the_run() -> None:
    chunks = [make_result("Leave", "Employees get 20 days of annual leave.", 12)]
    search = mock.Mock(return_value=chunks)

    result = run_with(
        [tool_call("annual leave entitlement"), tool_call("annual leave entitlement")],
        search,
    )

    assert result.found is False
    assert result.sources == []
    search.assert_called_once()  # the repeated query is not searched again


# Test tool failures: the search tool raises an error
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


# Test tool failures: the decision call to Gemini fails
def test_decision_error_is_not_found() -> None:
    search = mock.Mock(return_value=[])

    result = run_with([LLMError("Gemini returned no next action")], search)

    assert result.found is False
    assert result.sources == []
    search.assert_not_called()


# Add termination conditions: at the step cap, answer from stored passages when they are relevant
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


# Add termination conditions: at the step cap, return not found when the passages do not answer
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


# Add termination conditions: at the step cap, skip the final answer when no passages are stored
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
