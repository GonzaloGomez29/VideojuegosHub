import hashlib
import uuid

from splent_framework.services.BaseService import BaseService

from app.features.fakenodo.models import FakenodoDeposition, build_doi
from app.features.fakenodo.repositories import FakenodoRepository


class FakenodoError(Exception):
    """An error answered to the client as ``{"status": <code>, "message": "..."}``."""

    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status
        self.message = message


class FakenodoService(BaseService):
    def __init__(self):
        super().__init__(FakenodoRepository())

    def list_depositions(self) -> list[FakenodoDeposition]:
        return self.repository.get_all()

    def get_deposition(self, deposition_id: int) -> FakenodoDeposition:
        deposition = self.repository.get_by_id(deposition_id)
        if deposition is None:
            raise FakenodoError(404, f"Deposition {deposition_id} not found")
        return deposition

    def create_deposition(self, metadata) -> FakenodoDeposition:
        if not isinstance(metadata, dict):
            raise FakenodoError(400, "Missing or invalid 'metadata' object")

        deposition = self.repository.create(commit=False, deposition_metadata=metadata, files=[])
        # uvlhub only uploads files and publishes when the creation response
        # carries a conceptrecid, so it is set from the start. The first
        # version of a record is its own concept.
        deposition.conceptrecid = deposition.id
        self.repository.session.commit()
        return deposition

    def delete_deposition(self, deposition_id: int) -> None:
        self.get_deposition(deposition_id)
        self.repository.delete(deposition_id)

    def upload_file(self, deposition_id: int, name: str, content: bytes) -> dict:
        deposition = self.get_deposition(deposition_id)
        if not name:
            raise FakenodoError(400, "Missing file name")

        file_descriptor = {
            "id": str(uuid.uuid4()),
            "filename": name,
            "filesize": len(content),
            "checksum": hashlib.md5(content).hexdigest(),
        }
        # Reassign the list: SQLAlchemy does not track in-place changes to JSON columns.
        deposition.files = [*deposition.files, file_descriptor]
        self.repository.session.commit()
        return file_descriptor

    def publish(self, deposition_id: int) -> FakenodoDeposition:
        deposition = self.get_deposition(deposition_id)
        if not deposition.files:
            raise FakenodoError(400, "A deposition must have at least one file to be published")

        deposition.state = "done"
        deposition.doi = build_doi(deposition.id)
        deposition.conceptdoi = build_doi(deposition.conceptrecid)
        self.repository.session.commit()
        return deposition
