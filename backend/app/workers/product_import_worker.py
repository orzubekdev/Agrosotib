"""Runs one farmer CSV bulk-import job (Phase 17 spec §64) — queued via
Celery for large files, same "runs synchronously inside the task" shape as
`report_export_worker.py`."""

import uuid

from sqlalchemy.orm import Session

from app.services.product_import_service import ProductImportService


def run_product_bulk_import(db: Session, job_id: uuid.UUID) -> None:
    ProductImportService(db).process_job(job_id)
