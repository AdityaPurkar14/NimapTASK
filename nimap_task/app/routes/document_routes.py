import os
import shutil
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session
import datetime

from app.database import get_db
from app.models import Document, User
from app.schemas import DocumentResponse
from app.auth import RoleChecker, get_current_user
from app.rag import remove_pdf_document_index, index_pdf_document

router = APIRouter(prefix="/documents", tags=["Document Management"])

# RBAC permission groups
upload_permission = RoleChecker(["Admin", "Financial Analyst"])
view_permission = RoleChecker(["Admin", "Financial Analyst", "Auditor", "Client"])
delete_permission = RoleChecker(["Admin"])

# Directory to save PDFs
UPLOAD_DIR = os.getenv("UPLOAD_DIR", "./uploads")
os.makedirs(UPLOAD_DIR, exist_ok=True)

@router.post("/upload", response_model=DocumentResponse, status_code=status.HTTP_201_CREATED)
def upload_document(
    title: str = Form(...),
    company_name: str = Form(...),
    document_type: str = Form(...),  # invoice, report, contract
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(upload_permission)
):
    # Verify file is a PDF
    if not file.filename.lower().endswith(".pdf"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only PDF documents are supported"
        )
        
    # Generate unique filename to avoid overwrites
    timestamp = datetime.datetime.utcnow().strftime("%Y%m%d%H%M%S")
    clean_filename = f"{timestamp}_{file.filename.replace(' ', '_')}"
    file_path = os.path.join(UPLOAD_DIR, clean_filename)
    
    # Save the file locally
    try:
        with open(file_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Could not save file: {str(e)}"
        )
        
    # Create DB entry
    db_doc = Document(
        title=title,
        company_name=company_name,
        document_type=document_type,
        uploaded_by=current_user.id,
        file_path=file_path
    )
    db.add(db_doc)
    db.commit()
    db.refresh(db_doc)
    
    # Automatically trigger RAG indexing when a document is uploaded!
    # This keeps ChromaDB synchronised and makes it fully production-style
    try:
        index_pdf_document(
            document_id=db_doc.id,
            file_path=db_doc.file_path,
            title=db_doc.title,
            company_name=db_doc.company_name,
            document_type=db_doc.document_type
        )
    except Exception as e:
        # We logged and recorded the document, but indexing failed (e.g. text extraction empty).
        # We will not block document upload, but we'll notify in response or log.
        print(f"Automatic RAG indexing failed for Document ID {db_doc.id}: {str(e)}")
        
    return db_doc

@router.get("/", response_model=List[DocumentResponse])
def get_all_documents(
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db),
    current_user: User = Depends(view_permission)
):
    return db.query(Document).offset(skip).limit(limit).all()

@router.get("/search", response_model=List[DocumentResponse])
def search_documents_metadata(
    title: Optional[str] = None,
    company_name: Optional[str] = None,
    document_type: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(view_permission)
):
    """
    Search database for documents based on metadata parameters (SQLite level).
    """
    query = db.query(Document)
    if title:
        query = query.filter(Document.title.ilike(f"%{title}%"))
    if company_name:
        query = query.filter(Document.company_name.ilike(f"%{company_name}%"))
    if document_type:
        query = query.filter(Document.document_type.ilike(f"%{document_type}%"))
        
    return query.all()

@router.get("/{document_id}", response_model=DocumentResponse)
def get_document_by_id(
    document_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(view_permission)
):
    doc = db.query(Document).filter(Document.id == document_id).first()
    if not doc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found"
        )
    return doc

@router.get("/{document_id}/download", response_class=FileResponse)
def download_document_file(
    document_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(view_permission)
):
    """
    Serve the actual PDF file for downloading/viewing.
    """
    doc = db.query(Document).filter(Document.id == document_id).first()
    if not doc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found"
        )
        
    if not os.path.exists(doc.file_path):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Physical file not found on disk"
        )
        
    return FileResponse(
        path=doc.file_path,
        media_type="application/pdf",
        filename=os.path.basename(doc.file_path)
    )

@router.delete("/{document_id}", status_code=status.HTTP_200_OK)
def delete_document(
    document_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(delete_permission)
):
    doc = db.query(Document).filter(Document.id == document_id).first()
    if not doc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found"
        )
        
    # Delete from ChromaDB
    try:
        remove_pdf_document_index(document_id)
    except Exception as e:
        print(f"Error removing from vector database: {str(e)}")
        
    # Delete local file
    if os.path.exists(doc.file_path):
        try:
            os.remove(doc.file_path)
        except Exception as e:
            print(f"Error deleting physical file: {str(e)}")
            
    # Delete from SQLite
    db.delete(doc)
    db.commit()
    
    return {"message": "Document successfully deleted from database, vector index, and storage."}
