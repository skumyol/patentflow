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


class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str


class TokenResponse(BaseModel):
    access_token: str


class MeResponse(BaseModel):
    user_id: uuid.UUID
    email: str
    firm_id: uuid.UUID
    firm_name: str
    role: str


class ClientCreate(BaseModel):
    email: EmailStr
    password: str
    full_name: str | None = None


class ClientOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str


class AssignClientRequest(BaseModel):
    client_user_id: uuid.UUID | None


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
    # Which client login (if any) can see this file in the portal (spec 010).
    client_user_id: uuid.UUID | None = None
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


class DeadlineWithFileOut(BaseModel):
    """A deadline plus enough of its file to render a cross-file list row
    without a second request per deadline (spec 009)."""

    id: uuid.UUID
    file_id: uuid.UUID
    deadline_type: str
    due_date: date
    description: str | None
    status: str
    application_no: str
    file_title: str | None


class PortalFileOut(BaseModel):
    """What a client may see about their own file.

    Deliberately omits applicant, inventor, documents and drafts: the schema
    is the second line of defence behind RLS, so a policy mistake still can't
    serialise an official letter or an unreviewed draft into a client
    response (spec 010).
    """

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    application_no: str
    title: str | None
    status: str
    filing_date: date | None
    deadlines: list[DeadlineOut]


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
