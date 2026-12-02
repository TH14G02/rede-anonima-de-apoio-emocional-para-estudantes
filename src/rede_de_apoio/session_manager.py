from __future__ import annotations

import asyncio
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Literal
from uuid import uuid4

from fastapi import WebSocket

Role = Literal["estudante", "ouvinte"]


@dataclass(slots=True)
class UserSession:
    id: str
    role: Role
    state: Literal["waiting", "paired", "ended"] = "waiting"
    peer_id: str | None = None
    conversation_id: str | None = None
    websocket: WebSocket | None = None


@dataclass(slots=True)
class Conversation:
    id: str
    participants: tuple[str, str]
    messages: list[dict[str, Any]] = field(default_factory=list)
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class SessionManager:
    """Gerencia sessões anônimas em memória enquanto o atendimento está ativo."""

    def __init__(self) -> None:
        self.sessions: dict[str, UserSession] = {}
        self.conversations: dict[str, Conversation] = {}
        self.queues: dict[Role, deque[str]] = {
            "estudante": deque(),
            "ouvinte": deque(),
        }
        self.lock = asyncio.Lock()
        self.rating_count = 0
        self.rating_sum = 0

    @staticmethod
    def _opposite(role: Role) -> Role:
        return "ouvinte" if role == "estudante" else "estudante"

    async def notify(self, session: UserSession | None, payload: dict[str, Any]) -> None:
        if session is None or session.websocket is None:
            return
        try:
            await session.websocket.send_json(payload)
        except Exception:
            session.websocket = None

    async def _create_locked(self, role: Role) -> tuple[UserSession, UserSession | None]:
        session = UserSession(id=uuid4().hex, role=role)
        self.sessions[session.id] = session
        opposite_role = self._opposite(role)
        partner: UserSession | None = None

        while self.queues[opposite_role]:
            candidate_id = self.queues[opposite_role].popleft()
            candidate = self.sessions.get(candidate_id)
            if candidate and candidate.state == "waiting":
                partner = candidate
                break

        if partner:
            conversation_id = uuid4().hex
            conversation = Conversation(
                id=conversation_id,
                participants=(session.id, partner.id),
            )
            self.conversations[conversation_id] = conversation
            session.state = partner.state = "paired"
            session.peer_id = partner.id
            partner.peer_id = session.id
            session.conversation_id = partner.conversation_id = conversation_id
        else:
            self.queues[role].append(session.id)

        return session, partner

    async def create_session(self, role: Role) -> UserSession:
        async with self.lock:
            session, partner = await self._create_locked(role)
        if partner:
            await self.notify(partner, {"type": "matched", "peer_role": role})
        return session

    async def get_session(self, session_id: str) -> UserSession | None:
        async with self.lock:
            return self.sessions.get(session_id)

    async def get_status(self, session_id: str) -> dict[str, Any] | None:
        async with self.lock:
            session = self.sessions.get(session_id)
            if not session:
                return None
            peer = self.sessions.get(session.peer_id or "")
            return {
                "id": session.id,
                "role": session.role,
                "state": session.state,
                "peer_role": peer.role if peer else None,
            }

    async def attach_websocket(self, session_id: str, websocket: WebSocket) -> UserSession | None:
        async with self.lock:
            session = self.sessions.get(session_id)
            if session:
                session.websocket = websocket
            return session

    async def disconnect_session(self, session_id: str, websocket: WebSocket) -> None:
        """Encerra uma sessão quando a conexão do navegador é perdida."""
        peer_to_notify: UserSession | None = None
        async with self.lock:
            session = self.sessions.get(session_id)
            if not session or session.websocket is not websocket:
                return
            session.websocket = None

            if session.state == "paired":
                peer_to_notify = self.sessions.get(session.peer_id or "")
                if session.conversation_id:
                    self.conversations.pop(session.conversation_id, None)
                session.state = "ended"
                session.peer_id = None
                session.conversation_id = None
                if peer_to_notify:
                    peer_to_notify.state = "ended"
                    peer_to_notify.peer_id = None
                    peer_to_notify.conversation_id = None
            elif session.state == "waiting":
                for queue in self.queues.values():
                    try:
                        queue.remove(session.id)
                    except ValueError:
                        pass
                session.state = "ended"

        if peer_to_notify:
            await self.notify(
                peer_to_notify,
                {"type": "ended", "reason": "Seu par desconectou. O histórico temporário foi apagado."},
            )

    async def add_message(self, session_id: str, content: str) -> tuple[dict[str, Any] | None, list[UserSession]]:
        async with self.lock:
            session = self.sessions.get(session_id)
            if not session or session.state != "paired" or not session.conversation_id:
                return None, []
            conversation = self.conversations.get(session.conversation_id)
            peer = self.sessions.get(session.peer_id or "")
            if not conversation or not peer:
                return None, []
            message = {
                "id": uuid4().hex,
                "sender_id": session.id,
                "role": session.role,
                "content": content,
                "sent_at": datetime.now(timezone.utc).isoformat(),
            }
            conversation.messages.append(message)
            return message, [session, peer]

    async def end_session(self, session_id: str, rating: int | None = None) -> list[UserSession]:
        async with self.lock:
            session = self.sessions.get(session_id)
            if not session:
                return []
            if rating is not None and 1 <= rating <= 5:
                self.rating_count += 1
                self.rating_sum += rating

            participants = [session]
            if session.peer_id:
                peer = self.sessions.get(session.peer_id)
                if peer:
                    participants.append(peer)

            if session.conversation_id:
                # Excluir o histórico da memória ao encerrar a conversa.
                self.conversations.pop(session.conversation_id, None)

            for participant in participants:
                participant.state = "ended"
                participant.peer_id = None
                participant.conversation_id = None
            return participants

    async def rematch(self, session_id: str) -> UserSession | None:
        async with self.lock:
            old_session = self.sessions.get(session_id)
            if not old_session:
                return None
            role = old_session.role
            peer = self.sessions.get(old_session.peer_id or "")
            if old_session.conversation_id:
                self.conversations.pop(old_session.conversation_id, None)
            if peer:
                peer.state = "ended"
                peer.peer_id = None
                peer.conversation_id = None
            old_session.state = "ended"
            self.sessions.pop(old_session.id, None)
            for queue in self.queues.values():
                try:
                    queue.remove(old_session.id)
                except ValueError:
                    pass
            new_session, partner = await self._create_locked(role)

        if peer:
            await self.notify(peer, {"type": "ended", "reason": "Seu par iniciou uma nova busca."})
        if partner:
            await self.notify(partner, {"type": "matched", "peer_role": role})
        return new_session

    def rating_summary(self) -> dict[str, int | float]:
        average = round(self.rating_sum / self.rating_count, 2) if self.rating_count else 0
        return {"count": self.rating_count, "average": average}


manager = SessionManager()
