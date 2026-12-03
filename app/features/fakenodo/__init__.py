"""Fakenodo: a local stand-in for the Zenodo deposition API.

Point ``ZENODO_API_URL`` at ``http://localhost:5000/fakenodo/api`` and uvlhub
talks to this feature instead of Zenodo, with no access token. The feature is
declared in ``features_dev`` only, so it is never loaded in production.
"""

from splent_framework.blueprints.base_blueprint import BaseBlueprint

fakenodo_bp = BaseBlueprint("fakenodo", __name__, template_folder="templates", url_prefix="/fakenodo/api")
