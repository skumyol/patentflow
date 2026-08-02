import uuid
from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, EmailStr


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str
    firm_name: str


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class TokenResponse(BaseModel):
    access_token: str


class MeResponse(BaseModel):
    user_id: uuid.UUID
    email: str
    firm_id: uuid.UUID
    firm_name: str


class PatentFileCreate(BaseModel):
    application_no: str
    title: str | None = None
    filing_date: date | None = None
    priority_date: date | None = None
    applicant: str | None = None
    inventor: str | None = None


class PatentFileUpdate(BaseModel):
    title: str | None = None
    status: str | None = None
    filing_date: date | None = None
    applicant: str | None = None
    inventor: str | None = None


class PatentFileOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    application_no: str
    title: str | None
    status: str
    filing_date: date | None
    applicant: str | None
    inventor: str | None
    created_at: datetime


class DocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    document_type: str
    original_filename: str | None
    processed_status: str
    processing_error: str | None
    ocr_text: str | None
    extracted_data: dict
    upload_date: datetime


class DeadlineOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    deadline_type: str
    due_date: date
    description: str | None
    status: str


class PatentFileDetailOut(PatentFileOut):
    documents: list[DocumentOut]
    deadlines: list[DeadlineOut]


class DraftCreate(BaseModel):
    template_name: str
    params: dict = {}


class DraftOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    template_name: str
    output_text: str | None
    status: str
    created_at: datetime
