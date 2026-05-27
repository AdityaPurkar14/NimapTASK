from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from typing import List

from app.database import get_db
from app.models import Role, User
from app.schemas import RoleCreate, RoleResponse, UserResponse
from app.auth import RoleChecker, get_current_user

router = APIRouter(prefix="/roles", tags=["Role Management"])

# Admin-only checker
admin_only = RoleChecker(["Admin"])

@router.post("/", response_model=RoleResponse, status_code=status.HTTP_201_CREATED)
def create_role(role: RoleCreate, db: Session = Depends(get_db), current_user: User = Depends(admin_only)):
    # Check if role exists
    existing = db.query(Role).filter(Role.role_name == role.role_name).first()
    if existing:
        raise HTTPException(status_code=400, detail="Role already exists")
    new_role = Role(role_name=role.role_name)
    db.add(new_role)
    db.commit()
    db.refresh(new_role)
    return new_role

@router.get("/", response_model=List[RoleResponse])
def list_roles(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    return db.query(Role).all()

@router.post("/assign", response_model=UserResponse)
def assign_role(username: str, role_name: str, db: Session = Depends(get_db), current_user: User = Depends(admin_only)):
    user = db.query(User).filter(User.username == username).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
        
    role = db.query(Role).filter(Role.role_name == role_name).first()
    if not role:
        raise HTTPException(status_code=404, detail="Role not found")
        
    if role in user.roles:
        raise HTTPException(status_code=400, detail="User already has this role")
        
    user.roles.append(role)
    db.commit()
    db.refresh(user)
    return user
