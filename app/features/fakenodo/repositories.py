from splent_framework.repositories.BaseRepository import BaseRepository
from sqlalchemy import select

from app.features.fakenodo.models import FakenodoDeposition


class FakenodoRepository(BaseRepository):
    def __init__(self):
        super().__init__(FakenodoDeposition)

    def get_all(self) -> list[FakenodoDeposition]:
        stmt = select(FakenodoDeposition).order_by(FakenodoDeposition.id)
        return list(self.session.scalars(stmt).all())
