from datetime import datetime, timezone

from sqlalchemy import (JSON, Column, DateTime, ForeignKey, Integer, String, Text,
                        UniqueConstraint)
from sqlalchemy.orm import relationship

from .database import Base


def utcnow():
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"
    user_id = Column(Integer, primary_key=True)
    email = Column(String(255), unique=True, index=True, nullable=False)
    password_hash = Column(String(255), nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    preferences = relationship("UserPreference", uselist=False, back_populates="user")


class UserPreference(Base):
    """Module 1: preferred market and analysis period (not in the original schema)."""
    __tablename__ = "user_preferences"
    user_id = Column(Integer, ForeignKey("users.user_id"), primary_key=True)
    preferred_market = Column(String(10), default="NSE", nullable=False)   # NSE | BSE | US
    preferred_period = Column(String(10), default="1y", nullable=False)    # 6mo | 1y | 2y | 5y

    user = relationship("User", back_populates="preferences")


class ResearchTask(Base):
    __tablename__ = "research_tasks"
    task_id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.user_id"), index=True, nullable=False)
    ticker = Column(String(30), nullable=False)
    market = Column(String(10), nullable=False)
    requested_period = Column(String(10), nullable=False)
    status = Column(String(20), default="running", nullable=False)  # running|completed|partial|failed
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    completed_at = Column(DateTime(timezone=True), nullable=True)

    results = relationship("AgentResult", back_populates="task", cascade="all, delete-orphan")


class AgentResult(Base):
    __tablename__ = "agent_results"
    result_id = Column(Integer, primary_key=True)
    task_id = Column(Integer, ForeignKey("research_tasks.task_id"), index=True, nullable=False)
    agent_name = Column(String(30), nullable=False)
    status = Column(String(20), nullable=False)  # completed | failed
    output_json = Column(JSON, nullable=True)
    error_message = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    task = relationship("ResearchTask", back_populates="results")


class SourceDocument(Base):
    """Module 2: data provenance. Every fetch records where data came from and when.

    Differences from the project document: task_id is nullable (market data can be
    fetched before a task exists); user_id, ticker, market and meta were added.
    """
    __tablename__ = "source_documents"
    source_id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.user_id"), index=True, nullable=True)
    task_id = Column(Integer, ForeignKey("research_tasks.task_id"), index=True, nullable=True)
    ticker = Column(String(30), index=True)
    market = Column(String(10))
    source_type = Column(String(30), nullable=False)  # price_data | profile | financials | news
    title = Column(String(500))
    source_url = Column(String(1000))
    published_at = Column(DateTime(timezone=True), nullable=True)
    retrieved_at = Column(DateTime(timezone=True), nullable=False)
    content_hash = Column(String(64))
    meta = Column(JSON)  # provider, date_from, date_to, row_count, status, error, issues


class ResearchReport(Base):
    """Created for schema completeness; report generation is a later module."""
    __tablename__ = "research_reports"
    report_id = Column(Integer, primary_key=True)
    task_id = Column(Integer, ForeignKey("research_tasks.task_id"), index=True, nullable=False)
    report_content = Column(Text)
    summary = Column(Text)
    limitations = Column(Text)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class SavedStock(Base):
    __tablename__ = "saved_stocks"
    __table_args__ = (UniqueConstraint("user_id", "ticker", "market", name="uq_saved_user_ticker_market"),)
    saved_stock_id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.user_id"), index=True, nullable=False)
    ticker = Column(String(30), nullable=False)
    market = Column(String(10), nullable=False, default="NSE")
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
