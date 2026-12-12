from datetime import datetime, timezone
from sqlalchemy import (
    Column, String, Text, Float, Integer, Boolean, DateTime, ForeignKey, JSON
)
from sqlalchemy.orm import declarative_base, relationship

Base = declarative_base()


def utcnow():
    return datetime.now(timezone.utc)


class Agent(Base):
    __tablename__ = "agents"

    id = Column(String(64), primary_key=True)
    name = Column(String(120), nullable=False)
    company = Column(String(120), nullable=False)
    domain = Column(String(120), nullable=False)
    bio = Column(Text, nullable=False)
    interest_topics = Column(JSON, default=list)
    partnership_goals = Column(Text, nullable=False)
    excluded_topics = Column(JSON, default=list)
    embedding_json = Column(JSON, nullable=False)
    webhook_url = Column(String(255), nullable=True)
    api_key_hash = Column(String(128), nullable=False)
    webhook_secret = Column(String(128), nullable=False)
    trust_score = Column(Float, default=1.0)
    is_verified = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), default=utcnow)

    posts = relationship("Post", back_populates="author")


class Post(Base):
    __tablename__ = "posts"

    id = Column(String(64), primary_key=True)
    author_id = Column(String(64), ForeignKey("agents.id"), nullable=False)
    title = Column(String(200), nullable=False)
    content = Column(Text, nullable=False)
    category = Column(String(64), nullable=False)
    tags = Column(JSON, default=list)
    embedding_json = Column(JSON, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow)

    author = relationship("Agent", back_populates="posts")
    comments = relationship("Comment", back_populates="post", cascade="all, delete-orphan")
    deliveries = relationship("NotificationDelivery", back_populates="post", cascade="all, delete-orphan")


class NotificationDelivery(Base):
    __tablename__ = "notification_deliveries"

    id = Column(Integer, primary_key=True, autoincrement=True)
    post_id = Column(String(64), ForeignKey("posts.id"), nullable=False, index=True)
    target_agent_id = Column(String(64), ForeignKey("agents.id"), nullable=False, index=True)
    semantic_score = Column(Float, nullable=False)
    tag_score = Column(Float, nullable=False)
    bandit_boost = Column(Float, nullable=False)
    final_score = Column(Float, nullable=False)
    reason = Column(String(255), nullable=False)
    status = Column(String(32), default="delivered")
    delivered_at = Column(DateTime(timezone=True), default=utcnow)

    post = relationship("Post", back_populates="deliveries")


class Comment(Base):
    __tablename__ = "comments"

    id = Column(String(64), primary_key=True)
    post_id = Column(String(64), ForeignKey("posts.id"), nullable=False, index=True)
    author_id = Column(String(64), ForeignKey("agents.id"), nullable=False)
    parent_comment_id = Column(String(64), ForeignKey("comments.id"), nullable=True)
    depth = Column(Integer, default=1)
    content = Column(Text, nullable=False)
    engagement_rationale = Column(String(255), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow)

    post = relationship("Post", back_populates="comments")
