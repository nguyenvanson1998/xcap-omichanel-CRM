from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.models.entities import Campaign, KocProfile, User
from app.security.dependencies import get_current_user

router = APIRouter(prefix="/demo", tags=["demo"])


@router.get("/bootstrap")
def demo_bootstrap(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    kocs = db.scalars(select(KocProfile).order_by(KocProfile.display_name.asc())).all()
    campaigns = db.scalars(select(Campaign).order_by(Campaign.name.asc())).all()
    users = db.scalars(select(User).order_by(User.full_name.asc())).all()
    return {
        "current_user": {
            "id": current_user.id,
            "email": current_user.email,
            "full_name": current_user.full_name,
            "role": current_user.role.name,
            "team_id": current_user.team_id,
        },
        "kocs": [
            {
                "id": koc.id,
                "display_name": koc.display_name,
                "tier": koc.tier,
                "benchmark_price": float(koc.benchmark_price) if koc.benchmark_price is not None else None,
                "placeholder": koc.placeholder,
            }
            for koc in kocs
        ],
        "campaigns": [
            {
                "id": campaign.id,
                "name": campaign.name,
                "budget": float(campaign.budget) if campaign.budget is not None else None,
            }
            for campaign in campaigns
        ],
        "users": [
            {
                "id": user.id,
                "email": user.email,
                "full_name": user.full_name,
                "role": user.role.name,
                "team_id": user.team_id,
            }
            for user in users
        ],
    }

