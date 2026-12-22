from typing import TypedDict

from rag_assistant.storage.vector_store import SearchResult

# Define a bounded task: the agent answers from the documents within this many loop steps
# MAX_STEPS version: v1
MAX_STEPS=3

# Add state: what one run_agent call remembers between steps
class AgentState(TypedDict):
    user_query:str
    step_count:int
    tried_queries:list[str]
    last_results:list[SearchResult]