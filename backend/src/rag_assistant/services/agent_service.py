from rag_assistant.generation.llm_client import LLMError, choose_next_action, generate_answer
from rag_assistant.generation.prompt_builder import build_prompt
from rag_assistant.generation.system_prompts import NOT_FOUND_ANSWER
from rag_assistant.models.agent_state import MAX_STEPS, AgentState
from rag_assistant.schemas.ask_schema import AskResponse, Source
from rag_assistant.services.ask_service import _citations_from_answer, _enrich_with_parent_text
from rag_assistant.services.search_documents_service import search_documents

TOOLS={
    "search_documents":search_documents
}

def _not_found(question: str) -> AskResponse:
    return AskResponse(question=question, answer=NOT_FOUND_ANSWER, found=False, sources=[])

def _answer_from_results(question: str, text: str, chunks: list) -> AskResponse:
    # an answer counts only when it cites a passage we retrieved
    citations = _citations_from_answer(text, len(chunks))
    if not chunks or not citations:
        return _not_found(question)
    sources = [
        Source(
            heading=chunks[n - 1]["heading"],
            page_number=chunks[n - 1]["page_number"],
            end_page=chunks[n - 1]["end_page"],
            document_id=chunks[n - 1]["document_id"],
        )
        for n in citations
    ]
    return AskResponse(question=question, answer=text, found=True, sources=sources)

# The agent keeps state and can search again after it sees the result
def run_agent(user_query:str, k:int, document_id:str | None)->AskResponse:
    # starting state for this run
    state: AgentState={
        "user_query":user_query,
        "step_count":0,
        "tried_queries":[],
        "last_results":[],
        "repeated_query":""
    }

    # repeat the decision and the tool call for at most MAX_STEPS
    while state["step_count"]<MAX_STEPS:
        state["step_count"]+=1
        # ask Gemini for the next action, using the stored state
        try:
            action = choose_next_action(
                state["user_query"],
                state["last_results"],
                state["tried_queries"],
                state["repeated_query"],
            )
        # stop if the decision call fails
        except LLMError:
            return _not_found(user_query)

        # return the answer only if it cites a stored passage
        if action["kind"] == "answer":
            return _answer_from_results(user_query, action["text"], state["last_results"])

        name = action["name"]
        # stop if Gemini names a tool that is not allowed
        if name not in TOOLS:
            return _not_found(user_query)

        # query chosen by Gemini, e.g. "annual leave entitlement"
        query = action["args"]["query"].strip()
        # skip a repeated search and ask Gemini again while steps remain
        if query in state["tried_queries"]:
            state["repeated_query"] = query
            continue

        # run the tool that Gemini named
        try:
            results = TOOLS[name](query, k, document_id)
        # stop if the tool fails
        except Exception:
            return _not_found(user_query)

        # save the query and the latest passages for the next decision
        state["tried_queries"].append(query)
        state["last_results"] = _enrich_with_parent_text(results)
        state["repeated_query"] = ""  # clear the repeat note after a new search

    # step limit reached: answer from the stored passages if they answer the question
    if not state["last_results"]:
        return _not_found(user_query)
    
    system_prompt, user_prompt = build_prompt(user_query, state["last_results"])
    try:
        llm_response = generate_answer(system_prompt, user_prompt)
    # stop if the final answer call fails
    except LLMError:
        return _not_found(user_query)

    # stop if the final answer says not found
    if not llm_response.found:
        return _not_found(user_query)

    chunks = state["last_results"]
    valid_citations: list[int] = []
    for citation in llm_response.citations:
        if 1 <= citation <= len(chunks) and citation not in valid_citations:
            valid_citations.append(citation)
    # stop if the final answer has no valid citation
    if not valid_citations:
        return _not_found(user_query)

    sources = [
        Source(
            heading=chunks[n - 1]["heading"],
            page_number=chunks[n - 1]["page_number"],
            end_page=chunks[n - 1]["end_page"],
            document_id=chunks[n - 1]["document_id"],
        )
        for n in valid_citations
    ]
    return AskResponse(question=user_query, answer=llm_response.answer, found=True, sources=sources)
