import os
from typing import List, Dict, Any, Optional
import pdfplumber
from langchain_text_splitters import RecursiveCharacterTextSplitter
from sentence_transformers import SentenceTransformer
from sentence_transformers.cross_encoder import CrossEncoder
import chromadb
import google.generativeai as genai
from fastapi import HTTPException

# Lazy loaders for models to optimize application load time
_embedding_model = None
_rerank_model = None
_chroma_client = None
_collection = None

def get_embedding_model() -> SentenceTransformer:
    global _embedding_model
    if _embedding_model is None:
        # Load the specified embeddings model
        _embedding_model = SentenceTransformer("all-MiniLM-L6-v2")
    return _embedding_model

def get_rerank_model() -> CrossEncoder:
    global _rerank_model
    if _rerank_model is None:
        # Load the specified cross-encoder model
        _rerank_model = CrossEncoder("cross-encoder/ms-marco-MiniLM-L-6-v2")
    return _rerank_model

def get_chroma_collection():
    global _chroma_client, _collection
    if _chroma_client is None:
        # Resolve DB directory
        chroma_db_dir = os.getenv("CHROMA_DB_DIR", "./chroma_db")
        os.makedirs(chroma_db_dir, exist_ok=True)
        _chroma_client = chromadb.PersistentClient(path=chroma_db_dir)
        _collection = _chroma_client.get_or_create_collection(
            name="financial_documents"
        )
    return _collection

def extract_text_from_pdf(file_path: str) -> List[Dict[str, Any]]:
    """
    Extracts text page by page from the PDF file.
    Returns a list of dicts: [{"page": page_num, "text": page_text}]
    """
    pages_data = []
    if not os.path.exists(file_path):
        raise FileNotFoundError(f"PDF file not found at {file_path}")
        
    with pdfplumber.open(file_path) as pdf:
        for idx, page in enumerate(pdf.pages):
            text = page.extract_text()
            if text:
                pages_data.append({
                    "page": idx + 1,
                    "text": text
                })
    return pages_data

def chunk_document(pages_data: List[Dict[str, Any]], chunk_size: int = 500, chunk_overlap: int = 50) -> List[Dict[str, Any]]:
    """
    Splits text from each page into chunks using RecursiveCharacterTextSplitter.
    Preserves page context.
    """
    text_splitter = RecursiveCharacterTextSplitter(
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
        length_function=len
    )
    
    chunks = []
    for page_data in pages_data:
        page_num = page_data["page"]
        text = page_data["text"]
        
        # Split the text on this page
        page_chunks = text_splitter.split_text(text)
        for chunk in page_chunks:
            if chunk.strip():
                chunks.append({
                    "text": chunk,
                    "page": page_num
                })
    return chunks

def index_pdf_document(document_id: int, file_path: str, title: str, company_name: str, document_type: str) -> int:
    """
    RAG Pipeline: Text Extraction -> Chunking -> Embeddings -> ChromaDB Indexing.
    """
    # 1. Text Extraction
    pages_data = extract_text_from_pdf(file_path)
    if not pages_data:
        raise HTTPException(status_code=400, detail="The uploaded PDF file has no readable text content.")
        
    # 2. Chunking
    chunks = chunk_document(pages_data)
    if not chunks:
         raise HTTPException(status_code=400, detail="Could not create text chunks from the PDF.")
         
    # 3. Embedding and Indexing
    embed_model = get_embedding_model()
    collection = get_chroma_collection()
    
    # Prepare batch data
    ids = []
    embeddings = []
    metadatas = []
    documents = []
    
    for idx, chunk in enumerate(chunks):
        chunk_text = chunk["text"]
        page_num = chunk["page"]
        
        # Unique ID for the chunk in vector database
        chunk_id = f"doc_{document_id}_chunk_{idx}"
        
        # Generate embedding
        embedding = embed_model.encode(chunk_text).tolist()
        
        ids.append(chunk_id)
        embeddings.append(embedding)
        documents.append(chunk_text)
        metadatas.append({
            "document_id": document_id,
            "title": title,
            "company_name": company_name,
            "document_type": document_type,
            "page": page_num
        })
        
    # Remove existing chunks for this document if any (to avoid duplicates on re-indexing)
    collection.delete(where={"document_id": document_id})
    
    # Add to collection
    collection.add(
        ids=ids,
        embeddings=embeddings,
        metadatas=metadatas,
        documents=documents
    )
    
    return len(chunks)

