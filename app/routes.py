import json
from datetime import datetime, timezone
from uuid import uuid4
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status, WebSocket, WebSocketDisconnect
from pydantic import ValidationError

from app.models import Message, ChatRequest, ChatResponse, Conversation
from app.services.websocket_manager import manager
from app.services.chat_service import (
    get_conversation,
    delete_conversation,
    process_chat_async
)
from app.services.provider_errors import ChatProviderError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from app.services.auth import get_current_user_id, user_id_from_token
from app.db.session import get_db_session, get_session_factory


SessionDep = Annotated[
    AsyncSession,
    Depends(get_db_session)
]


SessionFactoryDep = Annotated[
    async_sessionmaker[AsyncSession],
    Depends(get_session_factory),
]

CurrentUserDep = Annotated[str, Depends(get_current_user_id)]


router = APIRouter()


@router.get("/")
def home():
    return {
        "message": "Welcome to the AI Chatbot API"
    }

@router.get("/healthcheck", tags=["Health"])
def healthcheck():
    return {
        "status": "healthy",
        "timestamp": datetime.now(timezone.utc).isoformat()
    }


@router.get("/info")
def info():
    return {
        "project": "AI Chatbot API",
        "version": "1.0.0",
        "framework": "FastAPI",
        "chatbot_type": "AI-enabled",
    }


@router.get(
        "/conversations/{conversation_id}",
        response_model=Conversation,
)
async def get_conversation_history(
    conversation_id: str,
    db: SessionDep,
    user_id: CurrentUserDep
) -> Conversation:

    return await get_conversation(
        db,
        conversation_id,
        user_id
    )


@router.delete(
        "/conversations/{conversation_id}",
        status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_conversation_history(
    conversation_id:str,
    db: SessionDep,
    user_id: CurrentUserDep
) -> None:

    await delete_conversation(
        db,
        conversation_id,
        user_id
    )


@router.post(
    "/chat",
    response_model=ChatResponse,
)
async def chat(
    payload: ChatRequest,
    db: SessionDep,
    user_id: CurrentUserDep
) -> ChatResponse:

    try:
        return await process_chat_async(
            payload,
            session=db,
            owner_id=user_id
        )

    except ChatProviderError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail=exc.detail,
        ) from exc


@router.websocket("/ws/{client_id}")
async def websocket_chat(
    websocket: WebSocket,
    client_id: str,
    session_factory: SessionFactoryDep
) -> None:

    await websocket.accept()
    registered =False
    try:
        try:
            auth_payload = await websocket.receive_json()
        except (ValueError, json.JSONDecodeError):
            await websocket.close(code=1008)
            return

        if not isinstance(auth_payload, dict) or auth_payload.get("type") != "auth":
            await websocket.close(code=1008)
            return

        token = auth_payload.get("token")
        if not isinstance(token, str):
            await websocket.close(code=1008)
            return

        user_id = await user_id_from_token(token, session_factory)
        if user_id is None:
            await websocket.close(code=1008)
            return

        registered = await manager.connect(
            websocket, client_id, already_accepted=True
        )
        if not registered:
            return

        await manager.send_message(client_id, {"type": "auth_ok"})
        while True:
            try:
                # Wait for a message from the client
                data = await websocket.receive_json()

                # Validate using pydantic model
                payload = ChatRequest.model_validate(data)

                # process the message using our chat service
                async with session_factory() as db:
                    response = await process_chat_async(
                        payload,
                        session=db,
                        owner_id=user_id
                    )

            except (ValidationError, json.JSONDecodeError, ValueError):
                await manager.send_message(
                    client_id,
                    {
                        "type": "error",
                        "detail": "Invalid chat message payload"
                    }
                )
                continue

            except HTTPException as exc:
                await manager.send_message(
                    client_id,
                    {
                        "type": "error",
                        "status_code": exc.status_code,
                        "detail": exc.detail
                    }
                )
                continue

            except ChatProviderError as exc:
                await manager.send_message(
                    client_id,
                    {
                        "type": "error",
                        "status_code": exc.status_code,
                        "code": exc.code,
                        "detail": exc.detail
                    }
                )
                continue

            #Serialize the Pydantic response to JSON-compatible data
            await manager.send_message(
                client_id,
                {
                    "type": "chat_response",
                    **response.model_dump(mode="json")
                }
            )

    except WebSocketDisconnect:
        pass

    finally:
        if registered:
            manager.disconnect(client_id, websocket)