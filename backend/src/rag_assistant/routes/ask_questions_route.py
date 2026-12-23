from fastapi import APIRouter, Request
from rag_assistant.controller.ask_questions_controller import ask_questions_controller,ask_stream_controller, ask_tools_controller, ask_agent_controller
from rag_assistant.schemas.ask_schema import AskRequest, AskResponse
from fastapi.responses import StreamingResponse

router = APIRouter()

@router.post("/answer", response_model=AskResponse)
def grounded_answer(ask_request: AskRequest, http_request: Request):  # one-shot JSON — hybrid search + Gemini answer
    user_id = getattr(http_request.state, "user_id", None)
    return ask_questions_controller(ask_request, user_id)

@router.post("/answer/stream")
def grounded_answer_stream(ask_request: AskRequest, http_request: Request):  # SSE stream — tokens live, sources on done event
    user_id = getattr(http_request.state, "user_id", None)
    return StreamingResponse(
        ask_stream_controller(ask_request, user_id),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )

@router.post("/answer/tools", response_model=AskResponse)
def grounded_answer_with_tool_calling(ask_request: AskRequest, http_request: Request):  # two-call loop — Gemini picks the query via tool call, then answers from retrieved passages
    user_id = getattr(http_request.state, "user_id", None)
    return ask_tools_controller(ask_request, user_id)

@router.post("/answer/agent", response_model=AskResponse)
def grounded_answer_with_agent(ask_request: AskRequest):  # agent loop — Gemini decides to search again or answer
    return ask_agent_controller(ask_request)