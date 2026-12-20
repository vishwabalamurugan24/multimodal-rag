"""Chat and message routes."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status

from ..dependencies import get_current_user
from ..models import (
    ChatCreate,
    ChatDetail,
    ChatOut,
    ChatUpdate,
    MessageCreate,
    MessageResponse,
    SuggestedQuestions,
)
from ..services import chat_service

router = APIRouter(prefix="/chats", tags=["Chat"])


@router.get("", response_model=list[ChatOut])
def list_chats(user: dict = Depends(get_current_user)) -> list[ChatOut]:
    return chat_service.list_chats(user["id"])


@router.post("", response_model=ChatOut, status_code=status.HTTP_201_CREATED)
def create_chat(payload: ChatCreate, user: dict = Depends(get_current_user)) -> ChatOut:
    return chat_service.create_chat(user["id"], payload)


@router.get("/{chat_id}", response_model=ChatDetail)
def get_chat(chat_id: str, user: dict = Depends(get_current_user)) -> ChatDetail:
    try:
        return ChatDetail(**chat_service.get_chat_detail(user["id"], chat_id))
    except chat_service.ChatNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.patch("/{chat_id}", response_model=ChatOut)
def update_chat(chat_id: str, payload: ChatUpdate, user: dict = Depends(get_current_user)) -> ChatOut:
    try:
        return chat_service.update_chat(user["id"], chat_id, payload)
    except chat_service.ChatNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.delete("/{chat_id}")
def delete_chat(chat_id: str, user: dict = Depends(get_current_user)) -> dict:
    try:
        chat_service.delete_chat(user["id"], chat_id)
    except chat_service.ChatNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"deleted": True, "id": chat_id}


@router.post("/{chat_id}/messages", response_model=MessageResponse)
async def send_message(chat_id: str, payload: MessageCreate, user: dict = Depends(get_current_user)) -> MessageResponse:
    try:
        return await chat_service.answer_message(user["id"], chat_id, payload)
    except chat_service.ChatNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except chat_service.ChatError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@router.get("/{chat_id}/messages/{message_id}/follow-ups", response_model=SuggestedQuestions)
async def message_follow_ups(
    chat_id: str, message_id: str, user: dict = Depends(get_current_user)
) -> SuggestedQuestions:
    """Generate follow-up questions for a saved answer. The answer does not wait for this call."""
    try:
        questions = await chat_service.generate_follow_ups(user["id"], chat_id, message_id)
    except chat_service.ChatNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except chat_service.ChatError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    return SuggestedQuestions(questions=questions)
