"""
Chat API endpoints.
"""
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials

from app.core.deps import get_current_user_id
from app.schemas.chat import ChatRequest, ChatResponse
from app.services.chat_orchestrator import handle_chat
from app.services import session_memory

router = APIRouter(prefix="/chatbot", tags=["Chatbot"])
security = HTTPBearer(auto_error=False)


@router.post("/chat", response_model=ChatResponse)
async def chat(
    request: ChatRequest,
    user_id: str = Depends(get_current_user_id),
    credentials: HTTPAuthorizationCredentials = Depends(security),
):
    """
    Send a message to the AI finance chatbot.
    Session is tied to the authenticated user - same conversation across all pages.
    """
    if not credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
        )

    return await handle_chat(
        request=request,
        user_id=user_id,
        access_token=credentials.credentials,
    )


@router.get("/history")
async def get_chat_history(
    user_id: str = Depends(get_current_user_id),
):
    """
    Get conversation history for the current user.
    Used by the frontend to restore chat messages when navigating between pages.
    """
    history = session_memory.get_full_history(user_id)
    if not history:
        return {
            "session_id": None,
            "messages": [],
            "message_count": 0,
        }
    return history


@router.post("/session/end")
async def end_session(
    user_id: str = Depends(get_current_user_id),
):
    """
    End the user's chat session (called on logout).
    Clears all conversation memory for this user.
    """
    removed = session_memory.end_session(user_id)
    return {
        "success": True,
        "message": "Session ended" if removed else "No active session",
    }
