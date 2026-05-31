"""
Session Memory Manager.

User-based session memory: one session per user that persists across all pages.
Session is tied to user_id (from JWT), not a random session_id.
Keeps only the last N messages to stay within token limits.
Can be upgraded to Redis for persistence across service restarts.
"""
import time
from dataclasses import dataclass, field
from typing import Optional

from app.core.config import get_settings

settings = get_settings()

# In-memory session store - keyed by user_id for per-user persistence
_sessions: dict[str, "SessionData"] = {}


@dataclass
class SessionData:
    """Stores conversation state for a user session."""
    session_id: str
    user_id: str
    messages: list[dict] = field(default_factory=list)
    topic: str = ""
    flow_state: str = ""
    summary: str = ""
    last_assets: list[str] = field(default_factory=list)
    last_stocks: list[str] = field(default_factory=list)
    last_intent: str = ""
    portfolio_cache: Optional[dict] = None
    portfolio_cache_ts: float = 0.0
    created_at: float = field(default_factory=time.time)
    last_active: float = field(default_factory=time.time)


def get_or_create_session(session_id: Optional[str], user_id: str) -> SessionData:
    """
    Get existing session for this user, or create a new one.
    Sessions are keyed by user_id so the same user always gets the same session
    regardless of which page they're on or what session_id the frontend sends.
    """
    _cleanup_expired()

    # Look up by user_id first (primary key for sessions)
    if user_id in _sessions:
        session = _sessions[user_id]
        session.last_active = time.time()
        return session

    # Create new session for this user
    sid = session_id or f"chat_sess_{user_id}"
    session = SessionData(session_id=sid, user_id=user_id)
    _sessions[user_id] = session
    return session


def add_message(session: SessionData, role: str, content: str):
    """Add a message to session history, keeping only last N messages."""
    session.messages.append({
        "role": role,
        "content": content,
        "timestamp": time.time(),
    })
    session.last_active = time.time()

    # Trim to max messages
    max_msgs = settings.MAX_SESSION_MESSAGES
    if len(session.messages) > max_msgs:
        session.messages = session.messages[-max_msgs:]


def get_history(session: SessionData) -> list[dict]:
    """Get conversation history for LLM context (without timestamps)."""
    return [{"role": m["role"], "content": m["content"]} for m in session.messages]


def update_focus(session: SessionData, assets: list[str], stocks: list[str], intent: str):
    """Track what the user was last discussing, for follow-up resolution."""
    if assets:
        session.last_assets = assets
    if stocks:
        session.last_stocks = stocks
    if intent:
        session.last_intent = intent
    session.last_active = time.time()


def set_portfolio_cache(session: SessionData, data: dict):
    session.portfolio_cache = data
    session.portfolio_cache_ts = time.time()


def get_portfolio_cache(session: SessionData) -> Optional[dict]:
    """Return cached portfolio if it's still within TTL, else None."""
    if not session.portfolio_cache:
        return None
    if time.time() - session.portfolio_cache_ts > settings.PORTFOLIO_CACHE_SECONDS:
        return None
    return session.portfolio_cache


def set_summary(session: SessionData, summary: str):
    """Persist a short running summary of the conversation."""
    session.summary = summary[:500]


def get_full_history(user_id: str) -> Optional[dict]:
    """
    Get full session data for a user including all messages.
    Used by the history API endpoint to restore chat on page navigation.
    """
    _cleanup_expired()

    if user_id not in _sessions:
        return None

    session = _sessions[user_id]
    return {
        "session_id": session.session_id,
        "messages": session.messages.copy(),
        "topic": session.topic,
        "message_count": len(session.messages),
    }


def end_session(user_id: str) -> bool:
    """
    End a user's session (on logout).
    Returns True if a session was found and removed.
    """
    if user_id in _sessions:
        del _sessions[user_id]
        return True
    return False


def _cleanup_expired():
    """Remove sessions older than TTL."""
    ttl = settings.SESSION_TTL_MINUTES * 60
    now = time.time()
    expired = [
        uid for uid, s in _sessions.items()
        if now - s.last_active > ttl
    ]
    for uid in expired:
        del _sessions[uid]
