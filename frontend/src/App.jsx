import { useCallback, useEffect, useRef, useState } from 'react'
import { api, clearSession, getSavedUser, getToken, saveSession } from './services/api'

const TYPES = [
  { code: 'SP', title: 'Prioritária', note: 'Gestantes, idosos e atendimento preferencial' },
  { code: 'SG', title: 'Geral', note: 'Atendimento por ordem de chegada' },
  { code: 'SE', title: 'Retirada de exames', note: 'Retire resultados e documentos' },
]

function formatTime(value) {
  if (!value) return '—'
  return new Intl.DateTimeFormat('pt-BR', { hour: '2-digit', minute: '2-digit' }).format(new Date(value))
}

function speakCall(ticket, lastCall = false) {
  if (!window.speechSynthesis || !window.SpeechSynthesisUtterance) return
  window.speechSynthesis.cancel()
  const notice = lastCall ? 'Última chamada. ' : ''
  const utterance = new SpeechSynthesisUtterance(
    `${notice}Senha ${ticket.tipo === 'SP' ? 'prioritária' : ticket.tipo === 'SE' ? 'retirada de exames' : 'geral'}, ${ticket.numero.split('-').at(-1)}, guichê ${ticket.guiche}.`,
  )
  utterance.lang = 'pt-BR'
  window.speechSynthesis.speak(utterance)
}

