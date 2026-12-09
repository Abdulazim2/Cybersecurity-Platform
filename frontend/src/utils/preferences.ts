// User interface preferences kept in this browser (localStorage).

export type Theme = 'light' | 'dark'

const THEME_KEY = 'platform_theme'
const NOTIFICATIONS_KEY = 'platform_notifications'

export const getTheme = (): Theme =>
  localStorage.getItem(THEME_KEY) === 'dark' ? 'dark' : 'light'

export const applyTheme = (theme: Theme) => {
  document.documentElement.classList.toggle('dark', theme === 'dark')
}

export const setTheme = (theme: Theme) => {
  localStorage.setItem(THEME_KEY, theme)
  applyTheme(theme)
}

// Alerts are on unless the user turned them off.
export const getNotificationsEnabled = () =>
  localStorage.getItem(NOTIFICATIONS_KEY) !== 'false'

export const setNotificationsEnabled = (enabled: boolean) => {
  localStorage.setItem(NOTIFICATIONS_KEY, String(enabled))
}
