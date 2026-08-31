from uuid import UUID

from pydantic import BaseModel, Field

from app.schemas.farmer import PublicFarmerProfileRead
from app.schemas.product import ProductListItem


class AIRecommendationRequest(BaseModel):
    limit: int = Field(10, ge=1, le=50)


class AIRecommendationResponse(BaseModel):
    products: list[ProductListItem]
    farmers: list[PublicFarmerProfileRead]


class AIForecastRequest(BaseModel):
    target: str = Field(..., pattern="^(gmv|orders)$")
    horizon_days: int = Field(7, ge=1, le=30)


class AIPriceRecommendationRequest(BaseModel):
    product_id: UUID


class AIAdminQueryRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=500)


class AIAdminQueryResponse(BaseModel):
    answer: str
