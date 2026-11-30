from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

from backend.database.connection import get_db
from backend.models.atendimento import Atendimento
from backend.models.senha import EstadoSenha, Senha
from backend.models.usuario import Usuario
from backend.security import get_current_user
from backend.services.atendimento_service import chamar_proxima

router = APIRouter(prefix="/api/atendimentos", tags=["Atendimentos"])


class ChamadaRequest(BaseModel):
    guiche: str = Field(min_length=1, max_length=10)


def _serialize(atendimento: Atendimento):
    ticket = atendimento.senha
    chamada = atendimento.horario_segunda_chamada or atendimento.horario_primeira_chamada
    return {
        "id": ticket.id,
        "atendimento_id": atendimento.id,
        "numero": ticket.numero_senha,
        "tipo": ticket.tipo.value,
        "estado": ticket.estado_atual.value,
        "guiche": atendimento.guiche,
        "emitida_em": ticket.data_hora_emissao.isoformat(),
        "primeira_chamada": atendimento.horario_primeira_chamada.isoformat()
        if atendimento.horario_primeira_chamada
        else None,
        "segunda_chamada": atendimento.horario_segunda_chamada.isoformat()
        if atendimento.horario_segunda_chamada
        else None,
        "chamada_em": chamada.isoformat() if chamada else None,
        "inicio": atendimento.horario_inicio.isoformat() if atendimento.horario_inicio else None,
        "finalizacao": atendimento.horario_finalizacao.isoformat()
        if atendimento.horario_finalizacao
        else None,
    }


@router.post("/chamar")
def chamar(
    payload: ChamadaRequest,
    db: Session = Depends(get_db),
    user: Usuario = Depends(get_current_user),
):
    now = datetime.now()
    if now.hour < 7:
        raise HTTPException(status_code=409, detail="O atendimento começa às 7h.")
    if now.hour >= 17:
        db.query(Senha).filter(
            Senha.estado_atual.in_([EstadoSenha.EMITIDA, EstadoSenha.AGUARDANDO])
        ).update({Senha.estado_atual: EstadoSenha.CANCELADA}, synchronize_session=False)
        db.commit()
        return {"senha": None, "mensagem": "Expediente encerrado. As senhas que aguardavam foram descartadas."}

    active = (
        db.query(Atendimento.id)
        .join(Senha, Atendimento.senha_id == Senha.id)
        .filter(
            Atendimento.atendente_id == user.id,
            Atendimento.horario_finalizacao.is_(None),
            Senha.estado_atual.in_(
                [
                    EstadoSenha.CHAMADA,
                    EstadoSenha.EM_ATENDIMENTO,
                ]
            ),
        )
        .first()
    )
    if active:
        raise HTTPException(status_code=409, detail="Finalize ou conclua a senha atual antes de chamar outra.")

    abandoned = (
        db.query(Senha)
        .filter(Senha.estado_atual == EstadoSenha.CHAMADA_NOVAMENTE)
        .with_for_update()
        .all()
    )
    for ticket in abandoned:
        ticket.estado_atual = EstadoSenha.NAO_COMPARECEU

    queue = (
        db.query(Senha)
        .filter(Senha.estado_atual.in_([EstadoSenha.EMITIDA, EstadoSenha.AGUARDANDO]))
        .order_by(Senha.data_hora_emissao, Senha.id)
        .with_for_update(skip_locked=True)
        .all()
    )
    previous = (
        db.query(Senha.tipo)
        .join(Atendimento, Atendimento.senha_id == Senha.id)
        .filter(Atendimento.horario_primeira_chamada.isnot(None))
        .order_by(
            func.coalesce(Atendimento.horario_segunda_chamada, Atendimento.horario_primeira_chamada).desc(),
            Atendimento.id.desc(),
        )
        .first()
    )
    last_type = previous[0].value if previous else None
    candidates = [
        {"id": ticket.id, "numero": ticket.numero_senha, "estado": "AGUARDANDO"}
        for ticket in queue
    ]
    selected = chamar_proxima(candidates, last_type)
    if selected is None:
        db.commit()
        return {"senha": None, "mensagem": "Não há senhas aguardando atendimento."}

    ticket = next(item for item in queue if item.id == selected["id"])
    now = datetime.now()
    ticket.estado_atual = EstadoSenha.CHAMADA
    attendance = Atendimento(
        senha=ticket,
        atendente_id=user.id,
        guiche=payload.guiche.strip(),
        horario_primeira_chamada=now,
    )
    db.add(attendance)
    db.commit()
    db.refresh(attendance)
    return {"senha": _serialize(attendance)}


