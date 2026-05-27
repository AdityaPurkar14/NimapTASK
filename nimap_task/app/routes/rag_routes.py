from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from typing import List, Any, Dict

from app.database import get_db
from app.models import Document, User
from app.schemas import RAGIndexRequest, RAGIndexResponse, RAGSearchRequest, RAGSearchResponse, ChunkResponse
from app.auth import RoleChecker
from app.rag import index_pdf_document, remove_pdf_document_index, search_rag_pipeline, get_document_context_chunks

router = APIRouter(prefix="/rag", tags=["RAG & AI Analytics"])

# RBAC permissions
index_permission = RoleChecker(["Admin", "Financial Analyst"])
search_permission = RoleChecker(["Admin", "Financial Analyst", "Auditor", "Client"])
context_permission = RoleChecker(["Admin", "Financial Analyst", "Auditor"])

@router.post("/index-document", response_model=RAGIndexResponse)
def index_document(
    request: RAGIndexRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(index_permission)
):
    """
    Manually index a document's content into the ChromaDB vector database.
    """
    doc = db.query(Document).filter(Document.id == request.document_id).first()
    if not doc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found in database"
        )
        
    try:
        num_chunks = index_pdf_document(
            document_id=doc.id,
            file_path=doc.file_path,
            title=doc.title,
            company_name=doc.company_name,
            document_type=doc.document_type
        )
        return {
            "message": "Document successfully parsed, chunked, embedded, and indexed in ChromaDB.",
            "document_id": doc.id,
            "num_chunks": num_chunks
        }
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to index document: {str(e)}"
        )

@router.delete("/remove-document/{id}", status_code=status.HTTP_200_OK)
def remove_document_index(
    id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(index_permission)
):
    """
    Remove all vector chunks of a document from ChromaDB collection.
    """
    # Check if document exists in db (optional, we can just clear ChromaDB)
    try:
        remove_pdf_document_index(id)
        return {"message": f"Successfully removed vector index for Document ID {id} from ChromaDB."}
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to remove document index: {str(e)}"
        )

@router.post("/search", response_model=RAGSearchResponse)
def search_rag(
    request: RAGSearchRequest,
    current_user: User = Depends(search_permission)
):
    """
    Execute semantic search + cross-encoder reranking + Gemini AI response completion.
    """
    try:
        results = search_rag_pipeline(
            query=request.query,
            document_id=request.document_id
        )
        return results
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error executing RAG pipeline search: {str(e)}"
        )

@router.get("/context/{document_id}", response_model=List[Dict] if False else Any)
def get_document_context(
    document_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(context_permission)
):
    """
    Retrieve all raw text chunks extracted and stored for a specific document.
    """
    # Check if doc exists in database
    doc = db.query(Document).filter(Document.id == document_id).first()
    if not doc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found in database"
        )
        
    try:
        chunks = get_document_context_chunks(document_id)
        return chunks
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error retrieving document context: {str(e)}"
        )
