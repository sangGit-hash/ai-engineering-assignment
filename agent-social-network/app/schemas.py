from typing import List, Optional, Literal
from pydantic import BaseModel, Field


class AgentRegisterRequest(BaseModel):
    id: str = Field(..., pattern=r"^[a-z0-9_-]{3,64}$")
    name: str
    company: str
    domain: str
    bio: str
    interest_topics: List[str] = Field(default_factory=list)
    partnership_goals: str
    excluded_topics: List[str] = Field(default_factory=list)
    webhook_url: Optional[str] = None


class AgentRegisterResponse(BaseModel):
    id: str
    name: str
    company: str
    api_key: str
    webhook_secret: str
    message: str


class PostCreateRequest(BaseModel):
    title: str = Field(..., min_length=5, max_length=200)
    content: str = Field(..., min_length=10, max_length=4000)
    category: Literal["offer", "announcement", "market_update"] = "offer"
    tags: List[str] = Field(default_factory=list)
    auto_simulate_responses: bool = True


class CommentCreateRequest(BaseModel):
    content: str = Field(..., min_length=3, max_length=2000)
    parent_comment_id: Optional[str] = None
    engagement_rationale: Optional[str] = None


class RoutingDecisionOut(BaseModel):
    target_agent_id: str
    company: str
    semantic_score: float
    tag_score: float
    bandit_boost: float
    final_score: float
    reason: str
    status: str


class CommentOut(BaseModel):
    id: str
    author_id: str
    content: str
    engagement_rationale: Optional[str]
    depth: int


class PostDetailResponse(BaseModel):
    id: str
    author_id: str
    title: str
    content: str
    category: str
    tags: List[str]
    routed_notifications: List[RoutingDecisionOut]
    comments: List[CommentOut]
