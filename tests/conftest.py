import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.db import get_db
from app.main import app
from app.models.base import Base
from app.models.entities import Campaign, KocProfile, Role, Team, User
from app.security.passwords import hash_password


@pytest.fixture()
def db_session():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False)
    session = TestingSessionLocal()
    seed_test_data(session)

    def override_get_db():
        try:
            yield session
        finally:
            pass

    app.dependency_overrides[get_db] = override_get_db
    try:
        yield session
    finally:
        app.dependency_overrides.clear()
        session.close()
        Base.metadata.drop_all(bind=engine)


@pytest.fixture()
def client(db_session):
    return TestClient(app, raise_server_exceptions=False)


def seed_test_data(db):
    booker_role = Role(name="booker")
    manager_role = Role(name="manager")
    admin_role = Role(name="admin")
    other_team = Team(name="Other Team")
    team = Team(name="Growth Team")
    db.add_all([booker_role, manager_role, admin_role, team, other_team])
    db.flush()
    db.add_all(
        [
            User(
                email="booker@xcap.test",
                full_name="Booker",
                password_hash=hash_password("password123"),
                role_id=booker_role.id,
                team_id=team.id,
            ),
            User(
                email="other@xcap.test",
                full_name="Peer Booker",
                password_hash=hash_password("password123"),
                role_id=booker_role.id,
                team_id=team.id,
            ),
            User(
                email="outside@xcap.test",
                full_name="Other Booker",
                password_hash=hash_password("password123"),
                role_id=booker_role.id,
                team_id=other_team.id,
            ),
            User(
                email="manager@xcap.test",
                full_name="Manager",
                password_hash=hash_password("password123"),
                role_id=manager_role.id,
                team_id=team.id,
            ),
            User(
                email="admin@xcap.test",
                full_name="Admin",
                password_hash=hash_password("password123"),
                role_id=admin_role.id,
                team_id=None,
            ),
            KocProfile(display_name="Linh Beauty", tier="A", benchmark_price=10000000),
            KocProfile(display_name="Nam Foodie", tier="B", benchmark_price=5000000),
            Campaign(name="Summer Launch", budget=100000000),
        ]
    )
    db.commit()


@pytest.fixture()
def ids(db_session):
    return {
        "booker": db_session.scalar(select(User).where(User.email == "booker@xcap.test")).id,
        "other": db_session.scalar(select(User).where(User.email == "other@xcap.test")).id,
        "outside": db_session.scalar(select(User).where(User.email == "outside@xcap.test")).id,
        "manager": db_session.scalar(select(User).where(User.email == "manager@xcap.test")).id,
        "koc": db_session.scalar(select(KocProfile).where(KocProfile.display_name == "Linh Beauty")).id,
        "campaign": db_session.scalar(select(Campaign).where(Campaign.name == "Summer Launch")).id,
    }


def login(client: TestClient, email: str) -> dict[str, str]:
    response = client.post("/auth/login", json={"email": email, "password": "password123"})
    assert response.status_code == 200, response.text
    token = response.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}
