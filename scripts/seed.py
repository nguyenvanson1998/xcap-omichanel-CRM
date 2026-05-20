from sqlalchemy import select

from app.core.db import SessionLocal
from app.models.entities import Campaign, KocProfile, Role, Team, User
from app.security.passwords import hash_password


def upsert_role(db, name: str) -> Role:
    role = db.scalar(select(Role).where(Role.name == name))
    if role is None:
        role = Role(name=name)
        db.add(role)
        db.flush()
    return role


def upsert_team(db, name: str) -> Team:
    team = db.scalar(select(Team).where(Team.name == name))
    if team is None:
        team = Team(name=name)
        db.add(team)
        db.flush()
    return team


def upsert_user(db, *, email: str, full_name: str, password: str, role: Role, team: Team | None) -> User:
    user = db.scalar(select(User).where(User.email == email))
    if user is None:
        user = User(
            email=email,
            full_name=full_name,
            password_hash=hash_password(password),
            role_id=role.id,
            team_id=team.id if team else None,
        )
        db.add(user)
    else:
        user.full_name = full_name
        user.role_id = role.id
        user.team_id = team.id if team else None
    db.flush()
    return user


def main() -> None:
    db = SessionLocal()
    try:
        booker_role = upsert_role(db, "booker")
        senior_role = upsert_role(db, "senior_booker")
        manager_role = upsert_role(db, "manager")
        admin_role = upsert_role(db, "admin")

        growth_team = upsert_team(db, "Growth Booking")
        other_team = upsert_team(db, "Other Booking")

        upsert_user(
            db,
            email="booker@xcap.test",
            full_name="Binh Booker",
            password="password123",
            role=booker_role,
            team=growth_team,
        )
        upsert_user(
            db,
            email="senior@xcap.test",
            full_name="Sang Senior Booker",
            password="password123",
            role=senior_role,
            team=growth_team,
        )
        upsert_user(
            db,
            email="manager@xcap.test",
            full_name="Mai Manager",
            password="password123",
            role=manager_role,
            team=growth_team,
        )
        upsert_user(
            db,
            email="other-booker@xcap.test",
            full_name="Oanh Other Booker",
            password="password123",
            role=booker_role,
            team=other_team,
        )
        upsert_user(
            db,
            email="admin@xcap.test",
            full_name="An Admin",
            password="password123",
            role=admin_role,
            team=None,
        )

        if db.scalar(select(KocProfile).where(KocProfile.display_name == "Linh Beauty")) is None:
            db.add(KocProfile(display_name="Linh Beauty", tier="A", benchmark_price=10000000))
        if db.scalar(select(KocProfile).where(KocProfile.display_name == "Nam Foodie")) is None:
            db.add(KocProfile(display_name="Nam Foodie", tier="B", benchmark_price=5000000))
        if db.scalar(select(Campaign).where(Campaign.name == "Summer Launch")) is None:
            db.add(Campaign(name="Summer Launch", budget=500000000))

        db.commit()
        print("Seed data created. Demo password for all users: password123")
    finally:
        db.close()


if __name__ == "__main__":
    main()

