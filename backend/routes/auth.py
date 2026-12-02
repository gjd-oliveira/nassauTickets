from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.database.connection import get_db
from backend.models.usuario import Usuario
from backend.security import create_access_token, get_current_user, verify_password

router = APIRouter(prefix="/api/auth", tags=["Autenticação"])


class Credenciais(BaseModel):
    login: str = Field(min_length=1, max_length=50)
    senha: str = Field(min_length=1, max_length=200)


@router.post("/login")
def login(credenciais: Credenciais, db: Session = Depends(get_db)):
    user = db.query(Usuario).filter(Usuario.login == credenciais.login).first()
    if user is None or not user.ativo or not verify_password(credenciais.senha, user.senha_hash):
        raise HTTPException(status_code=401, detail="Login ou senha inválidos.")
    return {
        "access_token": create_access_token(user),
        "token_type": "bearer",
        "usuario": {"id": user.id, "nome": user.nome, "perfil": user.perfil.value},
    }


@router.get("/me")
def me(user: Usuario = Depends(get_current_user)):
    return {"id": user.id, "nome": user.nome, "login": user.login, "perfil": user.perfil.value}
