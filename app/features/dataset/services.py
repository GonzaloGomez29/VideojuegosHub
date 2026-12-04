import hashlib
import logging
import os
import shutil
import tempfile
import uuid
from typing import Optional

from flask import request
from splent_framework.services.BaseService import BaseService
from werkzeug.utils import secure_filename

from app.features.dataset.csv_metrics import compute_metrics
from app.features.dataset.csv_validator import (
    CSVValidationError,
    has_csv_extension,
    validate_csv_file,
)
from app.features.dataset.csv_reader import read_videogames
from app.features.dataset.videogame_filter import filter_videogames

from app.features.dataset.models import DataSet, DSMetaData, DSViewRecord
from app.features.dataset.repositories import (
    AuthorRepository,
    DataSetRepository,
    DOIMappingRepository,
    DSDownloadRecordRepository,
    DSMetaDataRepository,
    DSMetricsRepository,
    DSViewRecordRepository,
)
from app.features.hubfile.repositories import (
    HubfileDownloadRecordRepository,
    HubfileRepository,
    HubfileViewRecordRepository,
)

logger = logging.getLogger(__name__)


class DatasetPersistenceError(RuntimeError):
    """Raised when dataset records cannot be committed reliably."""


def _remove_files(paths):
    for path in paths:
        try:
            os.remove(path)
        except FileNotFoundError:
            continue
        except OSError:
            logger.exception("Could not remove temporary dataset file: %s", path)


def calculate_checksum_and_size(file_path):
    file_size = os.path.getsize(file_path)
    with open(file_path, "rb") as file:
        content = file.read()
        hash_md5 = hashlib.md5(content).hexdigest()
        return hash_md5, file_size


