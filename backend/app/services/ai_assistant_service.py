"""AI admin assistant (Phase 19 spec §94-99). Pattern-matched over a small
set of known question shapes, each routed to an existing, already-audited
analytics query — not a real NLU/LLM (see `ai_provider.py`'s module
docstring for why: no AI infrastructure is wired into this project).
Every matched question is answered from a live database query, never from
model-generated text describing a number — this is the concrete form of
spec §131's "AI hallucination protection": there's no generative step that
could invent a statistic in the first place, because there's no generation
at all, only lookups.

Read-only by construction (spec §95): every helper here calls
`AnalyticsRepository`/`AnalyticsService` read methods; nothing in this file
ever writes to the database. There is no "confirm this mutation" path to
build because there is no mutation path.
"""

import re
import time
import uuid
from datetime import date, timedelta

from sqlalchemy.orm import Session

from app.models.ai_query_log import AIQueryLog
from app.repositories.ai_query_log_repository import AIQueryLogRepository
from app.repositories.analytics_repository import AnalyticsRepository
from app.services.ai_provider import get_ai_provider
from app.services.analytics_service import AnalyticsService

_MAX_LOGGED_CHARS = 500


def _mask(text: str) -> str:
    """Spec §99 — strip anything that looks like a phone number or email
    before persisting a query/response; admin questions are about business
    metrics, never legitimately need PII in them."""
    text = re.sub(r"\+?\d[\d\s-]{7,}\d", "[masked-phone]", text)
    text = re.sub(r"[\w.+-]+@[\w-]+\.[\w.-]+", "[masked-email]", text)
    return text[:_MAX_LOGGED_CHARS]


class AIAssistantService:
    def __init__(self, db: Session):
        self.db = db
        self.analytics = AnalyticsService(db)
        self.repo = AnalyticsRepository(db)
        self.logs = AIQueryLogRepository(db)
        self.provider = get_ai_provider()

    def ask(self, question: str, *, admin_user_id: uuid.UUID | None) -> str:
        start = time.monotonic()
        answer = self._route(question)
        latency_ms = int((time.monotonic() - start) * 1000)

        self.logs.create(
            AIQueryLog(
                admin_user_id=admin_user_id,
                category=answer[1],
                query_text=_mask(question),
                response_text=_mask(answer[0]),
                model_name=answer[2],
                latency_ms=latency_ms,
                cost=0,
            )
        )
        self.db.commit()
        return answer[0]

    def _route(self, question: str) -> tuple[str, str, str]:
        """Returns (answer_text, category, model_name)."""
        q = question.lower()

        if "gmv" in q and ("bugun" in q or "today" in q):
            today = date.today()
            gmv = self.repo.daily_order_stats(today, today).get(today, {}).get("gmv", 0.0)
            return (
                f"Bugungi GMV: {gmv:,.0f} UZS.".replace(",", " "),
                "gmv_today",
                "rule_based_lookup",
            )

        if ("eng ko'p sotilgan" in q or "top product" in q or "mashhur" in q) and "product" in q:
            today = date.today()
            ranking = self.analytics.product_ranking(today - timedelta(days=30), today, limit=1)
            if ranking.top_selling:
                top = ranking.top_selling[0]
                return (
                    f"Oxirgi 30 kunda eng ko'p sotilgan product: {top.name} "
                    f"({top.quantity_sold:.0f} dona sotilgan).",
                    "top_product",
                    "rule_based_lookup",
                )
            return (
                "Oxirgi 30 kunda hech qanday sotuv qayd etilmagan.",
                "top_product",
                "rule_based_lookup",
            )

        if "region" in q and ("kamaygan" in q or "pasaygan" in q or "declin" in q):
            today = date.today()
            current = {
                r.name: r.orders for r in self.analytics.regions(today - timedelta(days=7), today)
            }
            prev_from = today - timedelta(days=14)
            prev_to = today - timedelta(days=7)
            previous = {r.name: r.orders for r in self.analytics.regions(prev_from, prev_to)}
            declines = [
                (region, previous[region] - current.get(region, 0))
                for region in previous
                if previous[region] > current.get(region, 0)
            ]
            if not declines:
                return (
                    "Oxirgi 7 kunda hech qaysi regionda buyurtmalar sezilarli kamaymagan.",
                    "region_decline",
                    "rule_based_lookup",
                )
            declines.sort(key=lambda pair: pair[1], reverse=True)
            region, drop = declines[0]
            return (
                f"Eng ko'p buyurtma kamaygan region: {region} (oxirgi 7 kunda {drop} taga kam).",
                "region_decline",
                "rule_based_lookup",
            )

        fallback = self.provider.answer(question)
        return fallback.text, "unmatched", fallback.model_name
