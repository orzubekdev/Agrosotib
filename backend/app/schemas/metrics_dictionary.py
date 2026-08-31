import uuid

from pydantic import BaseModel, ConfigDict


class MetricDefinitionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    metric_name: str
    description: str
    formula: str
    source: str
    owner: str
