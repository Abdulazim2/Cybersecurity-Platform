import {
  Activity,
  BrainCircuit,
  Cable,
  Database,
  Factory,
  LayoutDashboard,
  ShieldAlert,
  Users,
} from 'lucide-react'

import type { TimeRange } from './types'

export const navigation = [
  { label: 'Overview', icon: LayoutDashboard },
  { label: 'Alerts', icon: ShieldAlert },
  { label: 'Network Monitoring', icon: Activity },
  { label: 'Datasets', icon: Database },
  { label: 'AI Predictions', icon: BrainCircuit },
  { label: 'Factories', icon: Factory },
  { label: 'Connections', icon: Cable },
  { label: 'Users & Roles', icon: Users },
]

export const datasetColors = ['#315E79', '#4F8B8D', '#A4B8B8', '#D6A75D']

export const datasetTypeLabels: Record<string, string> = {
  traffic_logs: 'Traffic Logs',
  system_logs: 'System Logs',
  iot_logs: 'IoT Behaviour',
  authorization_logs: 'Authorization',
}

export const hoursByRange: Record<TimeRange, number> = {
  '24h': 24,
  '7d': 168,
  '30d': 720,
  all: 0,
}

// The backend rejects a fourth active factory (MAX_ACTIVE_FACTORIES).
export const MAX_ACTIVE_FACTORIES = 3

// Background refresh interval for live dashboard data.
export const REFRESH_INTERVAL_MS = 30000
