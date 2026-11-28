"""Self-service account endpoints: view/edit profile, export my data, delete my account."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from app.auth.dependencies import require_authenticated
from app.auth.models import CurrentUser
from app.core.exceptions import NotFoundError
from app.db.repositories.user_repository import UserRepository
from app.db.session import get_db
from app.schemas.account import AccountUpdateRequest, DeleteAccountRequest
from app.services import account_service

router = APIRouter(prefix="/api/v1/account", tags=["account"])


def _user(db: Session, current: CurrentUser):
    user = UserRepository(db).get_by_id(current.id)
    if user is None:
        raise NotFoundError("Account not found.")
    return user


@router.get("/profile", summary="Get my account profile (works for every role)")
def get_profile(current: CurrentUser = Depends(require_authenticated), db: Session = Depends(get_db)):
    return account_service.get_account_profile(db, _user(db, current))


@router.patch("/profile", summary="Update my profile (partial). Send only the fields to change; empty string clears optional fields.")
def update_profile(payload: AccountUpdateRequest, current: CurrentUser = Depends(require_authenticated), db: Session = Depends(get_db)):
    return account_service.update_account_profile(db, _user(db, current), payload.model_dump(exclude_unset=True))


@router.get("/export", summary="Download all personal data held about me (JSON)")
def export_data(current: CurrentUser = Depends(require_authenticated), db: Session = Depends(get_db)):
    return account_service.export_user_data(db, _user(db, current))


@router.post("/delete", status_code=status.HTTP_204_NO_CONTENT, summary="Permanently delete my account and data (requires password + confirm=DELETE)")
def delete_account(payload: DeleteAccountRequest, current: CurrentUser = Depends(require_authenticated), db: Session = Depends(get_db)):
    account_service.delete_account(db, _user(db, current), payload.password, payload.confirm)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
