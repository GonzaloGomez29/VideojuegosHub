"""Zenodo-compatible deposition endpoints, mounted under ``/fakenodo/api``.

No access token is required: an ``access_token`` query parameter, as uvlhub
sends to Zenodo, is accepted and ignored.
"""

from flask import Response, jsonify, render_template, request, url_for

from app.features.fakenodo import fakenodo_bp
from app.features.fakenodo.models import FakenodoDeposition
from app.features.fakenodo.services import FakenodoError, FakenodoService

fakenodo_service = FakenodoService()


@fakenodo_bp.errorhandler(FakenodoError)
def handle_fakenodo_error(error: FakenodoError):
    return jsonify({"status": error.status, "message": error.message}), error.status


def serialize_deposition(deposition: FakenodoDeposition) -> dict:
    deposition_id = deposition.id
    return {
        "id": deposition_id,
        "conceptrecid": deposition.conceptrecid,
        "doi": deposition.doi,
        "conceptdoi": deposition.conceptdoi,
        "state": deposition.state,
        "submitted": deposition.is_published,
        "metadata": deposition.deposition_metadata,
        "files": deposition.files,
        "created": deposition.created_at.isoformat(),
        "links": {
            "self": url_for("fakenodo.get_deposition", deposition_id=deposition_id, _external=True),
            "files": url_for("fakenodo.upload_file", deposition_id=deposition_id, _external=True),
            "publish": url_for("fakenodo.publish_deposition", deposition_id=deposition_id, _external=True),
            "newversion": url_for("fakenodo.create_new_version", deposition_id=deposition_id, _external=True),
            "latest_draft": url_for("fakenodo.get_deposition", deposition_id=deposition_id, _external=True),
            "html": url_for("fakenodo.view_record", deposition_id=deposition_id, _external=True),
        },
    }


@fakenodo_bp.route("", methods=["POST"])
@fakenodo_bp.route("/", methods=["POST"])
def create_deposition():
    body = request.get_json(silent=True)
    if body is None:
        body = {}
    elif not isinstance(body, dict):
        raise FakenodoError(400, "Request body must be a JSON object")
    deposition = fakenodo_service.create_deposition(body.get("metadata"))
    return jsonify(serialize_deposition(deposition)), 201


@fakenodo_bp.route("", methods=["GET"])
@fakenodo_bp.route("/", methods=["GET"])
def list_depositions():
    return jsonify([serialize_deposition(d) for d in fakenodo_service.list_depositions()]), 200


@fakenodo_bp.route("/<int:deposition_id>", methods=["GET"])
def get_deposition(deposition_id: int):
    return jsonify(serialize_deposition(fakenodo_service.get_deposition(deposition_id))), 200


@fakenodo_bp.route("/<int:deposition_id>", methods=["PUT"])
def update_deposition(deposition_id: int):
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        raise FakenodoError(400, "Request body must be a JSON object")
    deposition = fakenodo_service.update_metadata(deposition_id, body.get("metadata"))
    return jsonify(serialize_deposition(deposition)), 200


@fakenodo_bp.route("/<int:deposition_id>", methods=["DELETE"])
def delete_deposition(deposition_id: int):
    fakenodo_service.delete_deposition(deposition_id)
    return Response(status=204)


@fakenodo_bp.route("/<int:deposition_id>/files", methods=["POST"])
def upload_file(deposition_id: int):
    # Look the deposition up first so an unknown id answers 404 whatever the body.
    fakenodo_service.get_deposition(deposition_id)
    uploaded = request.files.get("file")
    if uploaded is None:
        raise FakenodoError(400, "Missing 'file' in multipart form")
    name = request.form.get("name") or uploaded.filename
    file_descriptor = fakenodo_service.upload_file(deposition_id, name, uploaded.read())
    return jsonify(file_descriptor), 201


@fakenodo_bp.route("/<int:deposition_id>/actions/publish", methods=["POST"])
def publish_deposition(deposition_id: int):
    deposition = fakenodo_service.publish(deposition_id)
    return jsonify(serialize_deposition(deposition)), 202


@fakenodo_bp.route("/<int:deposition_id>/actions/newversion", methods=["POST"])
def create_new_version(deposition_id: int):
    deposition = fakenodo_service.create_new_version(deposition_id)
    return jsonify(serialize_deposition(deposition)), 201


@fakenodo_bp.route("/records/<int:deposition_id>", methods=["GET"])
def view_record(deposition_id: int):
    deposition = fakenodo_service.get_deposition(deposition_id)
    return render_template("fakenodo/record.html", deposition=deposition), 200
