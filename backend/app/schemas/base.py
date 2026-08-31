from pydantic import BaseModel, ConfigDict


class ORMBase(BaseModel):
    """Base for every *Read* schema — lets Pydantic build the response
    straight from a SQLAlchemy model instance (`Model.model_validate(obj)`)."""

    model_config = ConfigDict(from_attributes=True)


class MessageResponse(BaseModel):
    """Generic `{"success": true, "message": "..."}` reply for endpoints with
    no natural resource to return (logout, delete, ...)."""

    success: bool = True
    message: str
