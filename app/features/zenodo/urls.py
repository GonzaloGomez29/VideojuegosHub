import os
from urllib.parse import SplitResult, urlsplit

from flask import has_request_context, url_for

DEPOSITIONS_PATH = "/deposit/depositions"
FAKENODO_API_PATH = "/fakenodo/api"


def get_api_base() -> SplitResult:
    default_host = "zenodo.org" if os.getenv("FLASK_ENV") == "production" else "sandbox.zenodo.org"
    url = urlsplit(os.getenv("ZENODO_API_URL") or f"https://{default_host}/api")
    path = url.path.rstrip("/").removesuffix(DEPOSITIONS_PATH)
    return url._replace(path=path, query="", fragment="")


def is_fakenodo(api_base: SplitResult) -> bool:
    return api_base.path.endswith(FAKENODO_API_PATH)


def get_zenodo_record_url(record_id: int) -> str:
    api_base = get_api_base()
    if is_fakenodo(api_base):
        # Compose uses web:5000 internally. The Flask route is also served by nginx.
        if api_base.netloc == "web:5000" and api_base.path == FAKENODO_API_PATH and has_request_context():
            return url_for("fakenodo.view_record", deposition_id=record_id, _external=True)
        records_base = api_base.path
    else:
        records_base = api_base.path.removesuffix("/api")
    return api_base._replace(path=f"{records_base}/records/{record_id}").geturl()
