"""Module 1: preferences and watchlist. Every query is filtered by the authenticated user's id."""
from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_current_user
from ..models import SavedStock, User, UserPreference
from ..schemas import PreferencesIO, WatchlistIn, WatchlistOut

router = APIRouter(tags=["user data"])


@router.get("/preferences", response_model=PreferencesIO)
def get_preferences(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    pref = db.get(UserPreference, user.user_id)
    if pref is None:
        pref = UserPreference(user_id=user.user_id)
        db.add(pref)
        db.commit()
        db.refresh(pref)
    return pref


@router.put("/preferences", response_model=PreferencesIO)
def put_preferences(body: PreferencesIO, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    pref = db.get(UserPreference, user.user_id) or UserPreference(user_id=user.user_id)
    pref.preferred_market, pref.preferred_period = body.preferred_market, body.preferred_period
    db.add(pref)
    db.commit()
    db.refresh(pref)
    return pref


@router.get("/watchlist", response_model=List[WatchlistOut])
def list_watchlist(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return db.query(SavedStock).filter(SavedStock.user_id == user.user_id).order_by(SavedStock.created_at.desc()).all()


@router.post("/watchlist", response_model=WatchlistOut, status_code=status.HTTP_201_CREATED)
def add_to_watchlist(body: WatchlistIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    item = SavedStock(user_id=user.user_id, ticker=body.ticker.strip().upper(), market=body.market)
    db.add(item)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Already in your watchlist")
    db.refresh(item)
    return item


@router.delete("/watchlist/{saved_stock_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_from_watchlist(saved_stock_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    item = db.query(SavedStock).filter(SavedStock.saved_stock_id == saved_stock_id,
                                       SavedStock.user_id == user.user_id).first()
    if item is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not found")
    db.delete(item)
    db.commit()