class DataSetService(BaseService):
    def __init__(self):
        super().__init__(DataSetRepository())
        self.author_repository = AuthorRepository()
        self.dsmetadata_repository = DSMetaDataRepository()
        self.dsmetrics_repository = DSMetricsRepository()
        self.dsdownloadrecord_repository = DSDownloadRecordRepository()
        self.hubfiledownloadrecord_repository = HubfileDownloadRecordRepository()
        self.hubfilerepository = HubfileRepository()
        self.dsviewrecord_repostory = DSViewRecordRepository()
        self.hubfileviewrecord_repository = HubfileViewRecordRepository()

    def get_synchronized(self, current_user_id: int) -> DataSet:
        return self.repository.get_synchronized(current_user_id)

    def get_unsynchronized(self, current_user_id: int) -> DataSet:
        return self.repository.get_unsynchronized(current_user_id)

    def get_unsynchronized_dataset(self, current_user_id: int, dataset_id: int) -> DataSet:
        return self.repository.get_unsynchronized_dataset(current_user_id, dataset_id)

    def latest_synchronized(self):
        return self.repository.latest_synchronized()

    def count_synchronized_datasets(self):
        return self.repository.count_synchronized_datasets()

    def count_authors(self) -> int:
        return self.author_repository.count()

    def total_synchronized_games(self) -> int:
        return self.dsmetrics_repository.total_synchronized_games()

    def count_dsmetadata(self) -> int:
        return self.dsmetadata_repository.count()

    def total_dataset_downloads(self) -> int:
        return self.dsdownloadrecord_repository.total_dataset_downloads()

    def total_dataset_views(self) -> int:
        return self.dsviewrecord_repostory.total_dataset_views()

    def get_videogames(
        self,
        dataset,
        query="",
        genre="",
        platform="",
    ):
        paths = [hubfile.get_path() for hubfile in dataset.hubfiles]
        videogames = read_videogames(paths)

        return filter_videogames(
            videogames,
            query=query,
            genre=genre,
            platform=platform,
        )

    def create_from_form(self, form, current_user) -> DataSet:
        filenames = form.files.data
        if not filenames:
            raise ValueError("At least one CSV file is required")

        temp_dir = os.path.realpath(current_user.temp_folder())
        sources = []
        for filename in filenames:
            if (
                not filename
                or secure_filename(filename) != filename
                or len(filename) > 120
                or os.path.splitext(filename)[1].lower() != ".csv"
            ):
                raise ValueError("Invalid CSV filename")
            candidate = os.path.join(temp_dir, filename)
            if os.path.islink(candidate):
                raise ValueError(f"CSV file not found: {filename}")
            source = os.path.realpath(candidate)
            if os.path.commonpath([temp_dir, source]) != temp_dir or not os.path.isfile(source):
                raise ValueError(f"CSV file not found: {filename}")
            sources.append((filename, source))

        if len({filename for filename, _ in sources}) != len(sources):
            raise ValueError("Duplicate CSV filename")

        for filename, source in sources:
            errors = validate_csv_file(source)
            if errors:
                raise CSVValidationError([f"{filename}: {error}" for error in errors])

        metrics = compute_metrics(source for _, source in sources)

        main_author = {
            "name": f"{current_user.profile.surname}, {current_user.profile.name}",
            "affiliation": current_user.profile.affiliation,
            "orcid": current_user.profile.orcid,
        }
        staged_files = []
        published_files = []
        destination_dir = None
        dataset = None
        commit_started = False
        try:
            logger.info(f"Creating dsmetadata...: {form.get_dsmetadata()}")
            ds_metrics = self.dsmetrics_repository.create(commit=False, **metrics)
            self.repository.session.flush()
            dsmetadata = self.dsmetadata_repository.create(
                commit=False, ds_metrics_id=ds_metrics.id, **form.get_dsmetadata()
            )
            self.repository.session.flush()
            for author_data in [main_author] + form.get_authors():
                author = self.author_repository.create(commit=False, ds_meta_data_id=dsmetadata.id, **author_data)
                dsmetadata.authors.append(author)

            dataset = self.create(commit=False, user_id=current_user.id, ds_meta_data_id=dsmetadata.id)
            self.repository.session.flush()

            working_dir = os.getenv("WORKING_DIR", "")
            destination_dir = os.path.join(working_dir, "uploads", f"user_{current_user.id}", f"dataset_{dataset.id}")
            os.makedirs(destination_dir, exist_ok=True)

            for filename, source in sources:
                checksum, size = calculate_checksum_and_size(source)
                self.hubfilerepository.create(
                    commit=False,
                    name=filename,
                    checksum=checksum,
                    size=size,
                    dataset_id=dataset.id,
                )

                descriptor, staged_path = tempfile.mkstemp(prefix=".csv-upload-", suffix=".part", dir=destination_dir)
                staged_files.append(staged_path)
                with os.fdopen(descriptor, "wb") as staged_file, open(source, "rb") as source_file:
                    shutil.copyfileobj(source_file, staged_file)
                staged_checksum, staged_size = calculate_checksum_and_size(staged_path)
                if staged_checksum != checksum or staged_size != size:
                    raise OSError(f"CSV content changed while storing {filename}")

                destination = os.path.join(destination_dir, filename)
                if os.path.lexists(destination):
                    raise FileExistsError(f"Dataset file already exists: {filename}")
                os.replace(staged_path, destination)
                staged_files.remove(staged_path)
                published_files.append(destination)

            commit_started = True
            self.repository.session.commit()
        except Exception as exc:
            rollback_succeeded = True
            try:
                self.repository.session.rollback()
            except Exception:
                rollback_succeeded = False
                logger.exception("Could not roll back dataset database transaction")

            if commit_started and rollback_succeeded and dataset is not None:
                try:
                    persisted_dataset = self.repository.session.get(DataSet, dataset.id)
                except Exception:
                    rollback_succeeded = False
                    logger.exception("Could not determine whether the dataset transaction committed")
                else:
                    if persisted_dataset is not None:
                        logger.warning(
                            "Dataset %s is persisted despite the commit error; retaining its files",
                            dataset.id,
                            exc_info=True,
                        )
                        _remove_files(source for _, source in sources)
                        return persisted_dataset

            _remove_files(staged_files)
            if not (commit_started and not rollback_succeeded):
                _remove_files(published_files)
            if destination_dir and os.path.isdir(destination_dir) and not os.listdir(destination_dir):
                try:
                    os.rmdir(destination_dir)
                except OSError:
                    logger.exception("Could not remove empty dataset directory: %s", destination_dir)

            if commit_started:
                raise DatasetPersistenceError("Could not persist dataset files") from exc
            raise

        _remove_files(source for _, source in sources)
        return dataset

    def update_dsmetadata(self, id, **kwargs):
        return self.dsmetadata_repository.update(id, **kwargs)

    def save_temp_file(self, file, current_user) -> dict:
        """Persist an uploaded CSV under the current user's temp folder.

        Disambiguates collisions with ``"_n"`` suffixes. Exclusive file
        creation prevents concurrent uploads from overwriting one another.
        """
        filename = secure_filename(file.filename) if file and file.filename else ""
        if not filename or len(filename) > 120 or not has_csv_extension(filename):
            return {"status": "error", "code": 400, "message": "No valid CSV file"}

        try:
            temp_folder = current_user.temp_folder()
            os.makedirs(temp_folder, exist_ok=True)

            base, ext = os.path.splitext(filename)
            collision_index = 0
            while True:
                suffix = f"_{collision_index}" if collision_index else ""
                candidate = f"{base[: 120 - len(ext) - len(suffix)]}{suffix}{ext}"
                target = os.path.join(temp_folder, candidate)
                try:
                    descriptor = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                except FileExistsError:
                    collision_index += 1
                    continue
                filename = candidate
                created_target = True
                with os.fdopen(descriptor, "wb") as destination:
                    file.save(destination)
                break
        except Exception as exc:
            logger.exception("Could not save uploaded CSV: %s", exc)
            if locals().get("created_target") and target and os.path.isfile(target):
                try:
                    os.remove(target)
                except OSError:
                    logger.exception("Could not remove incomplete temporary CSV: %s", target)
            return {"status": "error", "code": 500, "message": "Could not store uploaded CSV"}

        errors = validate_csv_file(target)
        if errors:
            try:
                os.remove(target)
            except OSError:
                logger.exception("Could not remove rejected temporary CSV: %s", target)
            return {"status": "error", "code": 400, "message": "Invalid CSV file", "errors": errors}

        return {
            "status": "ok",
            "code": 200,
            "message": "CSV uploaded successfully",
            "filename": filename,
        }

    def delete_temp_file(self, filename: str, current_user) -> dict:
        """Remove a previously-uploaded CSV from the user's temp folder."""
        if not filename:
            return {"status": "error", "code": 400, "error": "Error: filename missing"}
        if (
            secure_filename(filename) != filename
            or len(filename) > 120
            or os.path.splitext(filename)[1].lower() != ".csv"
        ):
            return {"status": "error", "code": 400, "error": "Error: invalid filename"}
        target = os.path.join(current_user.temp_folder(), filename)
        if not os.path.exists(target):
            return {"status": "error", "code": 404, "error": "Error: File not found"}
        os.remove(target)
        return {"status": "ok", "code": 200, "message": "File deleted successfully"}

    def upload_dataset(self, form, current_user) -> dict:
        """End-to-end dataset upload: persist locally, push to Zenodo, clean up.

        Returns a result dict with ``status`` ("ok" | "partial" | "error") and a
        ``message`` summarising what happened. The route layer only needs to
        translate that into a JSON response — none of this orchestration
        belongs in a request handler.
        """
        # ── Persist locally ─────────────────────────────────────────────
        try:
            dataset = self.create_from_form(form=form, current_user=current_user)
            logger.info("Created dataset: %s", dataset)
        except (OSError, shutil.Error):
            logger.exception("Could not store dataset files")
            return {"status": "error", "code": 500, "message": "Could not store dataset files"}
        except DatasetPersistenceError:
            logger.exception("Could not persist dataset files")
            return {"status": "error", "code": 500, "message": "Could not persist dataset files"}
        except CSVValidationError as exc:
            logger.info("Rejected dataset with an invalid CSV: %s", exc)
            return {"status": "error", "code": 400, "message": "Invalid CSV file", "errors": exc.errors}
        except Exception as exc:
            logger.exception("Exception while creating dataset locally: %s", exc)
            return {"status": "error", "code": 400, "message": str(exc)}

        # ── Push to Zenodo (best-effort: failure here is "partial") ─────
        # Imported inside the method to avoid a circular import at module load.
        from app.features.zenodo.services import ZenodoService

        zenodo = ZenodoService()
        zenodo_data = {}
        try:
            zenodo_data = zenodo.create_new_deposition(dataset) or {}
        except Exception as exc:
            logger.exception("Exception while creating deposition in Zenodo: %s", exc)

        if zenodo_data.get("conceptrecid"):
            deposition_id = zenodo_data.get("id")
            self.update_dsmetadata(dataset.ds_meta_data_id, deposition_id=deposition_id)
            try:
                for feature_model in dataset.feature_models:
                    zenodo.upload_file(dataset, deposition_id, feature_model)
                for hubfile in dataset.hubfiles:
                    zenodo.upload_hubfile(dataset, deposition_id, hubfile, user=current_user)
                zenodo.publish_deposition(deposition_id)
                deposition_doi = zenodo.get_doi(deposition_id)
                self.update_dsmetadata(dataset.ds_meta_data_id, dataset_doi=deposition_doi)
            except Exception as exc:
                msg = f"could not upload dataset files to Zenodo and update DOI: {exc}"
                # The local dataset already exists; surface a 200 with a warning.
                return {"status": "partial", "code": 200, "message": msg}

        # ── Clean up the user's temp folder ─────────────────────────────
        temp_path = current_user.temp_folder()
        if os.path.isdir(temp_path):
            shutil.rmtree(temp_path)

        return {"status": "ok", "code": 200, "message": "Everything works!"}

    def build_download_archive(self, dataset: DataSet) -> tuple[str, str]:
        """Zip the dataset's uploaded files and return ``(zip_path, filename)``.

        ``zip_path`` lives under a fresh tempdir; the caller is responsible for
        sending it (usually via ``send_from_directory``) — Linux keeps the
        inode alive until the response stream drains, so the tempdir can be
        left to OS cleanup.
        """
        import tempfile
        from zipfile import ZipFile

        working_dir = os.getenv("WORKING_DIR", "")
        source_dir = os.path.join(working_dir, "uploads", f"user_{dataset.user_id}", f"dataset_{dataset.id}")
        tmp_dir = tempfile.mkdtemp()
        zip_name = f"dataset_{dataset.id}.zip"
        zip_path = os.path.join(tmp_dir, zip_name)

        with ZipFile(zip_path, "w") as zipf:
            for subdir, _dirs, files in os.walk(source_dir):
                for filename in files:
                    full_path = os.path.join(subdir, filename)
                    relative_path = os.path.relpath(full_path, source_dir)
                    zipf.write(full_path, arcname=os.path.join(zip_name[:-4], relative_path))

        return tmp_dir, zip_name

    def get_uvlhub_doi(self, dataset: DataSet) -> str:
        domain = os.getenv("DOMAIN", "localhost")
        return f"http://{domain}/doi/{dataset.ds_meta_data.dataset_doi}"


