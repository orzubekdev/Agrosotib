"""`jobs.report_export_job` (Phase 11 spec §59-60) — generates the file for
one pending `ReportExport` row and notifies the requesting admin's linked
user when it's ready."""

import uuid

from sqlalchemy.orm import Session

from app.models.enums import ExportStatus, NotificationType
from app.repositories.report_export_repository import ReportExportRepository
from app.services.notification_service import NotificationService
from app.services.report_service import ReportService


def run_report_export(db: Session, export_id: uuid.UUID) -> None:
    exports = ReportExportRepository(db)
    export = exports.get(export_id)
    if export is None:
        return

    service = ReportService(db)
    export = service.generate(export)

    if export.performed_by_user_id is None:
        return
    notifications = NotificationService(db)
    if export.status == ExportStatus.READY:
        notifications.create(
            export.performed_by_user_id,
            NotificationType.SYSTEM_ALERT,
            "Hisobot tayyor",
            f"{export.report_type} hisoboti ({export.format.value}) yuklab olishga tayyor",
        )
    else:
        notifications.create(
            export.performed_by_user_id,
            NotificationType.SYSTEM_ALERT,
            "Hisobot tayyorlashda xatolik",
            f"{export.report_type} hisobotini tayyorlab bo'lmadi",
        )
