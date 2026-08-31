from pydantic import BaseModel


class WebhookAck(BaseModel):
    """What every webhook endpoint returns — providers only care about the
    2xx/4xx status code, not the body, but returning something explicit
    beats an empty 200."""

    received: bool = True
