from pydantic import Field

from backend.common.schema import SchemaBase


class OAuth2ExchangeParam(SchemaBase):
    """OAuth2 一次性交换参数。"""

    code: str = Field(min_length=32, max_length=128, description='OAuth2 一次性交换码')
