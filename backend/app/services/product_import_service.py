"""Farmer CSV bulk product import (spec §62-65). Each row is validated
independently and, if valid, created through the exact same `ProductService.
create()` path a single manual product-create request would use — so SKU
generation, origin-region defaulting, and farmer-approval-gated status
resolution never diverge between the two entry points. A bad row never
blocks the rest of the file (spec §63: "Xato rows: error report").

CSV columns (header required, case-insensitive): name, category, unit,
price, stock, minimum_quantity — plus optional description, harvest_date
(ISO date), quality_grade, origin_region.
"""

import csv
import io
import uuid
from dataclasses import dataclass, field
from datetime import UTC, date, datetime

from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.exceptions import BulkImportTooLargeError, FarmerSuspendedError
from app.models.enums import (
    BulkImportStatus,
    FarmerStatus,
    ProductStatus,
    ProductUnit,
    QualityGrade,
)
from app.models.farmer import FarmerProfile
from app.models.product_bulk_import_job import ProductBulkImportJob
from app.repositories.category_repository import CategoryRepository
from app.repositories.product_bulk_import_job_repository import ProductBulkImportJobRepository
from app.repositories.product_repository import ProductRepository
from app.schemas.product import ProductCreate
from app.services.product_service import ProductService
from app.services.storage_backends import get_storage_backend

_REQUIRED_COLUMNS = {"name", "category", "unit", "price", "stock", "minimum_quantity"}


@dataclass
class _RowResult:
    row_number: int
    errors: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors


