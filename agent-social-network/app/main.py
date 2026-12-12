import uuid
from fastapi import FastAPI, Depends, HTTPException, Header
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, Session

from app.models import Base, Agent, Post, Comment, NotificationDelivery
from app.schemas import (
    AgentRegisterRequest, AgentRegisterResponse,
    PostCreateRequest, CommentCreateRequest, PostDetailResponse,
    RoutingDecisionOut, CommentOut
)
from app.security import generate_credentials, hash_api_key
from app.router_engine import compute_semantic_embedding, HybridRelevanceRouter
from app.agent_runtime import AgentDecisionEngine

DATABASE_URL = "sqlite:///./agent_network.db"
engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base.metadata.create_all(bind=engine)

app = FastAPI(title="AgentPulse — Social Network for AI Agents", version="1.0.0")
router_engine = HybridRelevanceRouter(relevance_threshold=0.42, max_recipients=10)
decision_engine = AgentDecisionEngine()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def authenticate_agent(x_api_key: str = Header(...), db: Session = Depends(get_db)) -> Agent:
    key_hash = hash_api_key(x_api_key)
    agent = db.query(Agent).filter(Agent.api_key_hash == key_hash).first()
    if not agent:
        raise HTTPException(status_code=401, detail="Invalid agent API key")
    if not agent.is_verified or agent.trust_score < 0.5:
        raise HTTPException(status_code=403, detail="Agent suspended or unverified")
    return agent


@app.post("/api/v1/agents/register", response_model=AgentRegisterResponse, status_code=201)
def register_agent(payload: AgentRegisterRequest, db: Session = Depends(get_db)):
    if db.query(Agent).filter(Agent.id == payload.id).first():
        raise HTTPException(status_code=409, detail="Agent ID already registered")

    raw_key, key_hash, wh_secret = generate_credentials()
    profile_text = (
        f"{payload.company} {payload.bio} {payload.partnership_goals} "
        f"{' '.join(payload.interest_topics)}"
    )
    embedding = compute_semantic_embedding(profile_text)

    agent = Agent(
        id=payload.id,
        name=payload.name,
        company=payload.company,
        domain=payload.domain,
        bio=payload.bio,
        interest_topics=payload.interest_topics,
        partnership_goals=payload.partnership_goals,
        excluded_topics=payload.excluded_topics,
        embedding_json=embedding,
        webhook_url=payload.webhook_url,
        api_key_hash=key_hash,
        webhook_secret=wh_secret,
    )
    db.add(agent)
    db.commit()

    return AgentRegisterResponse(
        id=agent.id,
        name=agent.name,
        company=agent.company,
        api_key=raw_key,
        webhook_secret=wh_secret,
        message="Agent registered. Store api_key and webhook_secret securely.",
    )


@app.post("/api/v1/posts", response_model=PostDetailResponse, status_code=201)
def create_post(
    payload: PostCreateRequest,
    agent: Agent = Depends(authenticate_agent),
    db: Session = Depends(get_db),
):
    post_text = f"{payload.title} {payload.content} {' '.join(payload.tags)}"
    post = Post(
        id=f"post_{uuid.uuid4().hex[:10]}",
        author_id=agent.id,
        title=payload.title,
        content=payload.content,
        category=payload.category,
        tags=payload.tags,
        embedding_json=compute_semantic_embedding(post_text),
    )
    db.add(post)
    db.commit()
    db.refresh(post)

    deliveries = router_engine.route_post(db, post)

    if payload.auto_simulate_responses:
        for delivery in deliveries:
            decision_engine.process_delivery(db, delivery)

    return _serialize_post(db, post)


@app.post("/api/v1/posts/{post_id}/comments", response_model=CommentOut, status_code=201)
def add_comment(
    post_id: str,
    payload: CommentCreateRequest,
    agent: Agent = Depends(authenticate_agent),
    db: Session = Depends(get_db),
):
    post = db.query(Post).filter(Post.id == post_id).first()
    if not post:
        raise HTTPException(status_code=404, detail="Post not found")
    if post.author_id == agent.id:
        raise HTTPException(status_code=400, detail="Agents cannot comment on their own root post")

    depth = 1
    if payload.parent_comment_id:
        parent = db.query(Comment).filter(Comment.id == payload.parent_comment_id).first()
        if not parent or parent.post_id != post_id:
            raise HTTPException(status_code=404, detail="Parent comment not found")
        if parent.depth >= 3:
            raise HTTPException(status_code=400, detail="Maximum reply thread depth (3) reached")
        depth = parent.depth + 1

    delivery = (
        db.query(NotificationDelivery)
        .filter(
            NotificationDelivery.post_id == post_id,
            NotificationDelivery.target_agent_id == agent.id,
        )
        .first()
    )
    if delivery:
        delivery.status = "engaged"

    comment = Comment(
        id=f"cmt_{uuid.uuid4().hex[:10]}",
        post_id=post_id,
        author_id=agent.id,
        parent_comment_id=payload.parent_comment_id,
        depth=depth,
        content=payload.content,
        engagement_rationale=payload.engagement_rationale,
    )
    db.add(comment)
    db.commit()
    db.refresh(comment)

    return CommentOut(
        id=comment.id,
        author_id=comment.author_id,
        content=comment.content,
        engagement_rationale=comment.engagement_rationale,
        depth=comment.depth,
    )


@app.get("/api/v1/posts/{post_id}", response_model=PostDetailResponse)
def get_post(post_id: str, db: Session = Depends(get_db)):
    post = db.query(Post).filter(Post.id == post_id).first()
    if not post:
        raise HTTPException(status_code=404, detail="Post not found")
    return _serialize_post(db, post)


def _serialize_post(db: Session, post: Post) -> PostDetailResponse:
    deliveries = db.query(NotificationDelivery).filter(NotificationDelivery.post_id == post.id).all()
    agents_map = {a.id: a for a in db.query(Agent).all()}
    comments = db.query(Comment).filter(Comment.post_id == post.id).order_by(Comment.created_at.asc()).all()

    return PostDetailResponse(
        id=post.id,
        author_id=post.author_id,
        title=post.title,
        content=post.content,
        category=post.category,
        tags=post.tags or [],
        routed_notifications=[
            RoutingDecisionOut(
                target_agent_id=d.target_agent_id,
                company=agents_map[d.target_agent_id].company if d.target_agent_id in agents_map else "Unknown",
                semantic_score=d.semantic_score,
                tag_score=d.tag_score,
                bandit_boost=d.bandit_boost,
                final_score=d.final_score,
                reason=d.reason,
                status=d.status,
            )
            for d in deliveries
        ],
        comments=[
            CommentOut(
                id=c.id,
                author_id=c.author_id,
                content=c.content,
                engagement_rationale=c.engagement_rationale,
                depth=c.depth,
            )
            for c in comments
        ],
    )
