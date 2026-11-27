"""Offline, deterministic assistant. Default for development, tests and as a
demo fallback when no API key or network is available."""

from app.ai.base import Assistant
from app.models.schemas import AskResponse, Occupancy, Recommendation, RoomStatus

GHOST_KEYWORDS = ("ghost", "booked but", "empty booking", "no-show", "nobody")


def _recommend(status: RoomStatus, note: str) -> Recommendation:
    return Recommendation(
        room_id=status.room.id, room_name=status.room.name, occupancy=status.occupancy, note=note
    )


class RuleBasedAssistant(Assistant):
    name = "rule_based"

    def answer(self, question: str, rooms: list[RoomStatus]) -> AskResponse:
        q = question.lower()
        sources = sorted({r.data_source for r in rooms if r.data_source})
        free = [r for r in rooms if r.occupancy is Occupancy.FREE]
        ghosts = [r for r in rooms if r.occupancy is Occupancy.GHOST_BOOKING]
        unknown = [r for r in rooms if r.occupancy is Occupancy.UNKNOWN]

        if any(k in q for k in GHOST_KEYWORDS):
            if not ghosts:
                answer = "I don't see any ghost bookings right now."
            else:
                names = ", ".join(r.room.name for r in ghosts)
                answer = f"These rooms are booked but nobody is detected: {names}."
            recs = [_recommend(r, r.reason) for r in ghosts]
        elif free:
            free.sort(key=lambda r: r.room.capacity)
            best = free[0]
            answer = f"{best.room.name} is free right now (capacity {best.room.capacity})."
            if ghosts:
                answer += (
                    f" {len(ghosts)} more room(s) are booked but appear empty - "
                    "check with the booking owner before using them."
                )
            recs = [_recommend(r, "Not booked and nobody detected.") for r in free]
            recs += [_recommend(r, "Booked, but appears empty.") for r in ghosts]
        else:
            answer = "I couldn't find a free room right now."
            if ghosts:
                answer += " Some booked rooms appear empty - they may become available."
            recs = [_recommend(r, "Booked, but appears empty.") for r in ghosts]

        if unknown:
            answer += f" No sensor data for {len(unknown)} room(s), so I can't judge those."
        return AskResponse(
            answer=answer, recommendations=recs, assistant=self.name, data_sources=sources
        )
