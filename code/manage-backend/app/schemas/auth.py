import re
from typing import Literal

from pydantic import BaseModel, Field, model_validator


class LoginReq(BaseModel):
    username: str = Field(..., min_length=1, max_length=50)
    password: str = Field(..., min_length=6, max_length=100)


class TokenResp(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int  # 秒
    admin: "AdminInfo"


class AdminInfo(BaseModel):
    id: int
    username: str
    display_name: str
    role: str


TokenResp.model_rebuild()


class WebLoginReq(BaseModel):
    """后台管理系统统一登录：管理员用账号密码，学生 / 家长用手机号 + 短信验证码，同一个接口按 login_type 区分"""
    login_type: Literal["password", "sms"]
    username: str | None = Field(None, max_length=50)
    password: str | None = Field(None, max_length=100)
    phone: str | None = None
    code: str | None = Field(None, min_length=4, max_length=6)

    @model_validator(mode="after")
    def _check(self):
        if self.login_type == "password":
            if not self.username or not self.password:
                raise ValueError("请输入账号和密码")
        else:
            if not self.phone or not re.fullmatch(r"\d{11}", self.phone):
                raise ValueError("请输入 11 位手机号")
            if not self.code:
                raise ValueError("请输入验证码")
        return self


class SmsSendReq(BaseModel):
    phone: str = Field(..., pattern=r"^\d{11}$")
