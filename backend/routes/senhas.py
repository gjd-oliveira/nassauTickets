from datetime import date, datetime
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.orm import Session

from backend.database.connection import get_db
from backend.models.senha import EstadoSenha, Senha, SequenciaSenha, TipoSenha

router = APIRouter(prefix="/api/senhas", tags=["Senhas"])


class NovaSenha(BaseModel):
    tipo: TipoSenha


def _insert_counter(db: Session, issued_date: date, tipo: TipoSenha):
    dialect = db.get_bind().dialect.name
    if dialect == "mysql":
        db.execute(
            text(
                "INSERT INTO sequencias_senhas (data_emissao, tipo, ultima_sequencia) "
                "VALUES (:data, :tipo, 0) ON DUPLICATE KEY UPDATE data_emissao = VALUES(data_emissao)"
            ),
            {"data": issued_date, "tipo": tipo.value},
        )
    elif dialect == "sqlite":
        db.execute(
            text(
                "INSERT INTO sequencias_senhas (data_emissao, tipo, ultima_sequencia) "
                "VALUES (:data, :tipo, 0) ON CONFLICT(data_emissao, tipo) DO NOTHING"
            ),
            {"data": issued_date.isoformat(), "tipo": tipo.value},
        )
    else:
        raise HTTPException(status_code=503, detail="Banco de dados não suportado para emissão.")


@router.post("", status_code=201)
def emitir_senha(payload: NovaSenha, db: Session = Depends(get_db)):
    now = datetime.now()
    if now.hour < 7 or now.hour >= 17:
        raise HTTPException(status_code=409, detail="A emissão de senhas funciona das 7h às 17h.")
    _insert_counter(db, now.date(), payload.tipo)
    counter = (
        db.query(SequenciaSenha)
        .filter(SequenciaSenha.data_emissao == now.date(), SequenciaSenha.tipo == payload.tipo)
        .with_for_update()
        .one()
    )
    if counter.ultima_sequencia >= 999:
        db.rollback()
        raise HTTPException(status_code=409, detail="Limite diário de senhas para esta prioridade atingido.")
    counter.ultima_sequencia += 1
    numero = f"{now:%y%m%d}-{payload.tipo.value}{counter.ultima_sequencia:03d}"
    ticket = Senha(
        numero_senha=numero,
        tipo=payload.tipo,
        estado_atual=EstadoSenha.EMITIDA,
        data_hora_emissao=now,
    )
    db.add(ticket)
    db.commit()
    db.refresh(ticket)
    return {
        "id": ticket.id,
        "numero": ticket.numero_senha,
        "tipo": ticket.tipo.value,
        "estado": ticket.estado_atual.value,
        "emitida_em": ticket.data_hora_emissao.isoformat(),
    }


@router.get("/{numero}")
def consultar_senha(numero: str, db: Session = Depends(get_db)):
    ticket = db.query(Senha).filter(Senha.numero_senha == numero).first()
    if ticket is None:
        raise HTTPException(status_code=404, detail="Senha não encontrada.")
    return {
        "id": ticket.id,
        "numero": ticket.numero_senha,
        "tipo": ticket.tipo.value,
        "estado": ticket.estado_atual.value,
        "emitida_em": ticket.data_hora_emissao.isoformat(),
    }
