import { useEffect, useState } from 'react'
import {
  BrainCircuit,
  CalendarDays,
  Clock3,
  Database,
  Download,
  MoreHorizontal,
  Server,
  Wifi,
} from 'lucide-react'

import {
  Area,
  AreaChart,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'

import { datasetColors, datasetTypeLabels, hoursByRange } from '../constants'
import type {
  DashboardStatistics,
  MlPipelineStatus,
  NavigateFn,
  NetworkEvent,
  SystemHealth,
  TimeRange,
} from '../types'
import { exportDashboardReport } from '../utils/exportReport'
import FactoryChip from '../components/FactoryChip'
import RiskOverviewPanel from '../components/RiskOverviewPanel'

type OverviewPageProps = {
  dashboardStats: DashboardStatistics | null
  systemHealth: SystemHealth | null
  mlPipeline: MlPipelineStatus | null
  networkEvents: NetworkEvent[]
  networkEventsLoading: boolean
  selectedTimeRange: TimeRange
  onTimeRangeChange: (range: TimeRange) => void
  onNavigate: NavigateFn
}

export default function OverviewPage({
  dashboardStats,
  systemHealth,
  mlPipeline,
  networkEvents,
  networkEventsLoading,
  selectedTimeRange,
  onTimeRangeChange,
  onNavigate,
}: OverviewPageProps) {
  // Current time for the header date and chart window, refreshed every minute.
  const [now, setNow] = useState(() => new Date())

  useEffect(() => {
    const interval = window.setInterval(() => setNow(new Date()), 60_000)
    return () => window.clearInterval(interval)
  }, [])

  const stats = [
    {
      label: 'Total Datasets',
      value: dashboardStats ? String(dashboardStats.total_datasets) : '—',
      change: 'Files uploaded',
      icon: Database,
    },
    {
      label: 'Total Records',
      value: dashboardStats ? String(dashboardStats.total_records) : '—',
      change: 'Across all datasets',
      icon: Server,
    },
    {
      label: 'Network Events',
      value: dashboardStats ? String(dashboardStats.total_network_events) : '—',
      change: 'Events recorded',
      icon: Wifi,
    },
    {
      label: 'AI Predictions',
      value: dashboardStats ? String(dashboardStats.total_predictions) : '—',
      change: 'Predictions recorded',
      icon: BrainCircuit,
    },
  ]

  const datasetData = (dashboardStats?.datasets_by_type ?? []).map((item) => ({
    name: datasetTypeLabels[item.dataset_type] || item.dataset_type,
    value: item.records_count,
  }))

  // Build chart data from real network events.
  // Use event_time first and created_at as a fallback.
  const chartNow = now
  const chartHours = hoursByRange[selectedTimeRange]

  const chartStart = chartHours === 0
    ? null
    : new Date(chartNow.getTime() - chartHours * 60 * 60 * 1000)

  const chartBuckets = new Map<string, number>()

  networkEvents.forEach((event) => {
    const timestamp = event.event_time || event.created_at
    if (!timestamp) return

    const eventDate = new Date(timestamp)

    if (Number.isNaN(eventDate.getTime())) return
    if (chartStart && eventDate < chartStart) return
    if (eventDate > chartNow) return

    const bucketDate = new Date(eventDate)

    if (selectedTimeRange === '24h') {
      bucketDate.setMinutes(0, 0, 0)
    } else {
      bucketDate.setHours(0, 0, 0, 0)
    }

    const key = bucketDate.toISOString()

    chartBuckets.set(key, (chartBuckets.get(key) ?? 0) + 1)
  })

  const trafficChartData = Array.from(chartBuckets.entries())
    .sort(([a], [b]) => a.localeCompare(b))
    .map(([key, events]) => {
      const date = new Date(key)

      return {
        time: selectedTimeRange === '24h'
          ? date.toLocaleTimeString([], {
              hour: '2-digit',
              minute: '2-digit',
            })
          : date.toLocaleDateString([], {
              month: 'short',
              day: 'numeric',
            }),
        events,
      }
    })

  return (
    <>

    <div className="mb-7 flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
    <div>
      <p className="text-xs font-medium text-[#82909C]">
        {now.toLocaleDateString('en-US', { weekday: 'long', month: 'long', day: '2-digit', year: 'numeric' }).toUpperCase()}
      </p>

      <h1 className="mt-2 text-2xl font-semibold tracking-tight">
        Security Overview
      </h1>

      <p className="mt-1 text-sm text-[#82909C]">
        Monitor your industrial infrastructure and security activity.
      </p>
    </div>

    <div className="flex gap-2">
      <div className="flex items-center gap-2 rounded-md border border-[#DDE3E8] bg-white px-3 py-2.5">
        <CalendarDays size={15} className="text-[#53616E]" />
        <select
          value={selectedTimeRange}
          onChange={(event) => onTimeRangeChange(
            event.target.value as '24h' | '7d' | '30d' | 'all'
          )}
          className="bg-transparent text-xs font-medium text-[#53616E] outline-none"
          aria-label="Dashboard time range"
        >
          <option value="24h">Last 24 hours</option>
          <option value="7d">Last 7 days</option>
          <option value="30d">Last 30 days</option>
          <option value="all">All time</option>
        </select>
      </div>

      <button
        type="button"
        onClick={() => exportDashboardReport(dashboardStats, networkEvents)}
        disabled={!dashboardStats}
        className="flex items-center gap-2 rounded-md bg-[#24485F] px-3 py-2.5 text-xs font-medium text-white hover:bg-[#19394E] disabled:cursor-not-allowed disabled:opacity-50"
      >
        <Download size={15} />
        Export Report
      </button>
    </div>
    </div>

    <div className="mb-7 grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
    {stats.map((stat) => {
      const Icon = stat.icon

      return (
        <div
          key={stat.label}
          className="rounded-lg border border-[#E5E9ED] bg-white p-5"
        >
          <div className="flex items-center justify-between">
            <p className="text-xs font-medium text-[#7C8995]">
              {stat.label}
            </p>

            <div className="rounded-md bg-[#F0F4F6] p-2 text-[#45677D]">
              <Icon size={18} />
            </div>
          </div>

          <p className="mt-4 text-3xl font-semibold tracking-tight">
            {stat.value}
          </p>

          <p className="mt-2 text-[11px] text-[#89949E]">
            {stat.change}
          </p>
        </div>
      )
    })}
    </div>

    <RiskOverviewPanel />

    <div className="mb-6 grid grid-cols-1 gap-5 xl:grid-cols-3">

    <section className="rounded-lg border border-[#E5E9ED] bg-white p-5 xl:col-span-2">
      <div className="mb-5 flex items-center justify-between">
        <div>
          <h3 className="text-sm font-semibold">
            Network Activity
          </h3>
          <p className="mt-1 text-xs text-[#89949E]">
            {trafficChartData.length > 0
              ? 'Actual network events during the selected period'
              : 'No network events recorded during this period'}
          </p>
        </div>

        <button className="rounded-md p-2 text-[#89949E] hover:bg-[#F4F6F8]">
          <MoreHorizontal size={19} />
        </button>
      </div>

      <div className="h-[270px] w-full">
        <ResponsiveContainer width="100%" height="100%">
          <AreaChart data={trafficChartData}>
            <defs>
              <linearGradient id="trafficFill" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor="#4F8195" stopOpacity={0.2} />
                <stop offset="100%" stopColor="#4F8195" stopOpacity={0} />
              </linearGradient>
            </defs>

            <CartesianGrid stroke="#EDF0F2" vertical={false} />

            <XAxis
              dataKey="time"
              axisLine={false}
              tickLine={false}
              tick={{ fill: '#8A96A0', fontSize: 11 }}
            />

            <YAxis
              axisLine={false}
              tickLine={false}
              tick={{ fill: '#8A96A0', fontSize: 11 }}
            />

            <Tooltip />

            <Area
              type="monotone"
              dataKey="events"
              stroke="#416F85"
              strokeWidth={2}
              fill="url(#trafficFill)"
            />
          </AreaChart>
        </ResponsiveContainer>
      </div>
    </section>

    <section className="rounded-lg border border-[#E5E9ED] bg-white p-5">
      <div className="flex items-center justify-between">
        <div>
          <h3 className="text-sm font-semibold">
            Dataset Distribution
          </h3>
          <p className="mt-1 text-xs text-[#89949E]">
            Records by dataset type
          </p>
        </div>

        <MoreHorizontal size={19} className="text-[#89949E]" />
      </div>

      <div className="relative mt-3 h-[190px]">
        <ResponsiveContainer width="100%" height="100%">
          <PieChart>
            <Pie
              data={datasetData}
              dataKey="value"
              nameKey="name"
              innerRadius={55}
              outerRadius={78}
              paddingAngle={3}
            >
              {datasetData.map((entry, index) => (
                <Cell
                  key={entry.name}
                  fill={datasetColors[index % datasetColors.length]}
                />
              ))}
            </Pie>

            <Tooltip />
          </PieChart>
        </ResponsiveContainer>
      </div>

      <div className="space-y-3">
        {datasetData.map((item, index) => (
          <div
            key={item.name}
            className="flex items-center justify-between text-xs"
          >
            <div className="flex items-center gap-2 text-[#687784]">
              <span
                className="h-2.5 w-2.5 rounded-sm"
                style={{ background: datasetColors[index % datasetColors.length] }}
              />
              {item.name}
            </div>

            <span className="font-semibold">
              {item.value} records
            </span>
          </div>
        ))}
      </div>
    </section>

    </div>

    <div className="grid grid-cols-1 gap-5 xl:grid-cols-3">

    <section className="rounded-lg border border-[#E5E9ED] bg-white p-5 xl:col-span-2">
      <div className="mb-5 flex items-center justify-between">
        <div>
          <h3 className="text-sm font-semibold">
            Recent Security Events
          </h3>
          <p className="mt-1 text-xs text-[#89949E]">
            Latest recorded network events
          </p>
        </div>

        <button
          type="button"
          onClick={() => onNavigate('Network Monitoring')}
          className="text-xs font-medium text-[#416F85] hover:underline"
        >
          View all
        </button>
      </div>

      <div className="overflow-x-auto">
        <table className="w-full min-w-[520px] text-left text-xs">
          <thead>
            <tr className="border-b border-[#EDF0F2] text-[#8A96A0]">
              <th className="pb-3 font-medium">PROTOCOL</th>
              <th className="pb-3 font-medium">FACTORY</th>
              <th className="pb-3 font-medium">SOURCE</th>
              <th className="pb-3 font-medium">DESTINATION</th>
              <th className="pb-3 font-medium">TIME</th>
            </tr>
          </thead>

          <tbody>
            {networkEventsLoading ? (
              <tr>
                <td colSpan={5} className="py-8 text-center text-[#89949E]">
                  Loading network events...
                </td>
              </tr>
            ) : networkEvents.length === 0 ? (
              <tr>
                <td colSpan={5} className="py-8 text-center text-[#89949E]">
                  No network events recorded yet.
                </td>
              </tr>
            ) : (
              networkEvents.slice(0, 5).map((event) => {
                const eventDate = event.event_time || event.created_at

                return (
                  <tr key={event.id} className="border-b border-[#F0F2F4]">
                    <td className="py-4 font-semibold">
                      {event.protocol}
                    </td>

                    <td className="py-4 pr-3">
                      <FactoryChip name={event.factory_name} id={event.factory_id} />
                    </td>

                    <td className="py-4 text-[#778590]">
                      {event.source_ip}
                    </td>

                    <td className="py-4 text-[#778590]">
                      {event.destination_ip}
                    </td>

                    <td className="py-4 text-[#89949E]">
                      {eventDate
                        ? new Date(eventDate).toLocaleString()
                        : 'Unknown'}
                    </td>
                  </tr>
                )
              })
            )}
          </tbody>
        </table>
      </div>
    </section>

    <section className="rounded-lg border border-[#E5E9ED] bg-white p-5">
      <div className="mb-5 flex items-center justify-between">
        <div>
          <h3 className="text-sm font-semibold">System Health</h3>
          <p className="mt-1 text-xs text-[#89949E]">
            Live platform status
          </p>
        </div>

        <span className={`rounded px-2 py-1 text-[10px] font-semibold ${
          systemHealth?.status === 'Healthy'
            ? 'bg-[#EAF5EF] text-[#438264]'
            : systemHealth?.status === 'Degraded' ||
              systemHealth?.status === 'Unavailable'
              ? 'bg-[#FCEEEE] text-[#B54747]'
              : 'bg-[#F5F7F8] text-[#89949E]'
        }`}>
          {systemHealth?.status.toUpperCase() ?? 'CHECKING'}
        </span>
      </div>

      <div className="space-y-5">
        <div className="flex items-center gap-3">
          <div className="rounded-md bg-[#EFF4F6] p-2 text-[#416F85]">
            <Server size={17} />
          </div>

          <div className="flex-1">
            <p className="text-xs font-medium">Backend API</p>
            <p className="mt-1 text-[11px] text-[#89949E]">
              {systemHealth?.status === 'Unavailable'
                ? 'Service unavailable'
                : systemHealth
                  ? 'Service responding'
                  : 'Checking service...'}
            </p>
          </div>

          <span className={`h-2 w-2 rounded-full ${
            systemHealth?.status === 'Unavailable'
              ? 'bg-[#C65B5B]'
              : systemHealth
                ? 'bg-[#438C70]'
                : 'bg-[#D6A75D]'
          }`} />
        </div>

        <div className="flex items-center gap-3">
          <div className="rounded-md bg-[#EFF4F6] p-2 text-[#416F85]">
            <Database size={17} />
          </div>

          <div className="flex-1">
            <p className="text-xs font-medium">Database</p>
            <p className="mt-1 text-[11px] text-[#89949E]">
              {systemHealth?.database === 'Connected'
                ? 'Connection established'
                : systemHealth?.database === 'Disconnected'
                  ? 'Connection failed'
                  : systemHealth?.database === 'Unknown'
                    ? 'Status unavailable'
                    : 'Checking connection...'}
            </p>
          </div>

          <span className={`h-2 w-2 rounded-full ${
            systemHealth?.database === 'Connected'
              ? 'bg-[#438C70]'
              : systemHealth?.database === 'Disconnected'
                ? 'bg-[#C65B5B]'
                : 'bg-[#D6A75D]'
          }`} />
        </div>

        <div className="flex items-center gap-3">
          <div className="rounded-md bg-[#EFF4F6] p-2 text-[#416F85]">
            <BrainCircuit size={17} />
          </div>

          <div className="flex-1">
            <p className="text-xs font-medium">ML Pipeline</p>
            <p className="mt-1 text-[11px] text-[#89949E]">
              {mlPipeline?.model_loaded
                ? 'Model loaded and ready'
                : mlPipeline?.status === 'Unavailable'
                  ? 'Status unavailable'
                  : mlPipeline?.message ?? 'Checking ML pipeline...'}
            </p>
          </div>

          <span className={`h-2 w-2 rounded-full ${
            mlPipeline?.model_loaded
              ? 'bg-[#438C70]'
              : mlPipeline?.status === 'Unavailable'
                ? 'bg-[#C65B5B]'
                : 'bg-[#D6A75D]'
          }`} />
        </div>
      </div>

      <div className="mt-6 rounded-md bg-[#F5F7F8] p-3">
        <div className="flex items-center gap-2 text-xs font-medium text-[#52616D]">
          <Clock3 size={14} />
          Last system check
        </div>

        <p className="mt-2 text-[11px] text-[#89949E]">
          {systemHealth?.last_check
            ? new Date(systemHealth.last_check).toLocaleString()
            : 'Awaiting health check'}
        </p>
      </div>
    </section>

    </div>

    <footer className="mt-8 flex flex-col justify-between gap-2 border-t border-[#E5E9ED] pt-5 text-[11px] text-[#9AA4AD] sm:flex-row">
    <span>Industrial Security Platform © 2026</span>
    <span>Live statistics · Data refreshed automatically</span>
    </footer>

    </>
  )
}