def remove_pdf_document_index(document_id: int):
    """
    Remove all document chunks from ChromaDB.
    """
    collection = get_chroma_collection()
    collection.delete(where={"document_id": document_id})

def get_document_context_chunks(document_id: int) -> List[Dict[str, Any]]:
    """
    Retrieve all chunks indexed for a specific document.
    """
    collection = get_chroma_collection()
    results = collection.get(where={"document_id": document_id})
    
    chunks = []
    if results and "documents" in results:
        for idx in range(len(results["documents"])):
            chunks.append({
                "id": results["ids"][idx],
                "document": results["documents"][idx],
                "metadata": results["metadatas"][idx]
            })
    return chunks

def search_rag_pipeline(query: str, document_id: Optional[int] = None) -> Dict[str, Any]:
    """
    RAG Search Pipeline:
    1. Query embedding generation
    2. Search ChromaDB (top 20 results)
    3. Cross-Encoder reranking (filter down to top 5 results)
    4. Call Gemini 1.5 Flash API with top 5 context
    """
    embed_model = get_embedding_model()
    collection = get_chroma_collection()
    
    # Generate query embedding
    query_emb = embed_model.encode(query).tolist()
    
    # ChromaDB Search
    query_kwargs = {
        "query_embeddings": [query_emb],
        "n_results": 20
    }
    if document_id is not None:
        query_kwargs["where"] = {"document_id": document_id}
        
    # Get top 20 chunks
    results = collection.query(**query_kwargs)
    
    # Check if we have results
    if not results or not results["documents"] or len(results["documents"][0]) == 0:
        return {
            "query": query,
            "answer": "No relevant context found in database to answer your question.",
            "relevant_chunks": []
        }
        
    docs = results["documents"][0]
    metadatas = results["metadatas"][0]
    distances = results["distances"][0] if results.get("distances") else [1.0] * len(docs)
    doc_ids = results["ids"][0]
    
    # Perform Reranking using Cross-Encoder
    rerank_model = get_rerank_model()
    
    # Construct pairs of (query, document)
    pairs = [[query, doc] for doc in docs]
    
    # Calculate scores
    scores = rerank_model.predict(pairs)
    
    # Combine results and sort by reranking score
    combined = []
    for i in range(len(docs)):
        combined.append({
            "chunk_text": docs[i],
            "score": float(scores[i]),
            "document_id": metadatas[i]["document_id"],
            "page": metadatas[i]["page"],
            "metadata": metadatas[i]
        })
        
    # Sort descending by score
    combined.sort(key=lambda x: x["score"], reverse=True)
    
    # Select top 5 chunks
    top_5_chunks = combined[:5]
    
    # Format context for Gemini
    context_str = ""
    for idx, chunk in enumerate(top_5_chunks):
        meta = chunk["metadata"]
        context_str += f"[Chunk {idx+1}] (Doc ID: {meta['document_id']}, Company: {meta['company_name']}, Title: {meta['title']}, Page: {meta['page']}):\n{chunk['chunk_text']}\n\n"
        
    # Prompt Template
    prompt = f"""Context:
{context_str.strip()}

Question:
{query}

Generate concise financial analysis response."""

    # Call Gemini API
    gemini_api_key = os.getenv("GEMINI_API_KEY")
    if not gemini_api_key:
        # Fallback explanation if API key is not configured
        answer = "[WARNING: GEMINI_API_KEY environment variable is not configured. Returning context only.]\n\nBased on retrieved context:\n" + "\n".join([f"- {c['chunk_text'][:200]}..." for c in top_5_chunks])
    else:
        try:
            genai.configure(api_key=gemini_api_key)
            model = genai.GenerativeModel("gemini-1.5-flash")
            response = model.generate_content(prompt)
            answer = response.text.strip()
        except Exception as e:
            answer = f"[ERROR generating Gemini API response: {str(e)}]\n\nBased on retrieved context:\n" + "\n".join([f"- {c['chunk_text'][:200]}..." for c in top_5_chunks])
            
    return {
        "query": query,
        "answer": answer,
        "relevant_chunks": top_5_chunks
    }
