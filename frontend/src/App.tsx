import { lazy, Suspense, useCallback, useEffect, useState } from 'react'
import { Menu, Search } from 'lucide-react'

import GlobalSearch from './components/GlobalSearch'
import NotificationsMenu from './components/NotificationsMenu'
import Sidebar from './components/Sidebar'
import { hoursByRange, REFRESH_INTERVAL_MS } from './constants'
import Login from './pages/Login'
import api, { clearAccessToken, getAccessToken, onSessionExpired } from './services/api'
import { getNotificationsEnabled, setNotificationsEnabled } from './utils/preferences'
import type {
  CompanyItem,
  CurrentUser,
  DashboardStatistics,
  FactoryItem,
  MlPipelineStatus,
  NetworkEvent,
  Notification,
  Prediction,
  SystemHealth,
  TimeRange,
  UploadedDataset,
  UserItem,
} from './types'

// Pages load on first visit, keeping the initial bundle small.
const AlertsPage = lazy(() => import('./pages/AlertsPage'))
const ConnectionsPage = lazy(() => import('./pages/ConnectionsPage'))
const DatasetsPage = lazy(() => import('./pages/DatasetsPage'))
const FactoriesPage = lazy(() => import('./pages/FactoriesPage'))
const NetworkMonitoringPage = lazy(() => import('./pages/NetworkMonitoringPage'))
const OverviewPage = lazy(() => import('./pages/OverviewPage'))
const PredictionsPage = lazy(() => import('./pages/PredictionsPage'))
const ProfilePage = lazy(() => import('./pages/ProfilePage'))
const SettingsPage = lazy(() => import('./pages/SettingsPage'))
const UsersPage = lazy(() => import('./pages/UsersPage'))

