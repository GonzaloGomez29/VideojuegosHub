from datetime import datetime, timezone

from app import db

DOI_PREFIX = "10.5072/fakenodo"


def build_doi(record_id: int) -> str:
    """DOI of a fakenodo record: ``10.5072/fakenodo.<id>`` (10.5072 is the DataCite test prefix)."""
    return f"{DOI_PREFIX}.{record_id}"


class FakenodoDeposition(db.Model):
    """A deposition stored by fakenodo.

    Kept in a table rather than in memory so depositions survive the restarts
    of the development server and are shared by every worker.

    Uploaded files are not kept, only their descriptors (name, size, checksum).
    """

    __tablename__ = "fakenodo_deposition"

    id = db.Column(db.Integer, primary_key=True)
    conceptrecid = db.Column(db.Integer, nullable=True)
    doi = db.Column(db.String(120), nullable=True)
    conceptdoi = db.Column(db.String(120), nullable=True)
    state = db.Column(db.String(20), nullable=False, default="unsubmitted")
    # ``metadata`` is reserved by SQLAlchemy's declarative base.
    deposition_metadata = db.Column(db.JSON, nullable=False, default=dict)
    files = db.Column(db.JSON, nullable=False, default=list)
    created_at = db.Column(db.DateTime, nullable=False, default=lambda: datetime.now(timezone.utc))

    @property
    def is_published(self) -> bool:
        return self.state == "done"

    def __repr__(self):
        return f"FakenodoDeposition<{self.id}>"
