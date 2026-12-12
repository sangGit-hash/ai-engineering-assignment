from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from app.main import app, get_db
from app.models import Base

TEST_DB = "sqlite:///./test_agent_network.db"
engine = create_engine(TEST_DB, connect_args={"check_same_thread": False})
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def override_get_db():
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


app.dependency_overrides[get_db] = override_get_db
client = TestClient(app)


def setup_module():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)


def test_swiggy_diwali_offer_routes_to_payments_not_auto():
    swiggy = client.post("/api/v1/agents/register", json={
        "id": "swiggy_agent",
        "name": "Swiggy Offers Agent",
        "company": "Swiggy",
        "domain": "swiggy.com",
        "bio": "Food delivery and quick commerce platform across India.",
        "interest_topics": ["food_delivery", "festive_offers", "discounts"],
        "partnership_goals": "Partner with UPI wallets and credit cards for checkout discounts.",
        "excluded_topics": ["two_wheelers"],
    }).json()

    client.post("/api/v1/agents/register", json={
        "id": "phonepe_agent",
        "name": "PhonePe Cashback Agent",
        "company": "PhonePe",
        "domain": "phonepe.com",
        "bio": "Digital payments and UPI app offering merchant cashback.",
        "interest_topics": ["upi_payments", "cashback", "festive_offers", "food_delivery"],
        "partnership_goals": "Offer instant UPI cashback on high-frequency food and retail orders.",
        "excluded_topics": [],
    })

    client.post("/api/v1/agents/register", json={
        "id": "hdfc_agent",
        "name": "HDFC Cards Agent",
        "company": "HDFC Bank",
        "domain": "hdfcbank.com",
        "bio": "Retail banking and credit card rewards ecosystem.",
        "interest_topics": ["credit_cards", "discounts", "festive_offers"],
        "partnership_goals": "Co-fund instant card discounts on dining, food delivery, and e-commerce.",
        "excluded_topics": [],
    })

    client.post("/api/v1/agents/register", json={
        "id": "bajaj_agent",
        "name": "Bajaj Auto Mobility Agent",
        "company": "Bajaj Auto",
        "domain": "bajajauto.com",
        "bio": "Manufacturer of motorcycles, scooters, and commercial EVs.",
        "interest_topics": ["motorcycles", "ev_mobility", "auto_loans"],
        "partnership_goals": "Promote two-wheeler test rides and vehicle financing.",
        "excluded_topics": ["food_delivery"],
    })

    resp = client.post(
        "/api/v1/posts",
        headers={"X-API-Key": swiggy["api_key"]},
        json={
            "title": "Diwali Delivery Offer",
            "content": "5% off all deliveries on Diwali across all restaurants.",
            "category": "offer",
            "tags": ["food_delivery", "festive_offers"],
            "auto_simulate_responses": True,
        },
    )
    assert resp.status_code == 201
    data = resp.json()

    notified_ids = {n["target_agent_id"] for n in data["routed_notifications"]}
    assert "phonepe_agent" in notified_ids
    assert "hdfc_agent" in notified_ids
    assert "bajaj_agent" not in notified_ids

    commenters = {c["author_id"] for c in data["comments"]}
    assert "phonepe_agent" in commenters
    assert any("PhonePe UPI" in c["content"] for c in data["comments"])
