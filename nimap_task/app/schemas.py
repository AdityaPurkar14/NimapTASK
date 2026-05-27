from pydantic import BaseModel, EmailStr, Field
from typing import List, Optional
from datetime import datetime

# ----------------- ROLE SCHEMAS -----------------
class RoleBase(BaseModel):
    role_name: str = Field(..., description="Role name: Admin, Financial Analyst, Auditor, Client")

class RoleCreate(RoleBase):
    pass

class RoleResponse(RoleBase):
    id: int

    class Config:
        from_attributes = True

# ----------------- USER SCHEMAS -----------------
class UserBase(BaseModel):
    username: str = Field(..., min_length=3, max_length=50)
    email: EmailStr

class UserCreate(UserBase):
    password: str = Field(..., min_length=6)
    roles: Optional[List[str]] = Field(None, description="List of role names to assign to the user")

class UserResponse(UserBase):
    id: int
    created_at: datetime
    roles: List[RoleResponse] = []

    class Config:
        from_attributes = True

class UserLogin(BaseModel):
    username: str
    password: str

# ----------------- TOKEN SCHEMAS -----------------
class Token(BaseModel):
    access_token: str
    token_type: str
    username: str
    roles: List[str]

class TokenData(BaseModel):
    username: Optional[str] = None
    roles: List[str] = []

# ----------------- DOCUMENT SCHEMAS -----------------
class DocumentBase(BaseModel):
    title: str = Field(..., description="Title of the document")
    company_name: str = Field(..., description="Company associated with the document")
    document_type: str = Field(..., description="Type: invoice, report, contract")

class DocumentCreate(DocumentBase):
    pass

class DocumentResponse(DocumentBase):
    id: int
    uploaded_by: Optional[int]
    file_path: str
    created_at: datetime

    class Config:
        from_attributes = True

# ----------------- RAG SCHEMAS -----------------
class RAGIndexRequest(BaseModel):
    document_id: int = Field(..., description="Database ID of the document to index")

class RAGIndexResponse(BaseModel):
    message: str
    document_id: int
    num_chunks: int

class RAGSearchRequest(BaseModel):
    query: str = Field(..., description="Semantic search query")
    document_id: Optional[int] = Field(None, description="Optionally restrict search to a single document")

class ChunkResponse(BaseModel):
    chunk_text: str
    score: float
    document_id: int
    page: int
    metadata: dict

class RAGSearchResponse(BaseModel):
    query: str
    answer: str
    relevant_chunks: List[ChunkResponse]
