from typing import Annotated

from fastapi import APIRouter, Depends

from app.ai.base import Assistant
from app.api.deps import get_assistant, get_room_service
from app.models.schemas import AskRequest, AskResponse
from app.services.rooms import RoomService

router = APIRouter(prefix="/api/v1/assistant", tags=["assistant"])


@router.post("/ask")
def ask(
    body: AskRequest,
    service: Annotated[RoomService, Depends(get_room_service)],
    assistant: Annotated[Assistant, Depends(get_assistant)],
) -> AskResponse:
    return assistant.answer(body.question, service.list_statuses())
