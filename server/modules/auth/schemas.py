from pydantic import BaseModel, Field


class RegisterBody(BaseModel):
    account: str = Field(..., max_length=64, description="完整校内邮箱")
    password: str = Field(..., min_length=8, max_length=32)
    nickname: str = Field(..., min_length=2, max_length=32)
    campusId: int


class LoginBody(BaseModel):
    account: str = Field(..., max_length=64)
    password: str = Field(..., min_length=1, max_length=32)
