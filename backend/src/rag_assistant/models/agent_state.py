from typing import TypedDict

from rag_assistant.storage.vector_store import SearchResult

# most steps one agent run can take
MAX_STEPS=3

# what one run_agent call remembers between steps
class AgentState(TypedDict):
    user_query:str
    step_count:int
    tried_queries:list[str]
    last_results:list[SearchResult]
    repeated_query:str  # query Gemini asked for again, or ""