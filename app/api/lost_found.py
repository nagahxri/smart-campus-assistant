from fastapi import APIRouter

from app.models.schemas import LostItemReport
from app.services.lost_found import list_sample_reports

router = APIRouter(prefix="/api/v1/lost-found", tags=["lost-found"])


@router.get("")
def list_lost_found() -> list[LostItemReport]:
    """Sample reports only. Not a live camera or staff-notification feed."""
    return list_sample_reports()
