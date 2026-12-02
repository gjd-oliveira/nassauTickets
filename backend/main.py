import asyncio
from contextlib import asynccontextmanager
from datetime import datetime, time, timedelta
import logging
import os

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from backend.database.connection import SessionLocal, engine
from backend.models.senha import EstadoSenha, Senha
from backend.models.usuario import PerfilUsuario, Usuario
from backend.routes import atendimento, auth, relatorios, senhas
from backend.security import hash_password

logger = logging.getLogger(__name__)


def _discard_waiting_tickets(closing_date):
    start = datetime.combine(closing_date, time.min)
    end = start + timedelta(days=1)
    with SessionLocal() as db:
        db.query(Senha).filter(
            Senha.estado_atual.in_([EstadoSenha.EMITIDA, EstadoSenha.AGUARDANDO]),
            Senha.data_hora_emissao >= start,
            Senha.data_hora_emissao < end,
        ).update({Senha.estado_atual: EstadoSenha.CANCELADA}, synchronize_session=False)
        db.commit()


async def _discard_at_closing_time():
    last_closed_date = None
    while True:
        now = datetime.now()
        closing = datetime.combine(now.date(), time(hour=17))
        if closing <= now and last_closed_date == now.date():
            closing += timedelta(days=1)
        delay = (closing - now).total_seconds()
        if delay > 0:
            await asyncio.sleep(delay)
        try:
            _discard_waiting_tickets(closing.date())
            last_closed_date = closing.date()
        except SQLAlchemyError:
            logger.exception("Falha ao descartar senhas pendentes no encerramento do expediente.")
            await asyncio.sleep(60)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    login = os.getenv("INITIAL_ADMIN_LOGIN")
    password = os.getenv("INITIAL_ADMIN_PASSWORD")
    if login and password:
        with SessionLocal() as db:
            if db.query(Usuario).count() == 0:
                db.add(
                    Usuario(
                        nome=os.getenv("INITIAL_ADMIN_NAME", "Gestor"),
                        login=login,
                        senha_hash=hash_password(password),
                        perfil=PerfilUsuario.GESTOR,
                    )
                )
                db.commit()
    cleanup_task = asyncio.create_task(_discard_at_closing_time())
    try:
        yield
    finally:
        cleanup_task.cancel()
        try:
            await cleanup_task
        except asyncio.CancelledError:
            pass


app = FastAPI(
    title="nassauTickets API",
    description="API do sistema de controle de atendimento do laboratório.",
    version="1.0.0",
    lifespan=lifespan,
)

origins = [
    origin.strip()
    for origin in os.getenv("FRONTEND_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",")
    if origin.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["Authorization", "Content-Type"],
)

app.include_router(auth.router)
app.include_router(senhas.router)
app.include_router(atendimento.router)
app.include_router(relatorios.router)


@app.get("/")
def root():
    return {"servico": "nassauTickets API", "documentacao": "/docs"}


@app.get("/api/health")
def health():
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except SQLAlchemyError as error:
        raise HTTPException(status_code=503, detail="Banco de dados indisponível.") from error
    return {"status": "ok", "database": "connected"}
