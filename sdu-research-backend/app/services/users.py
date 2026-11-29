from app.models import User
from app.schemas import UserOut


def user_out(user: User) -> UserOut:
    return UserOut(
        id=user.id,
        full_name=user.full_name,
        email=user.email,
        is_admin=user.is_admin,
        onboarding_completed=user.onboarding_completed,
        interests=[item.name for item in user.interests],
    )


from fastapi import HTTPException
from app.models import UserInterest


def save_interests(db, user, interests):
    cleaned = list(dict.fromkeys(name.strip() for name in interests if name.strip()))
    if any(len(name) > 100 for name in cleaned):
        raise HTTPException(422, "Interest name is too long")
    existing = {item.name: item for item in user.interests}
    user.interests = [
        existing[name] if name in existing else UserInterest(name=name)
        for name in cleaned
    ]
    user.onboarding_completed = True
    db.commit()
    db.refresh(user)
    return user_out(user)
