# nassauTickets

Sistema web para controle de atendimento de um laboratório de análises clínicas. A aplicação emite senhas prioritárias, gerais e para retirada de exames; organiza as chamadas, acompanha o atendimento e registra indicadores e auditoria.

## Tecnologias e arquitetura

- **Frontend:** React 19 e Vite; comunica-se com a API por HTTP/JSON.
- **Backend:** Python 3.10+ com FastAPI e SQLAlchemy.
- **Banco de dados:** MySQL 8.0.
- **Fluxo:** totem → API → fila persistida no MySQL; atendente autenticado chama e encerra senhas; painel público consulta as cinco últimas chamadas.
- A ordem de atendimento alterna entre SP e SE/SG, priorizando SE quando as duas filas não prioritárias estão disponíveis. O banco bloqueia registros da fila durante a seleção e mantém contadores diários por tipo para evitar chamadas e números duplicados em concorrência.

## Requisitos

- Node.js LTS e npm.
- Python 3.10 ou superior.
- MySQL 8.0.

## Configuração do banco e da API

1. Crie o banco `sistema_atendimento` no MySQL e aplique `backend/migrations/001_setup_sistema.sql`. Para bancos criados antes da atualização das regras de estados, aplique também `backend/migrations/002_atualiza_estados_e_sequencias.sql`.
2. Copie `.env.example` para `.env` na raiz. Informe os dados do MySQL e gere `JWT_SECRET` com `python -c "import secrets; print(secrets.token_urlsafe(48))"`. Não versione o `.env`.
3. Configure `INITIAL_ADMIN_NAME`, `INITIAL_ADMIN_LOGIN` e `INITIAL_ADMIN_PASSWORD` para criar o primeiro gestor quando a tabela de usuários estiver vazia. A criação é feita na inicialização; remova ou altere a senha após configurar a conta.
4. Instale e execute a API a partir da raiz:

   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r backend\requirements.txt
   uvicorn backend.main:app --reload
   ```

   A documentação interativa fica em `http://localhost:8000/docs`; a verificação de conexão com o banco fica em `http://localhost:8000/api/health`.

## Configuração e execução do frontend

```powershell
cd frontend
Copy-Item .env.example .env
npm install
npm run dev
```

O Vite inicia em `http://localhost:5173`. Ajuste `VITE_API_URL` em `frontend/.env` se a API estiver em outro endereço. O backend permite por padrão as origens locais do Vite; configure `FRONTEND_ORIGINS` no `.env` para outros endereços.

Para o deploy no GitHub Pages, configure a variável de repositório `VITE_API_URL` com a URL pública da API e inclua a origem do site em `FRONTEND_ORIGINS` no ambiente do backend. O workflow publica apenas o frontend; a API e o MySQL precisam estar hospedados separadamente.

## Funcionalidades integradas

- Emissão anônima de senhas com sequência diária por tipo (`YYMMDD-PPNNN`, por exemplo `261130-SP001`, onde `PP` é SP/SG/SE e `NNN` é a sequência de três dígitos).
- Login do atendente/gestor, chamada da próxima senha, chamada novamente com anúncio de “Última chamada”, registro de não comparecimento após a segunda chamada, início e finalização do atendimento.
- Painel público com as cinco últimas chamadas, guichê e atualização automática.
- Relatórios diários e mensais com contagens por tipo, tempos médios, detalhamento e auditoria.
- A taxa real de não comparecimento (por volta de 5%, conforme o uso) fica mensurável nos relatórios; uma senha só recebe esse estado depois da segunda chamada sem atendimento.
- A API descarta automaticamente as senhas ainda aguardando atendimento às 17h; a emissão funciona entre 7h e 17h. Os horários usam o fuso local do servidor.

## Desenvolvimento

O frontend pode ser verificado com `npm run lint` e `npm run build` no diretório `frontend`. Os testes de regras de fila ficam em `backend/tests` e podem ser executados com `python -m pytest backend\tests`.

O trabalho de desenvolvimento deve ocorrer na branch `dev`; a integração para entrega é feita por merge em `main`.

## Membros

| Nome | Matrícula | Papel |
|---|---|---|
| A preencher | A preencher | Scrum Master |
| A preencher | A preencher | Desenvolvedor |
| A preencher | A preencher | Desenvolvedor |
| A preencher | A preencher | Testador |
| A preencher | A preencher | Documentador |
