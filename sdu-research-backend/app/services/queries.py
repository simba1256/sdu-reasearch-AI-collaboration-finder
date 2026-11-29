from app.models import ResearchQuery


def save_query(db, user_id, text):
    query = ResearchQuery(user_id=user_id, text=text)
    db.add(query)
    db.commit()
    db.refresh(query)
    return query
