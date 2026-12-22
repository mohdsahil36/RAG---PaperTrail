# Prompt and guardrail versions

Each prompt and guardrail has a version label in a comment beside it in the source file. Git stores the text of committed versions. This file records the version, the reason for a change, and the commit that contains the text.

To read a committed version:

```bash
git show <commit>:backend/src/rag_assistant/generation/system_prompts.py
```

Use the path of the file named in the table.

## Current versions

| Item | Version | Source file | Commit that contains this text |
|---|---|---|---|
| `NOT_FOUND_ANSWER` | v1 | `backend/src/rag_assistant/generation/system_prompts.py` | the agent loop commit |
| `GROUNDING_RULES` | v1 | `backend/src/rag_assistant/generation/system_prompts.py` | the agent loop commit |
| `SYSTEM_PROMPT` | v1 | `backend/src/rag_assistant/generation/system_prompts.py` | the agent loop commit |
| `STREAM_SYSTEM_PROMPT` | v1 | `backend/src/rag_assistant/generation/system_prompts.py` | the agent loop commit |
| `AGENT_SYSTEM_PROMPT` | v2 | `backend/src/rag_assistant/generation/system_prompts.py` | the agent loop commit |
| `EXPAND_QUERY_PROMPT` | v1 | `backend/src/rag_assistant/generation/system_prompts.py` | the agent loop commit |
| `DECOMPOSE_QUERY_PROMPT` | v1 | `backend/src/rag_assistant/generation/system_prompts.py` | the agent loop commit |
| `REWRITE_QUERY_PROMPT` | v1 | `backend/src/rag_assistant/generation/system_prompts.py` | the agent loop commit |
| `EXTRACT_FACTS_PROMPT` | v1 | `backend/src/rag_assistant/generation/system_prompts.py` | the agent loop commit |
| `SUMMARIZE_FACTS_PROMPT` | v1 | `backend/src/rag_assistant/generation/system_prompts.py` | the agent loop commit |
| `SUMMARIZE_TURN_PROMPT` | v1 | `backend/src/rag_assistant/generation/system_prompts.py` | the agent loop commit |
| User prompt layout | v1 | `backend/src/rag_assistant/generation/prompt_builder.py`, `_user_prompt` | the agent loop commit |
| Agent decision message and reply checks | v1 | `backend/src/rag_assistant/generation/llm_client.py`, `choose_next_action` | the agent loop commit |
| `SEARCH_TOOL` | v1 | `backend/src/rag_assistant/generation/llm_client.py` | the agent loop commit |
| Allowed tools | v1 | `backend/src/rag_assistant/services/agent_service.py`, `TOOLS` | the agent loop commit |
| Agent loop checks | v1 | `backend/src/rag_assistant/services/agent_service.py`, `run_agent` | the agent loop commit |
| `MAX_STEPS` | v1 | `backend/src/rag_assistant/models/agent_state.py` | the agent loop commit |
| Citation range check | v1 | `backend/src/rag_assistant/services/ask_service.py`, `_citations_from_answer` | the agent loop commit |

The version-label comments are included in the agent loop commit. They do not change the prompt text or guardrail behavior.

## Change log

| Item | Version | Date | Commit | Change |
|---|---|---|---|---|
| All items except `AGENT_SYSTEM_PROMPT` | v1 | 2026-12-22 | the agent loop commit | First recorded version |
| `AGENT_SYSTEM_PROMPT` | v1 | 2026-12-22 | Not committed | First agent prompt. It named `search_documents` |
| `AGENT_SYSTEM_PROMPT` | v2 | 2026-12-22 | the agent loop commit | Replaced the named tool with wording that lets the model choose among the available tools |

## Earlier text not stored in Git

`AGENT_SYSTEM_PROMPT` v1 was replaced before it was committed. Its text is kept here so it can be restored.

```text
# agent decision: search again, or answer from the latest passages
AGENT_SYSTEM_PROMPT = (
    GROUNDING_RULES
    + f"""
You decide the next action for a document question.
If there are no passages yet, call search_documents with a query based on the question.
If the passages do not answer the question, call search_documents with a different query.
Do not repeat a query listed under "Queries already tried".
If the passages answer the question, reply in plain text. Do not use JSON.
Include at least one citation like [1] in the answer.
If no further search can find the answer, reply with exactly: {NOT_FOUND_ANSWER}"""
)
```
