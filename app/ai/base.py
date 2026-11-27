"""The assistant interface. Routes depend only on this, never on a provider SDK."""

from abc import ABC, abstractmethod

from app.models.schemas import AskResponse, RoomStatus


class Assistant(ABC):
    name: str = "base"

    @abstractmethod
    def answer(self, question: str, rooms: list[RoomStatus]) -> AskResponse:
        """Answer a user's question using ONLY the given room statuses."""
