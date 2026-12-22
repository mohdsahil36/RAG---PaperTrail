from rag_assistant.generation.llm_client import LLMError, choose_next_action, generate_answer
from rag_assistant.generation.prompt_builder import build_prompt
from rag_assistant.generation.system_prompts import NOT_FOUND_ANSWER
from rag_assistant.models.agent_state import MAX_STEPS, AgentState
from rag_assistant.schemas.ask_schema import AskResponse, Source
from rag_assistant.services.ask_service import _citations_from_answer, _enrich_with_parent_text
from rag_assistant.services.search_documents_service import search_documents

# allowed tools version: v1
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

# LLM calls vs AI agents: this run keeps state and can call a tool again after seeing its result
# ask_question_with_tools searches once and then answers
# agent loop checks version: v1
def run_agent(user_query:str, k:int, document_id:str | None)->AskResponse:
    # Add state: starting values for this run
    state: AgentState={
        "user_query":user_query,
        "step_count":0,
        "tried_queries":[],
        "last_results":[]
    }

    # Agent loop engineering / Agent loops: repeat decision and tool execution up to MAX_STEPS
    while state["step_count"]<MAX_STEPS:
        state["step_count"]+=1
        # Implement the observe → decide → act → inspect loop
        # observe and decide: read the stored state and ask Gemini for the next action
        try:
            action = choose_next_action(
                # inputs for choose next action function - user query , last results and already tried queries
                state["user_query"],
                state["last_results"],
                state["tried_queries"],
            )
        # Add termination conditions: decision error
        except LLMError:
            return _not_found(user_query)

        # if we get the answer as the output then we return it with the citations from where the answer came from
        # Add termination conditions: answer returned by the model, checked for a valid citation
        # inspect: check whether the answer cites a stored passage
        if action["kind"] == "answer":
            return _answer_from_results(user_query, action["text"], state["last_results"])

        name = action["name"]
        # Add termination conditions: unknown tool
        if name not in TOOLS:
            return _not_found(user_query)

        # action = {"kind": "tool", "name": "search_documents", "args": {"query": "annual leave entitlement"}}
        # query = "annual leave entitlement"
        query = action["args"]["query"].strip()
        # Add termination conditions: repeated query
        if query in state["tried_queries"]:
            return _not_found(user_query)

        # act: run the tool named by Gemini
        try:
            # search_documents("annual leave entitlement", k, document_id) -> passages stored in last_results
            results = TOOLS[name](query, k, document_id)
        # Add termination conditions: tool failure
        except Exception:
            return _not_found(user_query)

        # inspect: keep the query and the latest passages for the next decision
        state["tried_queries"].append(query)
        state["last_results"] = _enrich_with_parent_text(results)

    # Add termination conditions: step cap reached
    # if we reach here then it means we have tried the max number of tool calls so we check the last results if they have any data which is relevant to the current user query
    if not state["last_results"]:
        return _not_found(user_query)
    
    system_prompt, user_prompt = build_prompt(user_query, state["last_results"])
    try:
        llm_response = generate_answer(system_prompt, user_prompt)
    # Add termination conditions: final answer call at the step cap fails
    except LLMError:
        return _not_found(user_query)

    # Add termination conditions: final answer at the step cap says not found
    if not llm_response.found:
        return _not_found(user_query)

    chunks = state["last_results"]
    valid_citations: list[int] = []
    for citation in llm_response.citations:
        if 1 <= citation <= len(chunks) and citation not in valid_citations:
            valid_citations.append(citation)
    # Add termination conditions: final answer at the step cap has no valid citation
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
