from datetime import datetime

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.database.connection import Base
from backend.models.atendimento import Atendimento
from backend.models.senha import EstadoSenha, Senha, TipoSenha
from backend.models.usuario import PerfilUsuario, Usuario
from backend.routes.atendimento import nao_compareceu


@pytest.fixture
def atendimento_db():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    user = Usuario(
        nome="Atendente",
        login="atendente",
        senha_hash="hash",
        perfil=PerfilUsuario.AGENTE,
    )
    ticket = Senha(
        numero_senha="261130-SP001",
        tipo=TipoSenha.SP,
        estado_atual=EstadoSenha.CHAMADA_NOVAMENTE,
    )
    attendance = Atendimento(
        senha=ticket,
        atendente=user,
        guiche="1",
        horario_primeira_chamada=datetime.now(),
        horario_segunda_chamada=datetime.now(),
    )
    session.add_all([user, ticket, attendance])
    session.commit()
    yield session, user, ticket, attendance
    session.close()
    engine.dispose()


def test_nao_compareceu_encerra_senha_apos_segunda_chamada(atendimento_db):
    db, user, ticket, attendance = atendimento_db

    result = nao_compareceu(ticket.id, db, user)

    assert result["senha"]["estado"] == EstadoSenha.NAO_COMPARECEU.value
    assert result["senha"]["finalizacao"] is not None
    assert attendance.horario_finalizacao is not None


def test_nao_compareceu_rejeita_senha_sem_segunda_chamada(atendimento_db):
    db, user, ticket, _ = atendimento_db
    ticket.estado_atual = EstadoSenha.CHAMADA
    db.commit()

    with pytest.raises(HTTPException) as error:
        nao_compareceu(ticket.id, db, user)

    assert error.value.status_code == 409
