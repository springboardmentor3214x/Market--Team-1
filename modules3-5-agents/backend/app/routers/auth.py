from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session
from ..database import get_db
from ..deps import get_current_user
from ..models import SavedStock, User
from ..schemas import Credentials, PreferencesIn, TokenOut, UserOut, WatchlistIn, WatchlistOut
from ..security import create_access_token, hash_password, verify_password

router = APIRouter(tags=["auth & workspace"])


@router.post("/auth/register", response_model=UserOut, status_code=201)
def register(body: Credentials, db: Session = Depends(get_db)):
    email = body.email.lower()
    if db.scalar(select(User).where(User.email == email)):
        raise HTTPException(status.HTTP_409_CONFLICT, "An account with this email already exists")
    user = User(email=email, password_hash=hash_password(body.password))
    db.add(user)
    db.commit()
    return user


@router.post("/auth/login", response_model=TokenOut)
def login(body: Credentials, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == body.email.lower()))
    # Same message for unknown email and wrong password: don't reveal which accounts exist
    if user is None or not verify_password(body.password, user.password_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Incorrect email or password")
    return TokenOut(access_token=create_access_token(user.user_id))


@router.get("/auth/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return user


@router.put("/users/preferences", response_model=UserOut)
def set_preferences(body: PreferencesIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    user.preferred_market = body.preferred_market
    user.preferred_period = body.preferred_period
    db.add(user)
    db.commit()
    return user


@router.get("/watchlist", response_model=list[WatchlistOut])
def list_watchlist(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return db.scalars(
        select(SavedStock).where(SavedStock.user_id == user.user_id).order_by(SavedStock.created_at.desc())
    ).all()


@router.post("/watchlist", response_model=WatchlistOut, status_code=201)
def add_to_watchlist(body: WatchlistIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    ticker = body.ticker.upper()
    if db.scalar(select(SavedStock).where(SavedStock.user_id == user.user_id, SavedStock.ticker == ticker)):
        raise HTTPException(status.HTTP_409_CONFLICT, f"{ticker} is already in your watchlist")
    item = SavedStock(user_id=user.user_id, ticker=ticker, name=body.name, market=body.market)
    db.add(item)
    db.commit()
    return item


@router.delete("/watchlist/{ticker}", status_code=204)
def remove_from_watchlist(ticker: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    item = db.scalar(
        select(SavedStock).where(SavedStock.user_id == user.user_id, SavedStock.ticker == ticker.upper())
    )
    if not item:
        raise HTTPException(404, "Stock not in your watchlist")
    db.delete(item)
    db.commit()