function App() {
  const [activePage, setActivePage] = useState('Overview')

  // Authentication
  const [isAuthenticated, setIsAuthenticated] = useState(false)
  const [checkingAuth, setCheckingAuth] = useState(true)
  const [currentUser, setCurrentUser] = useState<CurrentUser | null>(null)

  // Global search
  const [isGlobalSearchOpen, setIsGlobalSearchOpen] = useState(false)
  const [globalSearchLoading, setGlobalSearchLoading] = useState(false)

  // Notifications
  const [notifications, setNotifications] = useState<Notification[]>([])
  const [unreadCount, setUnreadCount] = useState(0)
  const [notificationsEnabled, setNotificationsEnabledState] = useState(
    getNotificationsEnabled
  )

  // Mobile navigation drawer
  const [isMobileNavOpen, setIsMobileNavOpen] = useState(false)

  const handleNotificationsEnabledChange = (enabled: boolean) => {
    setNotificationsEnabled(enabled)
    setNotificationsEnabledState(enabled)
  }

  // Overview data
  const [dashboardStats, setDashboardStats] = useState<DashboardStatistics | null>(null)
  const [systemHealth, setSystemHealth] = useState<SystemHealth | null>(null)
  const [mlPipeline, setMlPipeline] = useState<MlPipelineStatus | null>(null)
  const [selectedTimeRange, setSelectedTimeRange] = useState<TimeRange>('24h')

  // Data shared by several pages and the global search
  const [networkEvents, setNetworkEvents] = useState<NetworkEvent[]>([])
  const [networkEventsLoading, setNetworkEventsLoading] = useState(true)
  const [predictions, setPredictions] = useState<Prediction[]>([])
  const [factories, setFactories] = useState<FactoryItem[]>([])
  const [companies, setCompanies] = useState<CompanyItem[]>([])
  const [companiesError, setCompaniesError] = useState('')
  const [users, setUsers] = useState<UserItem[]>([])
  const [uploadedDatasets, setUploadedDatasets] = useState<UploadedDataset[]>([])
  const [datasetsLoading, setDatasetsLoading] = useState(true)
  const [datasetsError, setDatasetsError] = useState('')

  const signOut = useCallback(() => {
    clearAccessToken()
    setCurrentUser(null)
    setIsAuthenticated(false)
    setIsGlobalSearchOpen(false)
    setIsMobileNavOpen(false)
    setActivePage('Overview')
  }, [])

  // Return to the login page when the backend rejects the session
  // (expired or revoked token).
  useEffect(() => onSessionExpired(signOut), [signOut])

  const handleOpenGlobalSearch = useCallback(async () => {
    setIsGlobalSearchOpen(true)
    setGlobalSearchLoading(true)

    try {
      const results = await Promise.allSettled([
        api.get<UserItem[]>('/users/'),
        api.get<Prediction[]>('/predictions/'),
      ])

      if (results[0].status === 'fulfilled') {
        setUsers(results[0].value.data)
      }

      if (results[1].status === 'fulfilled') {
        setPredictions(results[1].value.data)
      }
    } finally {
      setGlobalSearchLoading(false)
    }
  }, [])

  // Ctrl/Cmd + K opens the global search, Escape closes it.
  useEffect(() => {
    if (!isAuthenticated) return

    const handleSearchShortcut = (event: KeyboardEvent) => {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'k') {
        event.preventDefault()
        void handleOpenGlobalSearch()
      }

      if (event.key === 'Escape') {
        setIsGlobalSearchOpen(false)
        setIsMobileNavOpen(false)
      }
    }

    window.addEventListener('keydown', handleSearchShortcut)
    return () => window.removeEventListener('keydown', handleSearchShortcut)
  }, [isAuthenticated, handleOpenGlobalSearch])

  const loadCurrentUser = async () => {
    try {
      const response = await api.get<CurrentUser>('/auth/me')
      setCurrentUser(response.data)
      setIsAuthenticated(true)
    } catch {
      clearAccessToken()
      setCurrentUser(null)
      setIsAuthenticated(false)
    }
  }

  // Check whether the user is already authenticated
  useEffect(() => {
    const checkAuth = async () => {
      if (getAccessToken()) {
        await loadCurrentUser()
      }

      setCheckingAuth(false)
    }

    void checkAuth()
  }, [])

  // Load companies for Super Admin factory and user management
  useEffect(() => {
    if (!isAuthenticated || currentUser?.role_name !== 'Super Admin') return

    const loadCompanies = async () => {
      try {
        const response = await api.get<CompanyItem[]>('/companies/')
        setCompanies(response.data)
        setCompaniesError('')
      } catch (error) {
        console.error('Failed to load companies:', error)
        setCompaniesError('Could not load companies.')
      }
    }

    void loadCompanies()

    return () => {
      setCompanies([])
      setCompaniesError('')
    }
  }, [isAuthenticated, currentUser?.role_name])

  // Load notifications and unread count (only while alerts are enabled)
  useEffect(() => {
    if (!isAuthenticated || !notificationsEnabled) return

    const loadNotifications = async () => {
      try {
        const [notificationsResponse, countResponse] = await Promise.all([
          api.get<Notification[]>('/notifications/'),
          api.get<{ unread_count: number }>('/notifications/unread-count'),
        ])

        setNotifications(notificationsResponse.data)
        setUnreadCount(countResponse.data.unread_count)
      } catch (error) {
        console.error('Failed to load notifications:', error)
      }
    }

    void loadNotifications()

    const interval = window.setInterval(loadNotifications, REFRESH_INTERVAL_MS)

    return () => window.clearInterval(interval)
  }, [isAuthenticated, notificationsEnabled])

  // Dashboard statistics for the selected time range
  useEffect(() => {
    if (!isAuthenticated) return

    const loadDashboardStatistics = async () => {
      try {
        const response = await api.get<DashboardStatistics>(
          '/dashboard/statistics',
          { params: { hours: hoursByRange[selectedTimeRange] } }
        )
        setDashboardStats(response.data)
      } catch (error) {
        console.error('Failed to load dashboard statistics:', error)
      }
    }

    void loadDashboardStatistics()

    const interval = window.setInterval(loadDashboardStatistics, REFRESH_INTERVAL_MS)

    return () => window.clearInterval(interval)
  }, [isAuthenticated, selectedTimeRange])

  // Backend and database health
  useEffect(() => {
    if (!isAuthenticated) return

    const loadSystemHealth = async () => {
      try {
        const response = await api.get<SystemHealth>('/health')
        setSystemHealth(response.data)
      } catch (error) {
        console.error('Failed to load system health:', error)

        setSystemHealth({
          status: 'Unavailable',
          service: 'Backend API',
          database: 'Unknown',
          last_check: null,
        })
      }
    }

    void loadSystemHealth()

    const interval = window.setInterval(loadSystemHealth, REFRESH_INTERVAL_MS)

    return () => window.clearInterval(interval)
  }, [isAuthenticated])

  // ML pipeline readiness
  useEffect(() => {
    if (!isAuthenticated) return

    const loadMlPipeline = async () => {
      try {
        const response = await api.get<MlPipelineStatus>('/ml/status')
        setMlPipeline(response.data)
      } catch (error) {
        console.error('Failed to load ML pipeline status:', error)

        setMlPipeline({
          status: 'Unavailable',
          model_loaded: false,
          message: 'ML status unavailable',
        })
      }
    }

    void loadMlPipeline()

    const interval = window.setInterval(loadMlPipeline, REFRESH_INTERVAL_MS)

    return () => window.clearInterval(interval)
  }, [isAuthenticated])

  // Network events (overview chart, monitoring page, search)
  useEffect(() => {
    if (!isAuthenticated) return

    const loadNetworkEvents = async () => {
      try {
        // Newest events, enough for the overview chart and monitoring table.
        const response = await api.get<NetworkEvent[]>('/network-events/', {
          params: { limit: 1000 },
        })
        setNetworkEvents(response.data)
      } catch (error) {
        console.error('Failed to load network events:', error)
      } finally {
        setNetworkEventsLoading(false)
      }
    }

    void loadNetworkEvents()

    const interval = window.setInterval(loadNetworkEvents, REFRESH_INTERVAL_MS)

    return () => window.clearInterval(interval)
  }, [isAuthenticated])

  // Factories and uploaded datasets
  useEffect(() => {
    if (!isAuthenticated) return

    const loadDatasetData = async () => {
      setDatasetsLoading(true)
      setDatasetsError('')

      try {
        const [factoriesResponse, datasetsResponse] = await Promise.all([
          api.get<FactoryItem[]>('/factories/'),
          api.get<UploadedDataset[]>('/data-upload/'),
        ])

        setFactories(factoriesResponse.data)
        setUploadedDatasets(datasetsResponse.data)
      } catch (error) {
        console.error('Failed to load dataset data:', error)
        setDatasetsError('Could not load factories or uploaded datasets.')
      } finally {
        setDatasetsLoading(false)
      }
    }

    void loadDatasetData()
  }, [isAuthenticated])

  const handleMarkAsRead = async (notificationId: number) => {
    try {
      await api.patch(`/notifications/${notificationId}/read`)

      setNotifications((previous) =>
        previous.map((notification) =>
          notification.id === notificationId
            ? { ...notification, is_read: true }
            : notification
        )
      )

      const response = await api.get<{ unread_count: number }>(
        '/notifications/unread-count'
      )
      setUnreadCount(response.data.unread_count)
    } catch (error) {
      console.error('Failed to mark notification as read:', error)
    }
  }

  if (checkingAuth) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-[#F4F6F8]">
        <p className="text-sm text-[#667482]">
          Checking authentication...
        </p>
      </div>
    )
  }

  if (!isAuthenticated) {
    return <Login onLoginSuccess={loadCurrentUser} />
  }

  const renderPage = () => {
    switch (activePage) {
      case 'Settings':
        return (
          <SettingsPage
            onNavigate={setActivePage}
            notificationsEnabled={notificationsEnabled}
            onNotificationsEnabledChange={handleNotificationsEnabledChange}
          />
        )

      case 'My Profile':
        return <ProfilePage currentUser={currentUser} onNavigate={setActivePage} />

      case 'Alerts':
        return <AlertsPage />

      case 'Network Monitoring':
        return (
          <NetworkMonitoringPage
            networkEvents={networkEvents}
            networkEventsLoading={networkEventsLoading}
          />
        )

      case 'Datasets':
        return (
          <DatasetsPage
            factories={factories}
            uploadedDatasets={uploadedDatasets}
            setUploadedDatasets={setUploadedDatasets}
            datasetsLoading={datasetsLoading}
            datasetsError={datasetsError}
            setDatasetsError={setDatasetsError}
            canLookupPseudonyms={currentUser?.role_name === 'Admin'}
          />
        )

      case 'AI Predictions':
        return (
          <PredictionsPage
            predictions={predictions}
            setPredictions={setPredictions}
          />
        )

      case 'Factories':
        return (
          <FactoriesPage
            factories={factories}
            setFactories={setFactories}
            companies={companies}
            companiesError={companiesError}
            currentUser={currentUser}
          />
        )

      case 'Connections':
        return (
          <ConnectionsPage
            factories={factories}
            canManage={
              currentUser?.role_name === 'Admin' ||
              currentUser?.role_name === 'Super Admin'
            }
          />
        )

      case 'Users & Roles':
        return (
          <UsersPage
            users={users}
            setUsers={setUsers}
            companies={companies}
            currentUser={currentUser}
          />
        )

      default:
        return (
          <OverviewPage
            dashboardStats={dashboardStats}
            systemHealth={systemHealth}
            mlPipeline={mlPipeline}
            networkEvents={networkEvents}
            networkEventsLoading={networkEventsLoading}
            selectedTimeRange={selectedTimeRange}
            onTimeRangeChange={setSelectedTimeRange}
            onNavigate={setActivePage}
          />
        )
    }
  }

  return (
    <div className="min-h-screen bg-[#F4F6F8] text-[#202B36]">
      <Sidebar
        activePage={activePage}
        currentUser={currentUser}
        onNavigate={setActivePage}
        onSignOut={signOut}
        mobileOpen={isMobileNavOpen}
        onCloseMobile={() => setIsMobileNavOpen(false)}
      />

      <main className="min-h-screen lg:ml-[250px]">
        <header className="flex h-[76px] items-center justify-between border-b border-[#E5E9ED] bg-white px-5 sm:px-8">
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => setIsMobileNavOpen(true)}
              className="rounded-md border border-[#E5E9ED] p-2 text-[#687684] transition hover:bg-[#F4F6F8] lg:hidden"
              aria-label="Open navigation menu"
              aria-controls="app-sidebar"
              aria-expanded={isMobileNavOpen}
            >
              <Menu size={18} />
            </button>

            <div>
            <p className="text-[11px] text-[#89939D]">
              Workspace / {activePage}
            </p>

            <h2 className="mt-1 text-lg font-semibold">
              {activePage}
            </h2>
            </div>
          </div>

          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => void handleOpenGlobalSearch()}
              className="hidden items-center gap-2 rounded-md border border-[#E5E9ED] px-3 py-2 text-xs text-[#89939D] transition hover:border-[#AAB8C2] hover:bg-[#F8FAFB] md:flex"
              title="Search anything (Ctrl + K)"
            >
              <Search size={15} />
              <span>Search anything...</span>
              <span className="ml-5 rounded border border-[#E5E9ED] px-1.5 py-0.5">
                Ctrl K
              </span>
            </button>

            <NotificationsMenu
              notifications={notifications}
              unreadCount={unreadCount}
              onMarkAsRead={(id) => void handleMarkAsRead(id)}
              enabled={notificationsEnabled}
            />

            <div className="hidden items-center gap-2 rounded-md bg-[#F4F6F8] px-3 py-2 sm:flex">
              <span className="h-2 w-2 rounded-full bg-[#398C70]" />
              <span className="text-xs font-medium text-[#52616D]">
                System Online
              </span>
            </div>
          </div>
        </header>

        <div className="mx-auto max-w-[1500px] p-5 sm:p-8">
          <Suspense
            fallback={
              <p className="py-10 text-center text-sm text-[#667482]">
                Loading...
              </p>
            }
          >
            {renderPage()}
          </Suspense>
        </div>

        {isGlobalSearchOpen && (
          <GlobalSearch
            users={users}
            factories={factories}
            uploadedDatasets={uploadedDatasets}
            networkEvents={networkEvents}
            predictions={predictions}
            globalSearchLoading={globalSearchLoading}
            onClose={() => setIsGlobalSearchOpen(false)}
            onNavigate={setActivePage}
          />
        )}
      </main>
    </div>
  )
}

export default App