@router.post("/{senha_id}/chamar-novamente")
def chamar_novamente(
    senha_id: int,
    db: Session = Depends(get_db),
    user: Usuario = Depends(get_current_user),
):
    attendance = (
        db.query(Atendimento)
        .options(joinedload(Atendimento.senha))
        .filter(Atendimento.senha_id == senha_id, Atendimento.atendente_id == user.id)
        .with_for_update()
        .first()
    )
    if attendance is None or attendance.senha.estado_atual != EstadoSenha.CHAMADA:
        raise HTTPException(status_code=409, detail="A senha não pode ser chamada novamente.")
    if attendance.horario_segunda_chamada is not None:
        raise HTTPException(status_code=409, detail="A senha já recebeu as duas chamadas.")
    attendance.horario_segunda_chamada = datetime.now()
    attendance.senha.estado_atual = EstadoSenha.CHAMADA_NOVAMENTE
    db.commit()
    db.refresh(attendance)
    return {"senha": _serialize(attendance), "mensagem": "Última chamada."}


@router.post("/{senha_id}/nao-compareceu")
def nao_compareceu(
    senha_id: int,
    db: Session = Depends(get_db),
    user: Usuario = Depends(get_current_user),
):
    attendance = (
        db.query(Atendimento)
        .options(joinedload(Atendimento.senha))
        .filter(Atendimento.senha_id == senha_id, Atendimento.atendente_id == user.id)
        .with_for_update()
        .first()
    )
    if attendance is None or attendance.senha.estado_atual != EstadoSenha.CHAMADA_NOVAMENTE:
        raise HTTPException(
            status_code=409,
            detail="A senha só pode ser marcada como não compareceu após a segunda chamada.",
        )
    attendance.senha.estado_atual = EstadoSenha.NAO_COMPARECEU
    attendance.horario_finalizacao = datetime.now()
    db.commit()
    db.refresh(attendance)
    return {"senha": _serialize(attendance)}


@router.post("/{senha_id}/iniciar")
def iniciar(
    senha_id: int,
    db: Session = Depends(get_db),
    user: Usuario = Depends(get_current_user),
):
    attendance = (
        db.query(Atendimento)
        .options(joinedload(Atendimento.senha))
        .filter(Atendimento.senha_id == senha_id, Atendimento.atendente_id == user.id)
        .with_for_update()
        .first()
    )
    if attendance is None or attendance.senha.estado_atual not in (
        EstadoSenha.CHAMADA,
        EstadoSenha.CHAMADA_NOVAMENTE,
    ):
        raise HTTPException(status_code=409, detail="A senha não está pronta para iniciar o atendimento.")
    attendance.senha.estado_atual = EstadoSenha.EM_ATENDIMENTO
    attendance.horario_inicio = datetime.now()
    db.commit()
    db.refresh(attendance)
    return {"senha": _serialize(attendance)}


@router.post("/{senha_id}/finalizar")
def finalizar(
    senha_id: int,
    db: Session = Depends(get_db),
    user: Usuario = Depends(get_current_user),
):
    attendance = (
        db.query(Atendimento)
        .options(joinedload(Atendimento.senha))
        .filter(Atendimento.senha_id == senha_id, Atendimento.atendente_id == user.id)
        .with_for_update()
        .first()
    )
    if attendance is None or attendance.senha.estado_atual != EstadoSenha.EM_ATENDIMENTO:
        raise HTTPException(status_code=409, detail="Não há atendimento iniciado para finalizar.")
    attendance.senha.estado_atual = EstadoSenha.CONCLUIDA
    attendance.horario_finalizacao = datetime.now()
    db.commit()
    db.refresh(attendance)
    return {"senha": _serialize(attendance)}


@router.get("/atual")
def atendimento_atual(db: Session = Depends(get_db), user: Usuario = Depends(get_current_user)):
    attendance = (
        db.query(Atendimento)
        .options(joinedload(Atendimento.senha))
        .join(Senha, Atendimento.senha_id == Senha.id)
        .filter(
            Atendimento.atendente_id == user.id,
            Atendimento.horario_finalizacao.is_(None),
            Senha.estado_atual.in_(
                [
                    EstadoSenha.CHAMADA,
                    EstadoSenha.CHAMADA_NOVAMENTE,
                    EstadoSenha.EM_ATENDIMENTO,
                ]
            ),
        )
        .order_by(Atendimento.id.desc())
        .first()
    )
    return {"senha": _serialize(attendance) if attendance else None}


@router.get("/painel")
def painel(db: Session = Depends(get_db)):
    calls = (
        db.query(Atendimento)
        .options(joinedload(Atendimento.senha))
        .join(Senha, Atendimento.senha_id == Senha.id)
        .filter(Atendimento.horario_primeira_chamada.isnot(None))
        .order_by(
            func.coalesce(Atendimento.horario_segunda_chamada, Atendimento.horario_primeira_chamada).desc(),
            Atendimento.id.desc(),
        )
        .limit(5)
        .all()
    )
    return {"senhas": [_serialize(attendance) for attendance in calls]}
