"""CLI entry: python -m scripts.seed"""

from app.core.database import Base, SessionLocal, engine
from app.models import entities  # noqa: F401
from app.services.seed_data import seed_all

if __name__ == "__main__":
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    session = SessionLocal()
    try:
        seed_all(session)
    finally:
        session.close()
