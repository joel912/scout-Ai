from datetime import datetime
from pydantic import AnyHttpUrl, BaseModel, ConfigDict, Field


class SessionCreate(BaseModel):
    url: AnyHttpUrl
    max_actions: int = Field(default=30, ge=1, le=100)


class SessionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    target_url: str
    status: str
    current_url: str | None
    started_at: datetime
    ended_at: datetime | None
    actions_count: int
    pages: list


class BugOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    session_id: str
    title: str
    description: str
    severity: str
    confidence: str
    page_url: str
    steps: list
    expected: str
    actual: str
    screenshot_path: str | None
    logs: list
    created_at: datetime
    plain_title: str = ""
    plain_explanation: str = ""
    suggested_fix: str = ""
    priority_label: str = ""


class Decision(BaseModel):
    reasoning_summary: str
    action: str
    target: str = ""
    value: str = ""
    objective: str
