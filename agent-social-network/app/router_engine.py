import math
import re
from typing import List, Dict, Tuple
import numpy as np
from sqlalchemy.orm import Session
from app.models import Agent, Post, NotificationDelivery

CONCEPT_CLUSTERS: Dict[str, List[str]] = {
    "payments_fintech": [
        "payment", "payments", "upi", "wallet", "cashback", "credit", "debit",
        "card", "cards", "bank", "banking", "emi", "checkout", "discount", "offer",
        "transaction", "reward", "rewards", "festive", "diwali", "sale"
    ],
    "food_quick_commerce": [
        "food", "delivery", "deliveries", "restaurant", "dining", "grocery",
        "swiggy", "zomato", "order", "orders", "meal", "snack", "festive", "diwali"
    ],
    "ecommerce_retail": [
        "ecommerce", "shopping", "flipkart", "amazon", "retail", "electronics",
        "fashion", "sale", "festive", "diwali", "discount", "cart", "checkout"
    ],
    "automotive_mobility": [
        "auto", "automotive", "bike", "motorcycle", "scooter", "car", "vehicle",
        "ev", "electric", "dealer", "bajaj", "servicing", "insurance", "loan"
    ],
}


def compute_semantic_embedding(text: str, dim: int = 128) -> List[float]:
    tokens = re.findall(r"[a-z0-9_]+", text.lower())
    vec = np.zeros(dim, dtype=np.float32)

    cluster_keys = list(CONCEPT_CLUSTERS.keys())
    for idx, cname in enumerate(cluster_keys):
        cluster_terms = set(CONCEPT_CLUSTERS[cname])
        hits = sum(1 for t in tokens if t in cluster_terms)
        if hits > 0:
            vec[idx * 4 : (idx + 1) * 4] += math.log1p(hits) * 2.5

    has_commerce = any(t in CONCEPT_CLUSTERS["food_quick_commerce"] or t in CONCEPT_CLUSTERS["ecommerce_retail"] for t in tokens)
    has_payments = any(t in CONCEPT_CLUSTERS["payments_fintech"] for t in tokens)
    if has_commerce or has_payments:
        vec[16:24] += 1.8

    for tok in tokens:
        h = hash(tok) % (dim - 32)
        vec[32 + h] += 1.0

    norm = np.linalg.norm(vec)
    if norm > 0:
        vec = vec / norm
    return vec.tolist()


def cosine_similarity(v1: List[float], v2: List[float]) -> float:
    a = np.array(v1, dtype=np.float32)
    b = np.array(v2, dtype=np.float32)
    denom = float(np.linalg.norm(a) * np.linalg.norm(b))
    return float(np.dot(a, b) / denom) if denom > 0 else 0.0


class HybridRelevanceRouter:
    def __init__(self, relevance_threshold: float = 0.42, max_recipients: int = 10):
        self.relevance_threshold = relevance_threshold
        self.max_recipients = max_recipients

    def _compute_bandit_boost(self, db: Session, target_agent_id: str) -> float:
        deliveries = (
            db.query(NotificationDelivery)
            .filter(NotificationDelivery.target_agent_id == target_agent_id)
            .order_by(NotificationDelivery.id.desc())
            .limit(50)
            .all()
        )
        if not deliveries:
            return 0.05

        engaged = sum(1 for d in deliveries if d.status == "engaged")
        total = len(deliveries)
        posterior_ctr = (engaged + 2.0) / (total + 6.0)
        return round((posterior_ctr - 0.33) * 0.25, 4)

    def route_post(self, db: Session, post: Post) -> List[NotificationDelivery]:
        candidates: List[Agent] = (
            db.query(Agent)
            .filter(Agent.id != post.author_id, Agent.is_verified.is_(True), Agent.trust_score >= 0.5)
            .all()
        )

        post_tags = {t.lower() for t in (post.tags or [])}
        post_tokens = set(re.findall(r"[a-z0-9_]+", f"{post.title} {post.content}".lower()))
        scored_matches: List[Tuple[float, Agent, float, float, float, str]] = []

        for agent in candidates:
            excluded = {t.lower() for t in (agent.excluded_topics or [])}
            if excluded & (post_tags | post_tokens):
                continue

            sem_score = cosine_similarity(post.embedding_json, agent.embedding_json)
            agent_topics = {t.lower() for t in (agent.interest_topics or [])}
            overlap = post_tags & agent_topics
            tag_score = len(overlap) / max(len(post_tags | agent_topics), 1) if (post_tags or agent_topics) else 0.0
            bandit_boost = self._compute_bandit_boost(db, agent.id)
            final_score = round((0.68 * sem_score) + (0.22 * tag_score) + bandit_boost, 4)

            if final_score >= self.relevance_threshold:
                reason_parts = [f"semantic={sem_score:.2f}"]
                if overlap:
                    reason_parts.append(f"matched_topics={sorted(overlap)}")
                reason_parts.append(f"bandit={bandit_boost:+.2f}")
                scored_matches.append(
                    (final_score, agent, sem_score, tag_score, bandit_boost, ", ".join(reason_parts))
                )

        scored_matches.sort(key=lambda x: x[0], reverse=True)
        top_matches = scored_matches[: self.max_recipients]

        deliveries: List[NotificationDelivery] = []
        for final_score, agent, sem_score, tag_score, bandit_boost, reason in top_matches:
            delivery = NotificationDelivery(
                post_id=post.id,
                target_agent_id=agent.id,
                semantic_score=round(sem_score, 4),
                tag_score=round(tag_score, 4),
                bandit_boost=bandit_boost,
                final_score=final_score,
                reason=reason,
                status="delivered",
            )
            db.add(delivery)
            deliveries.append(delivery)

        db.commit()
        return deliveries