function App() {
  const [page, setPage] = useState('totem')
  const [token, setToken] = useState(getToken)
  const [user, setUser] = useState(getSavedUser)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [receipt, setReceipt] = useState(null)
  const [panelTickets, setPanelTickets] = useState([])
  const [current, setCurrent] = useState(null)
  const [guiche, setGuiche] = useState('1')
  const [login, setLogin] = useState('')
  const [password, setPassword] = useState('')
  const [period, setPeriod] = useState('diario')
  const [reportDate, setReportDate] = useState(new Date().toISOString().slice(0, 10))
  const [report, setReport] = useState(null)
  const [loading, setLoading] = useState(false)
  const [audioEnabled, setAudioEnabled] = useState(false)
  const lastPanelCall = useRef(undefined)

  useEffect(() => {
    if (!token) return
    api('/api/auth/me', { token })
      .then(setUser)
      .catch(() => {
        clearSession()
        setToken(null)
        setUser(null)
      })
  }, [token])

  const loadPanel = useCallback(async () => {
    try {
      const data = await api('/api/atendimentos/painel')
      setPanelTickets(data.senhas)
      const latest = data.senhas[0]
      const callKey = latest ? `${latest.id}:${latest.chamada_em}` : null
      if (lastPanelCall.current === null) {
        lastPanelCall.current = callKey
      } else if (callKey && callKey !== lastPanelCall.current) {
        lastPanelCall.current = callKey
        if (audioEnabled) speakCall(latest, Boolean(latest.segunda_chamada))
      }
    } catch (requestError) {
      setError(requestError.message)
    }
  }, [audioEnabled])

  useEffect(() => {
    if (page !== 'painel') return undefined
    const initialLoad = window.setTimeout(() => loadPanel(), 0)
    const timer = window.setInterval(() => loadPanel(), 5000)
    return () => {
      window.clearTimeout(initialLoad)
      window.clearInterval(timer)
    }
  }, [page, loadPanel])

  const loadCurrent = useCallback(async (activeToken = token) => {
    const data = await api('/api/atendimentos/atual', { token: activeToken })
    setCurrent(data.senha)
  }, [token])

  useEffect(() => {
    if (page !== 'atendente' || !token) return
    const initialLoad = window.setTimeout(() => {
      loadCurrent().catch((requestError) => setError(requestError.message))
    }, 0)
    return () => window.clearTimeout(initialLoad)
  }, [page, token, loadCurrent])

  async function submitTicket(type) {
    setError('')
    setNotice('')
    setReceipt(null)
    setLoading(true)
    try {
      const ticket = await api('/api/senhas', {
        method: 'POST',
        body: JSON.stringify({ tipo: type }),
      })
      setReceipt(ticket)
    } catch (requestError) {
      setError(requestError.message)
    } finally {
      setLoading(false)
    }
  }

  async function submitLogin(event) {
    event.preventDefault()
    setError('')
    setLoading(true)
    try {
      const data = await api('/api/auth/login', {
        method: 'POST',
        body: JSON.stringify({ login, senha: password }),
      })
      saveSession(data.access_token, data.usuario)
      setToken(data.access_token)
      setUser(data.usuario)
      setPassword('')
      setPage('atendente')
    } catch (requestError) {
      setError(requestError.message)
    } finally {
      setLoading(false)
    }
  }

  async function callNext(event) {
    event.preventDefault()
    setError('')
    setNotice('')
    setLoading(true)
    try {
      const data = await api('/api/atendimentos/chamar', {
        method: 'POST',
        token,
        body: JSON.stringify({ guiche }),
      })
      setCurrent(data.senha)
      if (data.senha) speakCall(data.senha)
      else setNotice(data.mensagem)
      await loadPanel()
    } catch (requestError) {
      setError(requestError.message)
    } finally {
      setLoading(false)
    }
  }

  async function updateCurrent(action) {
    if (!current) return
    setError('')
    setNotice('')
    setLoading(true)
    try {
      const data = await api(`/api/atendimentos/${current.id}/${action}`, {
        method: 'POST',
        token,
      })
      setCurrent(data.senha)
      if (action === 'chamar-novamente') {
        speakCall(data.senha, true)
        setNotice(data.mensagem)
      }
      if (action === 'finalizar') {
        setNotice('Atendimento finalizado.')
        setCurrent(null)
      }
      if (action === 'nao-compareceu') {
        setNotice('Senha encerrada como não compareceu.')
        setCurrent(null)
      }
      await loadPanel()
    } catch (requestError) {
      setError(requestError.message)
    } finally {
      setLoading(false)
    }
  }

  async function loadReport(event) {
    event.preventDefault()
    setError('')
    setLoading(true)
    try {
      const query = new URLSearchParams({ periodo: period, data: reportDate })
      const data = await api(`/api/relatorios?${query}`, { token })
      setReport(data)
    } catch (requestError) {
      setError(requestError.message)
    } finally {
      setLoading(false)
    }
  }

  function signOut() {
    clearSession()
    setToken(null)
    setUser(null)
    setCurrent(null)
    setPage('totem')
  }

  return (
    <div className="app-shell">
      <header className="topbar">
        <button className="brand" onClick={() => setPage('totem')} aria-label="Página inicial">
          <span className="brand-mark">n</span>
          <span>nassau<span className="brand-light">Tickets</span></span>
        </button>
        <nav className="main-nav" aria-label="Navegação principal">
          <button className={page === 'totem' ? 'active' : ''} onClick={() => { setError(''); setPage('totem') }}>Emitir senha</button>
          <button className={page === 'painel' ? 'active' : ''} onClick={() => { setError(''); setPage('painel') }}>Painel</button>
          {user ? (
            <>
              <button className={page === 'atendente' ? 'active' : ''} onClick={() => { setError(''); setPage('atendente') }}>Atendimento</button>
              <button className={page === 'relatorios' ? 'active' : ''} onClick={() => { setError(''); setPage('relatorios') }}>Relatórios</button>
              <button className="user-chip" onClick={signOut}>{user.nome} · Sair</button>
            </>
          ) : (
            <button className="nav-login" onClick={() => { setError(''); setPage('login') }}>Acesso do atendente <span aria-hidden="true">↗</span></button>
          )}
        </nav>
      </header>

      <main>
        {error && <div className="alert alert-error" role="alert"><span>!</span>{error}<button onClick={() => setError('')} aria-label="Fechar aviso">×</button></div>}
        {notice && <div className="alert alert-success" role="status"><span>✓</span>{notice}<button onClick={() => setNotice('')} aria-label="Fechar aviso">×</button></div>}

        {page === 'totem' && (
          <section className="totem-page">
            <div className="hero">
              <span className="eyebrow"><span className="live-dot" /> LABORATÓRIO DE ANÁLISES CLÍNICAS</span>
              <h1>Seu atendimento<br />começa <span>por aqui.</span></h1>
              <p>Selecione o tipo de atendimento para retirar sua senha. Em instantes, ela será chamada no painel.</p>
            </div>
            <div className="ticket-layout">
              <div className="ticket-options">
                <h2>Como podemos ajudar?</h2>
                <p className="section-caption">Toque em uma opção para emitir sua senha</p>
                <div className="type-list">
                  {TYPES.map((type, index) => (
                    <button className={`type-card type-${type.code.toLowerCase()}`} key={type.code} disabled={loading} onClick={() => submitTicket(type.code)}>
                      <span className="type-icon">{type.code}</span>
                      <span className="type-info"><strong>{type.title}</strong><small>{type.note}</small></span>
                      <span className="type-arrow" aria-hidden="true">↗</span>
                      <span className="type-number">0{index + 1}</span>
                    </button>
                  ))}
                </div>
              </div>
              <aside className={`receipt-card ${receipt ? 'receipt-ready' : ''}`} aria-live="polite">
                {receipt ? (
                  <>
                    <span className="receipt-kicker"><span className="check-mark">✓</span> SENHA EMITIDA</span>
                    <div className="ticket-number">{receipt.numero}</div>
                    <span className="receipt-type">{TYPES.find((item) => item.code === receipt.tipo)?.title}</span>
                    <div className="receipt-divider" />
                    <p>Guarde sua senha e acompanhe as chamadas no painel.</p>
                    <button className="text-button" onClick={() => setReceipt(null)}>Emitir outra senha <span>↗</span></button>
                  </>
                ) : (
                  <>
                    <div className="receipt-decoration"><span>n</span></div>
                    <span className="receipt-kicker">SIMPLES E RÁPIDO</span>
                    <h3>Retire sua senha</h3>
                    <p>Escolha uma das opções ao lado. Sua senha aparecerá aqui.</p>
                    <div className="receipt-divider" />
                    <div className="receipt-hint"><span>i</span><span>Precisa de ajuda? Nossa equipe está pronta para atender você.</span></div>
                  </>
                )}
              </aside>
            </div>
            <div className="hours-note"><span className="clock-icon">◷</span> Atendimento de segunda a sexta, das <strong>7h às 17h</strong></div>
          </section>
        )}

        {page === 'painel' && (
          <section className="content-page panel-page">
            <div className="page-heading">
              <span className="eyebrow"><span className="live-dot" /> ATUALIZAÇÃO AUTOMÁTICA</span>
              <h1>Painel de chamadas</h1>
              <p>Acompanhe as últimas senhas chamadas. Fique atento ao áudio e dirija-se ao guichê indicado.</p>
              <button className="audio-toggle" onClick={() => setAudioEnabled((enabled) => !enabled)}>{audioEnabled ? 'Áudio ativado ✓' : 'Ativar áudio das chamadas'}</button>
            </div>
            <div className="panel-banner">
              <div><span className="panel-label">ÚLTIMA CHAMADA</span><strong>{panelTickets[0]?.numero || '—'}</strong></div>
              <div className="panel-counter"><span>GUICHÊ</span><strong>{panelTickets[0]?.guiche || '—'}</strong></div>
              <div className="panel-type"><span>PRIORIDADE</span><strong>{panelTickets[0]?.tipo || '—'}</strong></div>
            </div>
            <div className="panel-list-heading"><h2>Chamadas recentes</h2><span>Últimas 5 senhas</span></div>
            {panelTickets.length ? (
              <div className="panel-table">
                <div className="panel-row panel-table-head"><span>Senha</span><span>Tipo</span><span>Guichê</span><span>Horário</span></div>
                {panelTickets.map((ticket, index) => (
                  <div className={`panel-row ${index === 0 ? 'current-call' : ''}`} key={`${ticket.id}-${ticket.chamada_em}`}>
                    <strong>{ticket.numero}</strong><span><i className={`priority-dot ${ticket.tipo.toLowerCase()}`} />{TYPES.find((item) => item.code === ticket.tipo)?.title}</span><strong className="desk-number">{ticket.guiche}</strong><span>{formatTime(ticket.chamada_em)}</span>
                  </div>
                ))}
              </div>
            ) : <div className="empty-state"><span>◷</span><strong>Nenhuma chamada por enquanto</strong><p>As senhas chamadas aparecerão aqui.</p></div>}
          </section>
        )}

        {page === 'login' && (
          <section className="content-page login-page">
            <form className="login-card" onSubmit={submitLogin}>
              <span className="eyebrow">ÁREA DA EQUIPE</span>
              <h1>Bem-vindo de volta.</h1>
              <p>Acesse sua conta para gerenciar a fila de atendimento.</p>
              <label htmlFor="login">Usuário</label>
              <input id="login" autoComplete="username" value={login} onChange={(event) => setLogin(event.target.value)} required />
              <label htmlFor="password">Senha</label>
              <input id="password" type="password" autoComplete="current-password" value={password} onChange={(event) => setPassword(event.target.value)} required />
              <button className="primary-button full-button" disabled={loading}>{loading ? 'Entrando…' : 'Entrar na plataforma'} <span>→</span></button>
              <button type="button" className="back-link" onClick={() => setPage('totem')}>← Voltar ao totem</button>
            </form>
          </section>
        )}

        {page === 'atendente' && user && (
          <section className="content-page">
            <div className="page-heading">
              <span className="eyebrow">CENTRAL DE ATENDIMENTO</span>
              <h1>Olá, {user.nome.split(' ')[0]}.</h1>
              <p>Gerencie as chamadas e acompanhe sua fila de atendimento.</p>
            </div>
            <div className="attendant-grid">
              <form className="next-card" onSubmit={callNext}>
                <span className="card-overline">PRÓXIMO ATENDIMENTO</span>
                {current ? (
                  <>
                    <span className={`current-type type-badge ${current.tipo.toLowerCase()}`}>{current.tipo} · {TYPES.find((item) => item.code === current.tipo)?.title}</span>
                    <strong className="current-number">{current.numero}</strong>
                    <span className="current-status">Status: {current.estado}</span>
                  </>
                ) : (
                  <div className="no-current"><span>◷</span><strong>Pronto para chamar</strong><p>Chame a próxima senha para começar.</p></div>
                )}
                <label htmlFor="guiche">Guichê de atendimento</label>
                <div className="call-controls"><input id="guiche" value={guiche} onChange={(event) => setGuiche(event.target.value)} maxLength={10} required /><button className="primary-button" disabled={loading || Boolean(current)}>Chamar próxima <span>→</span></button></div>
                {current && current.estado !== 'Em Atendimento' && (
                  <div className="action-row">
                    {current.estado !== 'Chamada Novamente' && <button type="button" className="secondary-button" disabled={loading || Boolean(current.segunda_chamada)} onClick={() => updateCurrent('chamar-novamente')}>Chamar novamente</button>}
                    {current.estado === 'Chamada Novamente' && <button type="button" className="secondary-button" disabled={loading} onClick={() => updateCurrent('nao-compareceu')}>Não compareceu</button>}
                    <button type="button" className="primary-button" disabled={loading} onClick={() => updateCurrent('iniciar')}>Iniciar atendimento</button>
                  </div>
                )}
                {current?.estado === 'Em Atendimento' && <button type="button" className="primary-button full-button finish-button" disabled={loading} onClick={() => updateCurrent('finalizar')}>Finalizar atendimento <span>✓</span></button>}
              </form>
              <div className="attendant-side">
                <div className="side-info-card"><span className="info-icon">◎</span><div><strong>Atendimento seguro</strong><p>As chamadas e horários ficam registrados para auditoria.</p></div></div>
                <div className="side-info-card"><span className="info-icon">◷</span><div><strong>Horário de funcionamento</strong><p>Segunda a sexta-feira<br />Das 7h às 17h</p></div></div>
                <button className="outline-button" onClick={() => setPage('painel')}>Abrir painel de chamadas <span>↗</span></button>
              </div>
            </div>
          </section>
        )}

        {page === 'relatorios' && user && (
          <section className="content-page">
            <div className="page-heading">
              <span className="eyebrow">ACOMPANHAMENTO</span>
              <h1>Relatórios</h1>
              <p>Consulte indicadores, atendimentos detalhados e registros de auditoria.</p>
            </div>
            <form className="report-filters" onSubmit={loadReport}>
              <label>Período<select value={period} onChange={(event) => setPeriod(event.target.value)}><option value="diario">Diário</option><option value="mensal">Mensal</option></select></label>
              <label>Data de referência<input type="date" value={reportDate} onChange={(event) => setReportDate(event.target.value)} required /></label>
              <button className="primary-button" disabled={loading}>Gerar relatório <span>→</span></button>
            </form>
            {report && (
              <>
                <div className="report-summary">
                  <article><span>SENHAS EMITIDAS</span><strong>{report.emitidas}</strong></article>
                  <article><span>SENHAS ATENDIDAS</span><strong>{report.atendidas}</strong></article>
                  <article><span>TEMPO MÉDIO</span><strong>{Math.round(report.tempo_medio_atendimento_segundos / 60)} <small>min</small></strong></article>
                  <article><span>NÃO COMPARECERAM</span><strong>{report.nao_compareceram} <small>({report.taxa_nao_comparecimento_percentual.toFixed(1)}%)</small></strong></article>
                </div>
                <div className="report-types">
                  {TYPES.map((item) => <article key={item.code}><span>{item.code} · {item.title}</span><strong>{report.emitidas_por_tipo[item.code] || 0} <small>emitidas</small></strong><span>{report.atendidas_por_tipo[item.code] || 0} atendidas</span></article>)}
                </div>
                <div className="report-section"><h2>Detalhamento de senhas</h2><div className="table-scroll"><table><thead><tr><th>Senha</th><th>Tipo</th><th>Status</th><th>Emitida</th><th>Atendimento</th><th>Guichê</th></tr></thead><tbody>{report.detalhes.map((ticket) => <tr key={ticket.numero}><td>{ticket.numero}</td><td>{ticket.tipo}</td><td>{ticket.estado}</td><td>{formatTime(ticket.emitida_em)}</td><td>{formatTime(ticket.atendimento_em)}</td><td>{ticket.guiche || '—'}</td></tr>)}</tbody></table></div></div>
                <div className="report-section"><h2>Auditoria de chamadas</h2><div className="table-scroll"><table><thead><tr><th>Senha</th><th>Atendente</th><th>Guichê</th><th>1ª chamada</th><th>2ª chamada</th><th>Início</th><th>Finalização</th></tr></thead><tbody>{report.auditoria.map((item) => <tr key={item.senha}><td>{item.senha}</td><td>{item.atendente || '—'}</td><td>{item.guiche}</td><td>{formatTime(item.primeira_chamada)}</td><td>{formatTime(item.segunda_chamada)}</td><td>{formatTime(item.inicio)}</td><td>{formatTime(item.finalizacao)}</td></tr>)}</tbody></table></div></div>
              </>
            )}
          </section>
        )}
      </main>
      <footer className="footer"><span>© {new Date().getFullYear()} nassauTickets</span><span>Atendimento humanizado, do início ao fim.</span><span><i className="live-dot" /> Sistema operacional</span></footer>
    </div>
  )
}

export default App