class ProductImportService:
    def __init__(self, db: Session):
        self.db = db
        self.jobs = ProductBulkImportJobRepository(db)
        self.categories = CategoryRepository(db)
        self.products = ProductRepository(db)
        self.product_service = ProductService(db)
        self.storage = get_storage_backend()

    def create_job(
        self, farmer: FarmerProfile, *, content: bytes, settings: Settings
    ) -> ProductBulkImportJob:
        rows = list(csv.reader(io.StringIO(content.decode("utf-8-sig"))))
        row_count = max(len(rows) - 1, 0)
        if row_count > settings.bulk_import_max_rows:
            raise BulkImportTooLargeError(
                f"CSV has {row_count} rows, max is {settings.bulk_import_max_rows}"
            )

        url = self.storage.save(content, "csv")
        job = ProductBulkImportJob(
            farmer_id=farmer.id,
            file_url=url,
            status=BulkImportStatus.QUEUED,
            total_rows=row_count,
        )
        self.db.add(job)
        self.db.commit()
        return job

    def _resolve_category_id(self, raw: str) -> uuid.UUID | None:
        raw = raw.strip()
        category = self.categories.get_by_slug(raw)
        if category is None:
            for c in self.categories.list_active():
                if c.name.strip().lower() == raw.lower():
                    category = c
                    break
        return category.id if category else None

    def _parse_row(self, farmer: FarmerProfile, row_number: int, row: dict) -> _RowResult:
        result = _RowResult(row_number=row_number)

        name = (row.get("name") or "").strip()
        if not name:
            result.errors.append("name: required")

        category_id = None
        raw_category = (row.get("category") or "").strip()
        if not raw_category:
            result.errors.append("category: required")
        else:
            category_id = self._resolve_category_id(raw_category)
            if category_id is None:
                result.errors.append(f"category: '{raw_category}' not found")

        unit = None
        raw_unit = (row.get("unit") or "").strip().upper()
        if not raw_unit:
            result.errors.append("unit: required")
        elif raw_unit not in ProductUnit.__members__:
            result.errors.append(f"unit: '{raw_unit}' is not a valid unit")
        else:
            unit = ProductUnit[raw_unit]

        price = self._parse_positive_float(row.get("price"), "price", result)
        stock = self._parse_non_negative_float(row.get("stock"), "stock", result)
        min_qty = self._parse_positive_float(
            row.get("minimum_quantity"), "minimum_quantity", result
        )

        quality_grade = None
        raw_grade = (row.get("quality_grade") or "").strip().upper()
        if raw_grade:
            if raw_grade not in QualityGrade.__members__:
                result.errors.append(f"quality_grade: '{raw_grade}' is not valid")
            else:
                quality_grade = QualityGrade[raw_grade]

        harvest_date = None
        raw_harvest = (row.get("harvest_date") or "").strip()
        if raw_harvest:
            try:
                harvest_date = date.fromisoformat(raw_harvest)
            except ValueError:
                result.errors.append(
                    f"harvest_date: '{raw_harvest}' is not ISO format (YYYY-MM-DD)"
                )

        if name and self.products.name_exists_for_farmer(farmer.id, name):
            # Spec §65 — soft validation: flagged, not silently created twice.
            result.errors.append(f"duplicate: you already have a product named '{name}'")

        if not result.ok:
            return result

        payload = ProductCreate(
            name=name,
            category_id=category_id,
            description=(row.get("description") or "").strip() or None,
            price=price,
            unit=unit,
            available_quantity=stock,
            minimum_order_quantity=min_qty,
            harvest_date=harvest_date,
            quality_grade=quality_grade,
            origin_region=(row.get("origin_region") or "").strip() or None,
            status=ProductStatus.ACTIVE,
        )
        try:
            self.product_service.create(farmer, payload)
        except Exception as exc:  # noqa: BLE001 — surfaced as a row error, not a job crash
            result.errors.append(f"create failed: {exc}")
        return result

    @staticmethod
    def _parse_positive_float(raw: str | None, field_name: str, result: _RowResult) -> float:
        try:
            value = float((raw or "").strip())
        except ValueError:
            result.errors.append(f"{field_name}: '{raw}' is not a number")
            return 0.0
        if value <= 0:
            result.errors.append(f"{field_name}: must be positive")
        return value

    @staticmethod
    def _parse_non_negative_float(raw: str | None, field_name: str, result: _RowResult) -> float:
        try:
            value = float((raw or "").strip())
        except ValueError:
            result.errors.append(f"{field_name}: '{raw}' is not a number")
            return 0.0
        if value < 0:
            result.errors.append(f"{field_name}: must not be negative")
        return value

    def process_job(self, job_id: uuid.UUID) -> ProductBulkImportJob:
        job = self.jobs.get(job_id)
        if job is None:
            raise ValueError(f"Bulk import job {job_id} not found")
        farmer = job.farmer
        if farmer.status == FarmerStatus.SUSPENDED:
            raise FarmerSuspendedError("Farmer account is suspended")

        job.status = BulkImportStatus.PROCESSING
        self.db.commit()

        raw_bytes = self.storage.read(job.file_url)
        reader = csv.DictReader(io.StringIO(raw_bytes.decode("utf-8-sig")))
        headers = {h.strip().lower() for h in (reader.fieldnames or [])}
        missing = _REQUIRED_COLUMNS - headers
        errors: list[dict] = []
        success_count = 0
        row_number = 1

        if missing:
            errors.append({"row": 0, "errors": [f"missing columns: {sorted(missing)}"]})
        else:
            for raw_row in reader:
                row_number += 1
                normalized = {k.strip().lower(): v for k, v in raw_row.items() if k}
                result = self._parse_row(farmer, row_number, normalized)
                if result.ok:
                    success_count += 1
                else:
                    errors.append({"row": result.row_number, "errors": result.errors})

        job.success_count = success_count
        job.error_count = len(errors)
        job.errors = errors or None
        job.status = (
            BulkImportStatus.FAILED if success_count == 0 and errors else BulkImportStatus.COMPLETED
        )
        job.finished_at = datetime.now(UTC)
        self.db.commit()
        return job

    def get_job(self, farmer: FarmerProfile, job_id: uuid.UUID) -> ProductBulkImportJob | None:
        job = self.jobs.get(job_id)
        if job is None or job.farmer_id != farmer.id:
            return None
        return job

    def list_jobs(
        self, farmer: FarmerProfile, *, page: int, page_size: int
    ) -> tuple[list[ProductBulkImportJob], int]:
        return self.jobs.list_for_farmer_paginated(farmer.id, page=page, page_size=page_size)
