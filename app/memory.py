from collections import OrderedDict
from dataclasses import dataclass, field
from threading import RLock
from time import time
from typing import Literal, Optional
import secrets


Role = Literal["user", "assistant"]


class ConversationAccessError(PermissionError):
    """Raised when a caller attempts to access a conversation owned by another user."""


@dataclass
class Conversation:
    """
    Stores the memory belonging to one conversation.

    owner_id is None for unauthenticated guest (public) sessions,
    or str(user.id) for authenticated private users.
    """

    owner_id: Optional[str] = None
    summary: str = ""
    recent_turns: list[dict[str, str]] = field(default_factory=list)
    pending_summary: list[dict[str, str]] = field(default_factory=list)
    updated_at: float = field(default_factory=time)
    summary_version: int = 0


class ConversationMemory:
    """
    Manages conversational memory for all active conversations.

    This implementation stores data in process memory only.
    Nothing is persisted to a database or file.
    """

    def __init__(
        self,
        max_conversations: int = 500,
        ttl_seconds: int = 3600,
        max_recent_turns: int = 4,
        max_pending_turns: int = 20,
    ):
        self.max_conversations = max_conversations
        self.ttl_seconds = ttl_seconds
        self.max_recent_turns = max_recent_turns
        self.max_pending_turns = max_pending_turns
        self._conversations: OrderedDict[str, Conversation] = OrderedDict()
        self._lock = RLock()

    @staticmethod
    def new_conversation_id() -> str:
        return secrets.token_urlsafe(24)

    def _remove_expired(self) -> None:
        now = time()
        expired_ids = [
            conversation_id
            for conversation_id, conversation in self._conversations.items()
            if now - conversation.updated_at > self.ttl_seconds
        ]
        for conversation_id in expired_ids:
            self._conversations.pop(conversation_id, None)

    def _check_owner(self, conversation: Conversation, owner_id: Optional[str]) -> None:
        """Strictly matches owner_id (None matches only None; user_id matches only same user_id)."""
        if conversation.owner_id != owner_id:
            raise ConversationAccessError("Conversation not found.")

    def _get_or_create(
        self,
        conversation_id: str,
        owner_id: Optional[str],
    ) -> Conversation:
        self._remove_expired()

        conversation = self._conversations.get(conversation_id)

        if conversation is None:
            while len(self._conversations) >= self.max_conversations:
                self._conversations.popitem(last=False)

            conversation = Conversation(owner_id=owner_id)
            self._conversations[conversation_id] = conversation
        else:
            self._check_owner(conversation, owner_id)
            self._conversations.move_to_end(conversation_id)

        conversation.updated_at = time()
        return conversation

    def get_context(
        self,
        conversation_id: str,
        owner_id: Optional[str],
    ) -> dict:
        with self._lock:
            conversation = self._get_or_create(conversation_id, owner_id=owner_id)
            return {
                "summary": conversation.summary,
                "recent_turns": [turn.copy() for turn in conversation.recent_turns],
            }

    def get_existing_context(
        self,
        conversation_id: str,
        owner_id: Optional[str],
    ) -> Optional[dict]:
        """Read-only lookup: does not create a conversation if missing."""
        with self._lock:
            self._remove_expired()
            conversation = self._conversations.get(conversation_id)
            if conversation is None:
                return None
            self._check_owner(conversation, owner_id)
            return {
                "summary": conversation.summary,
                "recent_turns": [turn.copy() for turn in conversation.recent_turns],
            }

    def add_turn(
        self,
        conversation_id: str,
        owner_id: Optional[str],
        question: str,
        answer: str,
    ) -> None:
        with self._lock:
            conversation = self._get_or_create(conversation_id, owner_id=owner_id)

            if len(conversation.pending_summary) >= self.max_pending_turns:
                raise RuntimeError(
                    "Too many unsummarized turns. "
                    "Summarize pending history before adding another turn."
                )

            turn = {
                "question": question,
                "answer": answer,
            }
            conversation.recent_turns.append(turn.copy())
            conversation.pending_summary.append(turn.copy())

            if len(conversation.recent_turns) > self.max_recent_turns:
                conversation.recent_turns = conversation.recent_turns[
                    -self.max_recent_turns:
                ]

            conversation.updated_at = time()

    def get_pending_summary(
        self,
        conversation_id: str,
        owner_id: Optional[str],
    ) -> dict:
        with self._lock:
            self._remove_expired()
            conversation = self._conversations.get(conversation_id)
            if conversation is None:
                return {"summary": "", "turns": [], "summary_version": 0, "turn_count": 0}

            self._check_owner(conversation, owner_id)

            if len(conversation.pending_summary) <= self.max_recent_turns:
                turns_to_summarize = []
            else:
                turns_to_summarize = conversation.pending_summary[
                    : -self.max_recent_turns
                ]

            return {
                "summary": conversation.summary,
                "turns": [turn.copy() for turn in turns_to_summarize],
                "summary_version": conversation.summary_version,
                "turn_count": len(turns_to_summarize),
            }

    def commit_summary(
        self,
        conversation_id: str,
        owner_id: Optional[str],
        summary: str,
        summarized_turns: int,
        expected_version: int,
    ) -> bool:
        with self._lock:
            conversation = self._conversations.get(conversation_id)
            if conversation is None:
                return False

            if conversation.owner_id != owner_id:
                return False

            if conversation.summary_version != expected_version:
                return False

            if not 0 <= summarized_turns <= len(conversation.pending_summary):
                return False

            conversation.summary = summary
            del conversation.pending_summary[:summarized_turns]
            conversation.summary_version += 1
            conversation.updated_at = time()
            return True

    def clear(
        self,
        conversation_id: str,
        owner_id: Optional[str],
    ) -> bool:
        with self._lock:
            conversation = self._conversations.get(conversation_id)
            if conversation is None:
                return False
            self._check_owner(conversation, owner_id)
            self._conversations.pop(conversation_id, None)
            return True


conversation_memory = ConversationMemory()