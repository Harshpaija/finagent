from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.database.session import get_db
from app.models import User
from app.services.analytics_service import compute_analytics

router = APIRouter(prefix="/analytics", tags=["analytics"])


@router.get("")
def analytics(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return compute_analytics(db, user.id)
