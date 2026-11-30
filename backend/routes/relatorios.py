from datetime import date, datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from backend.database.connection import get_db
from backend.models.atendimento import Atendimento
from backend.models.senha import EstadoSenha, Senha, TipoSenha
from backend.models.usuario import Usuario
from backend.security import get_current_user

router = APIRouter(prefix="/api/relatorios", tags=["Relatórios"])


@router.get("")
def relatorio(
    periodo: str = "diario",
    data: str | None = None,
    db: Session = Depends(get_db),
    _user: Usuario = Depends(get_current_user),
):
    if periodo not in ("diario", "mensal"):
        raise HTTPException(status_code=422, detail="O período deve ser diario ou mensal.")
    try:
        reference = date.fromisoformat(data) if data else date.today()
    except ValueError:
        raise HTTPException(status_code=422, detail="A data deve seguir o formato AAAA-MM-DD.") from None
    start = reference.replace(day=1) if periodo == "mensal" else reference
    if periodo == "mensal":
        end = date(start.year + (start.month == 12), 1 if start.month == 12 else start.month + 1, 1)
    else:
        end = date.fromordinal(start.toordinal() + 1)

    query = (
        db.query(Senha, Atendimento, Usuario)
        .outerjoin(Atendimento, Atendimento.senha_id == Senha.id)
        .outerjoin(Usuario, Usuario.id == Atendimento.atendente_id)
        .filter(Senha.data_hora_emissao >= datetime.combine(start, datetime.min.time()))
        .filter(Senha.data_hora_emissao < datetime.combine(end, datetime.min.time()))
        .order_by(Senha.data_hora_emissao.desc())
    )
    records = query.all()
    issued_by_type = {tipo.value: 0 for tipo in TipoSenha}
    attended_by_type = {tipo.value: 0 for tipo in TipoSenha}
    details = []
    audit = []
    durations = []
    attended_count = 0
    no_show_count = 0
    for ticket, attendance, user in records:
        issued_by_type[ticket.tipo.value] += 1
        done = ticket.estado_atual == EstadoSenha.CONCLUIDA
        if ticket.estado_atual == EstadoSenha.NAO_COMPARECEU:
            no_show_count += 1
        if done:
            attended_count += 1
            attended_by_type[ticket.tipo.value] += 1
        duration_seconds = None
        if attendance and attendance.horario_inicio and attendance.horario_finalizacao:
            duration_seconds = (attendance.horario_finalizacao - attendance.horario_inicio).total_seconds()
            durations.append(duration_seconds)
        details.append(
            {
                "numero": ticket.numero_senha,
                "tipo": ticket.tipo.value,
                "estado": ticket.estado_atual.value,
                "emitida_em": ticket.data_hora_emissao.isoformat(),
                "atendimento_em": attendance.horario_inicio.isoformat()
                if attendance and attendance.horario_inicio
                else None,
                "guiche": attendance.guiche if attendance else None,
                "atendente": user.nome if user else None,
                "tempo_atendimento_segundos": duration_seconds,
            }
        )
        if attendance:
            audit.append(
                {
                    "atendente": user.nome if user else None,
                    "guiche": attendance.guiche,
                    "senha": ticket.numero_senha,
                    "primeira_chamada": attendance.horario_primeira_chamada.isoformat()
                    if attendance.horario_primeira_chamada
                    else None,
                    "segunda_chamada": attendance.horario_segunda_chamada.isoformat()
                    if attendance.horario_segunda_chamada
                    else None,
                    "inicio": attendance.horario_inicio.isoformat() if attendance.horario_inicio else None,
                    "finalizacao": attendance.horario_finalizacao.isoformat()
                    if attendance.horario_finalizacao
                    else None,
                }
            )
    return {
        "periodo": periodo,
        "inicio": start.isoformat(),
        "fim": end.isoformat(),
        "emitidas": len(records),
        "atendidas": attended_count,
        "nao_compareceram": no_show_count,
        "taxa_nao_comparecimento_percentual": no_show_count / len(records) * 100 if records else 0,
        "emitidas_por_tipo": issued_by_type,
        "atendidas_por_tipo": attended_by_type,
        "tempo_medio_atendimento_segundos": sum(durations) / len(durations) if durations else 0,
        "detalhes": details,
        "auditoria": audit,
    }


@router.get("/resumo")
def resumo(db: Session = Depends(get_db), _user: Usuario = Depends(get_current_user)):
    today = date.today()
    month = today.replace(day=1)
    total_today = (
        db.query(func.count(Senha.id))
        .filter(Senha.data_hora_emissao >= datetime.combine(today, datetime.min.time()))
        .scalar()
    )
    total_month = (
        db.query(func.count(Senha.id))
        .filter(Senha.data_hora_emissao >= datetime.combine(month, datetime.min.time()))
        .scalar()
    )
    return {"hoje": total_today, "mes": total_month}