class AuthorService(BaseService):
    def __init__(self):
        super().__init__(AuthorRepository())


class DSDownloadRecordService(BaseService):
    def __init__(self):
        super().__init__(DSDownloadRecordRepository())

    def record_download(self, user, dataset_id: int, cookie: str) -> None:
        """Record a download once per (user/anonymous, dataset, cookie) tuple."""
        from datetime import datetime, timezone

        user_id = user.id if user.is_authenticated else None
        if self.repository.find_by_user_dataset_cookie(user_id, dataset_id, cookie):
            return
        self.create(
            user_id=user_id,
            dataset_id=dataset_id,
            download_date=datetime.now(timezone.utc),
            download_cookie=cookie,
        )


class DSMetaDataService(BaseService):
    def __init__(self):
        super().__init__(DSMetaDataRepository())

    def update(self, id, **kwargs):
        return self.repository.update(id, **kwargs)

    def filter_by_doi(self, doi: str) -> Optional[DSMetaData]:
        return self.repository.filter_by_doi(doi)


class DSViewRecordService(BaseService):
    def __init__(self):
        super().__init__(DSViewRecordRepository())

    def the_record_exists(self, dataset: DataSet, user_cookie: str):
        return self.repository.the_record_exists(dataset, user_cookie)

    def create_new_record(self, dataset: DataSet, user_cookie: str) -> DSViewRecord:
        return self.repository.create_new_record(dataset, user_cookie)

    def create_cookie(self, dataset: DataSet) -> str:

        user_cookie = request.cookies.get("view_cookie")
        if not user_cookie:
            user_cookie = str(uuid.uuid4())

        existing_record = self.the_record_exists(dataset=dataset, user_cookie=user_cookie)

        if not existing_record:
            self.create_new_record(dataset=dataset, user_cookie=user_cookie)

        return user_cookie


class DOIMappingService(BaseService):
    def __init__(self):
        super().__init__(DOIMappingRepository())

    def get_new_doi(self, old_doi: str) -> str:
        doi_mapping = self.repository.get_new_doi(old_doi)
        if doi_mapping:
            return doi_mapping.dataset_doi_new
        else:
            return None


class SizeService:

    def __init__(self):
        pass

    def get_human_readable_size(self, size: int) -> str:
        if size < 1024:
            return f"{size} bytes"
        elif size < 1024**2:
            return f"{round(size / 1024, 2)} KB"
        elif size < 1024**3:
            return f"{round(size / (1024 ** 2), 2)} MB"
        else:
            return f"{round(size / (1024 ** 3), 2)} GB"
