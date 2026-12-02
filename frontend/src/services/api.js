const API_URL = (import.meta.env.VITE_API_URL || 'http://localhost:8000').replace(/\/$/, '')

export async function api(path, { token, ...options } = {}) {
  let response
  try {
    response = await fetch(`${API_URL}${path}`, {
      ...options,
      headers: {
        ...(options.body ? { 'Content-Type': 'application/json' } : {}),
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
        ...options.headers,
      },
    })
  } catch {
    throw new Error('Não foi possível conectar ao servidor. Verifique a API e tente novamente.')
  }

  const result = response.status === 204 ? null : await response.json().catch(() => null)
  if (!response.ok) {
    const message = result?.detail || 'O servidor não conseguiu concluir a solicitação.'
    throw new Error(typeof message === 'string' ? message : 'Revise os dados enviados e tente novamente.')
  }
  return result
}

export function getToken() {
  return localStorage.getItem('nassauTickets.token')
}

export function saveSession(token, user) {
  localStorage.setItem('nassauTickets.token', token)
  localStorage.setItem('nassauTickets.user', JSON.stringify(user))
}

export function clearSession() {
  localStorage.removeItem('nassauTickets.token')
  localStorage.removeItem('nassauTickets.user')
}

export function getSavedUser() {
  try {
    return JSON.parse(localStorage.getItem('nassauTickets.user'))
  } catch {
    return null
  }
}
