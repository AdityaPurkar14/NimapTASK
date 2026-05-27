# Financial Document Management System (FDMS)

A production-ready, AI-powered Financial Document Management System built with **FastAPI**, **SQLite**, **ChromaDB**, and **Gemini 1.5 Flash**. The system provides robust **Role-Based Access Control (RBAC)**, secure **JWT Authentication**, document metadata management, and a complete **Retrieval-Augmented Generation (RAG)** pipeline.

---

## Features
- **Secure JWT Authentication**: Sign-up, log-in, and token-based validation.
- **Role-Based Access Control (RBAC)**: Fine-grained endpoint permissions for four predefined roles:
  - `Admin`: Full access to all APIs.
  - `Financial Analyst`: Upload, edit, view, search, and manually index documents.
  - `Auditor`: View documents, search metadata, and run semantic searches.
  - `Client`: View documents and run semantic searches.
- **Metadata Management**: Record invoices, contracts, and reports inside SQLite using SQLAlchemy models.
- **RAG Pipeline**:
  - **Text Extraction**: Uses `pdfplumber` to extract page-by-page text.
  - **Chunking**: Uses LangChain's `RecursiveCharacterTextSplitter` (`chunk_size=500`, `chunk_overlap=50`).
  - **Vector Embeddings**: Computes 384-dimensional dense vectors using `sentence-transformers/all-MiniLM-L6-v2`.
  - **Vector Storage**: Persistently indexes document chunks in `ChromaDB`.
  - **Cross-Encoder Reranking**: Filters retrieved candidate chunks using `cross-encoder/ms-marco-MiniLM-L-6-v2` to select the top 5 most relevant pieces of information.
  - **Gemini Response Generation**: Augments context for Gemini 1.5 Flash API to generate precise financial answers.

---

## Tech Stack
- **Web Framework**: FastAPI
- **Database**: SQLite (SQLAlchemy ORM)
- **Vector Store**: ChromaDB
- **Embedding Model**: `sentence-transformers/all-MiniLM-L6-v2`
- **Reranker Model**: `cross-encoder/ms-marco-MiniLM-L-6-v2`
- **LLM API**: Gemini 1.5 Flash
- **Text Parser**: pdfplumber
- **Validation**: Pydantic v2

---

## Project Structure
```
app/
├── routes/
│   ├── auth_routes.py     # User registration and login
│   ├── role_routes.py     # RBAC roles definition and assignment
│   ├── document_routes.py # PDF upload and metadata management
│   └── rag_routes.py      # RAG indexing, searching, and context view
├── main.py                # App entrypoint and startup database seeding
├── database.py            # SQLite connection and session management
├── models.py              # SQLAlchemy database models
├── schemas.py             # Pydantic schemas for request/response validation
├── auth.py                # Security, hashing, and RBAC middleware dependencies
├── rag.py                 # RAG pipeline logic (Embeddings, Chroma, Rerank, Gemini)
└── utils.py               # Utility helper functions
```

---

## Setup Instructions

### 1. Prerequisites
- Python 3.10+
- Internet access (on first run to download huggingface embedding models)

### 2. Configure Environment Variables
Copy `.env.example` to `.env` and configure your settings:
```bash
cp .env.example .env
```
Inside `.env`, make sure to add your Gemini API Key:
```env
GEMINI_API_KEY=your_gemini_api_key_here
```

### 3. Install Dependencies
Install all required python packages:
```bash
pip install -r requirements.txt
```

### 4. Seed Database & Run Server
To start the application, use `uvicorn`:
```bash
uvicorn app.main:app --reload
```
On startup, the system automatically initializes `app.db` (SQLite) and seeds the default roles and test users.

### 5. Open Swagger UI
Navigate to [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs) in your browser to interact with the API endpoints.

---

## Seeded Test Users
To help you test immediately, the following users are pre-configured:

| Username | Password | Role |
| :--- | :--- | :--- |
| `admin` | `admin123` | Admin |
| `analyst` | `analyst123` | Financial Analyst |
| `client` | `client123` | Client |

---

## Running the Automated Integration Tests
An integration test suite `test_app.py` is included to verify all components (Authentication, RBAC permissions, PDF Text Extraction, ChromaDB Indexing, Semantic Search, and Reranking):

```bash
python test_app.py
```
This script generates a temporary two-page financial report PDF, uploads it, indexes it, and runs verification checks automatically.
