import axios from 'axios'

const TOKEN_KEY = 'access_token'

export const getAccessToken = () => sessionStorage.getItem(TOKEN_KEY)

export const setAccessToken = (token: string) =>
  sessionStorage.setItem(TOKEN_KEY, token)

export const clearAccessToken = () => sessionStorage.removeItem(TOKEN_KEY)

const api = axios.create({
  baseURL: import.meta.env.VITE_API_URL,
})

// Automatically attach the login token to every request
api.interceptors.request.use((config) => {
  const token = getAccessToken()

  if (token) {
    config.headers.Authorization = `Bearer ${token}`
  }

  return config
})

type SessionExpiredListener = () => void

const sessionExpiredListeners = new Set<SessionExpiredListener>()

// Register a callback for expired or revoked sessions.
// Returns a function that removes the callback.
export const onSessionExpired = (listener: SessionExpiredListener) => {
  sessionExpiredListeners.add(listener)

  return () => {
    sessionExpiredListeners.delete(listener)
  }
}

// A 401 on an authenticated request means the token expired or was
// revoked: drop it and send the user back to the login page.
// Failed login attempts (no token yet) are left to the login form.
api.interceptors.response.use(
  (response) => response,
  (error) => {
    const hadToken = Boolean(error.config?.headers?.Authorization)

    if (error.response?.status === 401 && hadToken) {
      clearAccessToken()
      sessionExpiredListeners.forEach((listener) => listener())
    }

    return Promise.reject(error)
  }
)

export default api
