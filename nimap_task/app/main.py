import os
from fastapi import FastAPI, Depends, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, HTMLResponse
from dotenv import load_dotenv

# Resolve the absolute path of the app directory so paths work from any CWD
_APP_DIR = os.path.dirname(os.path.abspath(__file__))
_STATIC_DIR = os.path.join(_APP_DIR, "static")

from app.database import engine, Base, SessionLocal, get_db
from app.models import Role, User
from app.auth import get_password_hash, get_current_user
from app.routes import auth_routes, role_routes, document_routes, rag_routes

load_dotenv()

# Create SQLite database tables on startup
Base.metadata.create_all(bind=engine)

# Database seeding logic
def seed_database():
    db = SessionLocal()
    try:
        # 1. Seed Roles
        default_roles = ["Admin", "Financial Analyst", "Auditor", "Client"]
        role_objs = {}
        for r_name in default_roles:
            role = db.query(Role).filter(Role.role_name == r_name).first()
            if not role:
                role = Role(role_name=r_name)
                db.add(role)
                db.commit()
                db.refresh(role)
                print(f"Seeded role: {r_name}")
            role_objs[r_name] = role
            
        # 2. Seed Default Admin User for immediate testing
        admin_user = db.query(User).filter(User.username == "admin").first()
        if not admin_user:
            hashed_pwd = get_password_hash("admin123")
            admin_user = User(
                username="admin",
                email="admin@financials.com",
                hashed_password=hashed_pwd
            )
            admin_user.roles.append(role_objs["Admin"])
            db.add(admin_user)
            db.commit()
            print("Seeded default admin user: admin / admin123")
            
        # 3. Seed Default Analyst User for testing
        analyst_user = db.query(User).filter(User.username == "analyst").first()
        if not analyst_user:
            hashed_pwd = get_password_hash("analyst123")
            analyst_user = User(
                username="analyst",
                email="analyst@financials.com",
                hashed_password=hashed_pwd
            )
            analyst_user.roles.append(role_objs["Financial Analyst"])
            db.add(analyst_user)
            db.commit()
            print("Seeded default analyst user: analyst / analyst123")

        # 4. Seed Default Client User for testing
        client_user = db.query(User).filter(User.username == "client").first()
        if not client_user:
            hashed_pwd = get_password_hash("client123")
            client_user = User(
                username="client",
                email="client@financials.com",
                hashed_password=hashed_pwd
            )
            client_user.roles.append(role_objs["Client"])
            db.add(client_user)
            db.commit()
            print("Seeded default client user: client / client123")

    except Exception as e:
        print(f"Error seeding database: {str(e)}")
    finally:
        db.close()

seed_database()

app = FastAPI(
    title="Financial Document Management System API",
    description="A production-style AI-powered backend using FastAPI, SQLite, ChromaDB, and Gemini API for RAG-based financial analysis.",
    version="1.0.0",
    # Swagger docs available at /api/docs — not surfaced in the public UI
    docs_url="/api/docs",
    redoc_url="/api/redoc",
    openapi_url="/api/openapi.json",
)

# CORS middleware configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register API Routers
app.include_router(auth_routes.router)
app.include_router(role_routes.router)
app.include_router(document_routes.router)
app.include_router(rag_routes.router)

@app.get("/users")
def get_all_users(current_user: User = Depends(get_current_user), db=Depends(get_db)):
    if not any(role.role_name == "Admin" for role in current_user.roles):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin access required")
    return db.query(User).all()

# Mount static assets directory so CSS/JS assets (if any) are served
os.makedirs(_STATIC_DIR, exist_ok=True)
app.mount("/static", StaticFiles(directory=_STATIC_DIR), name="static")

@app.get("/", response_class=HTMLResponse, include_in_schema=False)
@app.get("/{rest_of_path:path}", response_class=HTMLResponse, include_in_schema=False)
def serve_spa(rest_of_path: str = ""):
    """Serve the SPA frontend for all non-API routes. Hides backend code from end-users."""
    index_path = os.path.join(_STATIC_DIR, "index.html")
    with open(index_path, "r", encoding="utf-8") as f:
        return HTMLResponse(content=f.read())
