from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel


class UserLogin(BaseModel):
    username: str
    password: str


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UserOut(BaseModel):
    id: int
    username: str
    role: str
    disabled: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class UserCreate(BaseModel):
    username: str
    password: str
    role: str = "user"


class UserUpdate(BaseModel):
    username: str
    password: Optional[str] = None
    role: Optional[str] = None


class ProfileUpdate(BaseModel):
    username: Optional[str] = None
    old_password: Optional[str] = None
    new_password: Optional[str] = None


class DocumentOut(BaseModel):
    id: int
    filename: str
    format: Optional[str]
    uploader_name: Optional[str] = None
    status: str
    chunk_count: int = 0
    index_status: str = "pending"
    indexed_at: Optional[datetime] = None
    error_message: Optional[str]
    created_at: datetime

    model_config = {"from_attributes": True}


class ChatRequest(BaseModel):
    question: str


class SourceItem(BaseModel):
    document_id: int
    filename: str
    location: str
    content: str


class ChatResponse(BaseModel):
    answer: str
    sources: list[SourceItem]


class ConfigUpdate(BaseModel):
    key: str
    value: Any


class ModelConfigIn(BaseModel):
    name: str
    api_base: str
    api_key: str
    model_name: str


class ModelConfigOut(BaseModel):
    id: int
    name: str
    api_base: str
    api_key: str
    model_name: str
    is_active: bool

    model_config = {"from_attributes": True}


class ModelTestIn(BaseModel):
    api_base: str
    api_key: str
    model_name: str


class ModelFetchIn(BaseModel):
    api_base: str
    api_key: str


class LogOut(BaseModel):
    id: int
    user_name: Optional[str] = None
    action: str
    target: Optional[str]
    created_at: datetime

    model_config = {"from_attributes": True}
