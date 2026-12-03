import asyncio
import pytest
from fastapi import WebSocketDisconnect
from sqlalchemy import func, select

from app.db.orm_models import ConversationORM
from app.services.websocket_manager import manager
from app.models import Message
from app.services import chat_service
from app.services.provider_errors import ChatProviderError


def count_saved_conversations(db_factory) -> int:
    async def query_database():
        async with db_factory() as session:
            count = await session.scalar(select(func.count()).select_from(ConversationORM))
            return int(count or 0)
    return asyncio.run(query_database())


def authorize(ws, token):
    ws.send_json({"type": "auth", "token": token})
    assert ws.receive_json() == {"type": "auth_ok"}


def test_websocket_requires_auth(client):
    with client.websocket_connect("/ws/no-auth") as ws:
        ws.send_json({"type": "auth", "token": "not-a-token"})
        with pytest.raises(WebSocketDisconnect) as exc:
            ws.receive_json()
        assert exc.value.code == 1008


def test_websocket_conversation(client, auth_token):
    with client.websocket_connect("/ws/test-client") as ws:
        authorize(ws, auth_token)
        ws.send_json({"message": "Hello"})
        first = ws.receive_json()
        assert first["type"] == "chat_response"
        assert len(first["conversation_history"]) == 2
        conversation_id = first["conversation_id"]
        ws.send_json({"message": "Explain Python", "conversation_id": conversation_id})
        second = ws.receive_json()
        assert second["type"] == "chat_response"
        assert second["conversation_id"] == conversation_id
        assert len(second["conversation_history"]) == 4
    assert manager.active_connections == {}


def test_websocket_invalid_conversation(client, auth_token):
    with client.websocket_connect("/ws/test-errors") as ws:
        authorize(ws, auth_token)
        ws.send_json({"message": "Hello", "conversation_id": "invalid-123"})
        response = ws.receive_json()
        assert response["type"] == "error"
        assert response["status_code"] == 404
        ws.send_json({"message": "Hello again"})
        valid_response = ws.receive_json()
        assert valid_response["type"] == "chat_response"
        assert len(valid_response["conversation_history"]) == 2


def test_websocket_recovers_after_provider_failure(
    client, monkeypatch, db_factory, auth_token
):
    class FakeResponder:
        def __init__(self):
            self.call_count = 0

        async def generate(self, message: str, history: list[Message]) -> str:
            self.call_count += 1
            if self.call_count == 1:
                raise ChatProviderError(
                    detail="AI temporarily unavailable", status_code=503,
                    code="provider_unavailable"
                )
            return "AI is working again"

    responder = FakeResponder()
    monkeypatch.setattr(chat_service, "get_responder", lambda: responder)
    with client.websocket_connect("/ws/recovery-client") as ws:
        authorize(ws, auth_token)
        ws.send_json({"message": "Hello"})
        first = ws.receive_json()
        assert first["type"] == "error"
        assert first["status_code"] == 503
        assert first["code"] == "provider_unavailable"
        assert count_saved_conversations(db_factory) == 0
        ws.send_json({"message": "Hello again"})
        second = ws.receive_json()
        assert second["type"] == "chat_response"
        assert second["message"]["content"] == "AI is working again"
        assert len(second["conversation_history"]) == 2
        assert count_saved_conversations(db_factory) == 1
        assert responder.call_count == 2