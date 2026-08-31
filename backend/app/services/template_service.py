"""Notification templates + localization (Phase 14 spec §69-71). Seeded for
the notification types this phase introduces or touches directly — see
`app/models/notification_template.py`'s docstring for why the ~30 other
existing notification types aren't retrofitted onto this table.

Rendering is plain `{{variable}}` substitution — no eval, no format-string
injection risk (spec §71's "template rendering xavfsiz bo'lsin"): a
variable that isn't supplied is left as literal text rather than raising,
so a template author's typo never 500s a request.
"""

import re

from sqlalchemy.orm import Session

from app.models.enums import Language, NotificationType
from app.models.notification_template import NotificationTemplate
from app.repositories.notification_template_repository import NotificationTemplateRepository

_VAR_RE = re.compile(r"\{\{(\w+)\}\}")

# (type, language) -> (title, body, variables). UZ only for MVP — the
# `language` column and this seed's shape are ready for RU/EN rows to be
# added later without any code change.
_SEED_TEMPLATES: dict[tuple[NotificationType, Language], tuple[str, str, list[str]]] = {
    (NotificationType.NEW_CHAT_MESSAGE, Language.UZ): (
        "Yangi xabar",
        "{{sender_name}} sizga xabar yubordi: {{message_preview}}",
        ["sender_name", "message_preview"],
    ),
    (NotificationType.SUPPORT_REPLY, Language.UZ): (
        "Qo'llab-quvvatlash javob berdi",
        "So'rovingiz ({{ticket_number}}) bo'yicha yangi javob keldi",
        ["ticket_number"],
    ),
    (NotificationType.SYSTEM_ANNOUNCEMENT, Language.UZ): (
        "{{title}}",
        "{{body}}",
        ["title", "body"],
    ),
    (NotificationType.SECURITY_ALERT, Language.UZ): (
        "Xavfsizlik ogohlantirishi",
        "{{message}}",
        ["message"],
    ),
}


def render_template(body: str, variables: dict[str, str]) -> str:
    """Safe substitution — an unresolved `{{var}}` is left as-is rather
    than raising, so a template with a typo'd variable name degrades to
    slightly-odd text instead of a 500."""
    return _VAR_RE.sub(lambda m: variables.get(m.group(1), m.group(0)), body)


class TemplateService:
    def __init__(self, db: Session):
        self.db = db
        self.templates = NotificationTemplateRepository(db)

    def ensure_seeded(self) -> None:
        for (type_, language), (title, body, variables) in _SEED_TEMPLATES.items():
            if self.templates.get_by_type_language(type_, language) is None:
                self.templates.create(
                    NotificationTemplate(
                        type=type_, language=language, title=title, body=body, variables=variables
                    )
                )
        self.db.commit()

    def render(
        self, type_: NotificationType, language: Language, variables: dict[str, str]
    ) -> tuple[str, str] | None:
        """Returns `(title, body)` rendered with `variables`, or None if no
        template exists for this (type, language) — callers fall back to
        their own hardcoded string in that case."""
        template = self.templates.get_by_type_language(type_, language)
        if template is None and language != Language.UZ:
            template = self.templates.get_by_type_language(type_, Language.UZ)
        if template is None:
            return None
        return render_template(template.title, variables), render_template(template.body, variables)
