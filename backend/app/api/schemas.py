from datetime import datetime

from pydantic import BaseModel, ConfigDict


class AnalysisOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    score: int
    track: str
    requirements: list[str]
    skills: list[str]
    experience: str | None
    strengths: list[str]
    weaknesses: list[str]
    missing_keywords: list[str]
    recommendations: list[str]
    engine: str


class JobOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    source: str
    url: str
    title: str
    company: str
    location: str | None
    modality: str | None
    salary_text: str | None
    posted_at: datetime | None
    found_at: datetime
    is_target_company: bool
    heuristic_score: int
    status: str
    analysis: AnalysisOut | None = None


class JobDetail(JobOut):
    description: str | None


class ApplicationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    job_id: int
    status: str
    notes: str | None
    authorized_at: datetime
    submitted_at: datetime | None
    updated_at: datetime
    job: JobOut


class ApplicationUpdate(BaseModel):
    status: str
    notes: str | None = None


class Page[T](BaseModel):
    items: list[T]
    total: int
