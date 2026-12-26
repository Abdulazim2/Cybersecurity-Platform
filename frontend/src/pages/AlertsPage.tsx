import { useEffect, useState } from 'react'
import { Download, ShieldAlert } from 'lucide-react'

import ExplanationChart from '../components/ExplanationChart'
import FactoryChip from '../components/FactoryChip'
import RiskBadge from '../components/RiskBadge'
import { REFRESH_INTERVAL_MS } from '../constants'
import api from '../services/api'
import type {
  AlertCounts,
  AlertDetail,
  AlertFeedback,
  AlertStatus,
  AlertSummary,
} from '../types'
import { downloadCsv } from '../utils/csv'

const statusLabels: Record<AlertStatus, string> = {
  open: 'Open',
  acknowledged: 'Acknowledged',
  resolved: 'Resolved',
  false_positive: 'False positive',
}

const statusStyles: Record<AlertStatus, string> = {
  open: 'bg-red-500/10 text-red-700',
  acknowledged: 'bg-amber-500/10 text-amber-700',
  resolved: 'bg-emerald-500/10 text-emerald-700',
  false_positive: 'bg-[#EFF4F6] text-[#53616E]',
}

const severityStyles = {
  critical: 'bg-red-600 text-white',
  warning: 'bg-amber-400 text-[#3B2A05]',
}

// Same workflow as the backend (alert_service.TRANSITIONS).
const actions: Record<AlertStatus, { to: AlertStatus; label: string; needsNote: boolean }[]> = {
  open: [
    { to: 'acknowledged', label: 'Acknowledge', needsNote: false },
    { to: 'resolved', label: 'Resolve', needsNote: true },
    { to: 'false_positive', label: 'Mark false positive', needsNote: true },
  ],
  acknowledged: [
    { to: 'resolved', label: 'Resolve', needsNote: true },
    { to: 'false_positive', label: 'Mark false positive', needsNote: true },
    { to: 'open', label: 'Reopen', needsNote: true },
  ],
  resolved: [{ to: 'open', label: 'Reopen', needsNote: true }],
  false_positive: [{ to: 'open', label: 'Reopen', needsNote: true }],
}

const tabs: (AlertStatus | 'all')[] = ['open', 'acknowledged', 'resolved', 'false_positive', 'all']

const errorDetail = (error: unknown, fallback: string) => {
  const detail = (error as { response?: { data?: { detail?: unknown } } })
    ?.response?.data?.detail

  return typeof detail === 'string' ? detail : fallback
}

function StatusBadge({ status }: { status: AlertStatus }) {
  return (
    <span className={`whitespace-nowrap rounded-md px-2 py-0.5 text-[11px] font-semibold ${statusStyles[status]}`}>
      {statusLabels[status]}
    </span>
  )
}

export default function AlertsPage() {
  const [tab, setTab] = useState<AlertStatus | 'all'>('open')
  const [severity, setSeverity] = useState<'' | 'critical' | 'warning'>('')
  const [alerts, setAlerts] = useState<AlertSummary[]>([])
  const [total, setTotal] = useState(0)
  const [counts, setCounts] = useState<AlertCounts | null>(null)
  const [loading, setLoading] = useState(true)
  const [listError, setListError] = useState('')

  const [selected, setSelected] = useState<AlertDetail | null>(null)
  const [note, setNote] = useState('')
  const [saving, setSaving] = useState(false)
  const [actionError, setActionError] = useState('')
  // Bumped after a status change to reload the list right away.
  const [refreshKey, setRefreshKey] = useState(0)

  useEffect(() => {
    const loadAlerts = async () => {
    try {
      const [listResponse, countsResponse] = await Promise.all([
        api.get<AlertSummary[]>('/alerts/', {
          params: {
            status: tab === 'all' ? undefined : tab,
            severity: severity || undefined,
            limit: 200,
          },
        }),
        api.get<AlertCounts>('/alerts/counts'),
      ])

      setAlerts(listResponse.data)
      setTotal(Number(listResponse.headers['x-total-count'] ?? listResponse.data.length))
      setCounts(countsResponse.data)
      setListError('')
    } catch (error) {
      console.error('Failed to load alerts:', error)
      setListError('Could not load alerts. Please try again.')
    } finally {
      setLoading(false)
    }
    }

    void loadAlerts()

    const interval = window.setInterval(loadAlerts, REFRESH_INTERVAL_MS)

    return () => window.clearInterval(interval)
  }, [tab, severity, refreshKey])

  const openAlert = async (alertId: number) => {
    try {
      const response = await api.get<AlertDetail>(`/alerts/${alertId}`)
      setSelected(response.data)
      setNote('')
      setActionError('')
    } catch (error) {
      console.error('Failed to load alert:', error)
      setActionError(errorDetail(error, 'Could not open this alert.'))
    }
  }

  const changeStatus = async (to: AlertStatus, needsNote: boolean) => {
    if (!selected) return

    if (needsNote && !note.trim()) {
      setActionError('Please write a short note explaining this decision.')
      return
    }

    setSaving(true)
    setActionError('')

    try {
      await api.patch(`/alerts/${selected.id}`, { status: to, note: note.trim() || null })
      await openAlert(selected.id)
      setRefreshKey((key) => key + 1)
    } catch (error) {
      console.error('Failed to update alert:', error)
      setActionError(errorDetail(error, 'Could not update this alert.'))
    } finally {
      setSaving(false)
    }
  }

  const exportFeedback = async () => {
    try {
      const response = await api.get<AlertFeedback[]>('/alerts/feedback', {
        params: { limit: 1000 },
      })

      downloadCsv(`analyst-feedback-${new Date().toISOString().slice(0, 10)}.csv`, [
        ['Alert', 'Factory', 'Prediction', 'Dataset', 'Record', 'Model', 'Version', 'Label', 'Confidence', 'Verdict', 'Note', 'Decided at'],
        ...response.data.map((item) => [
          item.alert_id,
          item.factory_name,
          item.prediction_id,
          item.uploaded_dataset_id,
          item.record_index ?? '',
          item.model_name,
          item.model_version ?? '',
          item.prediction_label ?? '',
          item.confidence_score ?? '',
          item.verdict,
          item.note ?? '',
          item.decided_at ?? '',
        ]),
      ])
    } catch (error) {
      console.error('Failed to export feedback:', error)
      setListError('Could not export analyst feedback.')
    }
  }

  return (
    <>
      <div className="mb-7 flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
        <div>
          <h1 className="flex items-center gap-2 text-2xl font-semibold tracking-tight">
            <ShieldAlert size={22} /> Alerts
          </h1>
          <p className="mt-1 text-sm text-[#82909C]">
            Triage detections: acknowledge, resolve or dismiss them, with a reason for every decision.
          </p>
        </div>

        <button
          type="button"
          onClick={() => void exportFeedback()}
          className="flex items-center gap-2 rounded-md border border-[#DDE3E8] bg-white px-3 py-2.5 text-xs font-medium text-[#53616E] hover:bg-[#F4F6F8]"
          title="Analyst verdicts on closed alerts, for tuning and retraining the models"
        >
          <Download size={15} />
          Export analyst feedback
        </button>
      </div>

      <div className="mb-4 flex flex-col gap-3 md:flex-row md:items-center md:justify-between">
        <div className="flex flex-wrap gap-2" role="tablist" aria-label="Alert status">
          {tabs.map((name) => (
            <button
              key={name}
              type="button"
              role="tab"
              aria-selected={tab === name}
              onClick={() => {
                setTab(name)
                setLoading(true)
              }}
              className={`rounded-md px-3 py-1.5 text-xs font-medium transition ${
                tab === name
                  ? 'bg-[#24485F] text-white'
                  : 'border border-[#DDE3E8] bg-white text-[#53616E] hover:bg-[#F4F6F8]'
              }`}
            >
              {name === 'all' ? 'All' : statusLabels[name]}
              {name !== 'all' && counts && (
                <span className="ml-1.5 opacity-75">{counts[name]}</span>
              )}
            </button>
          ))}
        </div>

        <select
          value={severity}
          onChange={(event) => {
            setSeverity(event.target.value as '' | 'critical' | 'warning')
            setLoading(true)
          }}
          className="rounded-md border border-[#DDE3E8] bg-white px-3 py-2 text-xs text-[#53616E]"
          aria-label="Severity"
        >
          <option value="">All severities</option>
          <option value="critical">Critical</option>
          <option value="warning">Warning</option>
        </select>
      </div>

      <section className="mb-6 overflow-hidden rounded-lg border border-[#E5E9ED] bg-white">
        {listError ? (
          <p className="p-5 text-sm text-red-700">{listError}</p>
        ) : loading ? (
          <p className="p-5 text-sm text-[#687684]">Loading alerts…</p>
        ) : alerts.length === 0 ? (
          <p className="p-10 text-center text-sm text-[#687684]">No alerts here.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[820px] text-left">
              <thead>
                <tr className="border-b border-[#E9EDF0] text-[11px] font-medium uppercase tracking-wide text-[#82909C]">
                  <th className="px-5 py-3">Detected</th>
                  <th className="px-5 py-3">Severity</th>
                  <th className="px-5 py-3">Factory</th>
                  <th className="px-5 py-3">Detection</th>
                  <th className="px-5 py-3">Risk</th>
                  <th className="px-5 py-3">Status</th>
                  <th className="px-5 py-3" />
                </tr>
              </thead>
              <tbody>
                {alerts.map((alert) => (
                  <tr
                    key={alert.id}
                    className={`border-b border-[#F0F2F4] last:border-0 hover:bg-[#FAFBFC] ${
                      selected?.id === alert.id ? 'bg-[#F4F8FA]' : ''
                    }`}
                  >
                    <td className="whitespace-nowrap px-5 py-3.5 text-xs text-[#53616E]">
                      {new Date(alert.created_at).toLocaleString()}
                    </td>
                    <td className="px-5 py-3.5">
                      <span className={`rounded px-2 py-0.5 text-[10px] font-bold uppercase tracking-wide ${severityStyles[alert.severity]}`}>
                        {alert.severity}
                      </span>
                    </td>
                    <td className="px-5 py-3.5"><FactoryChip name={alert.factory_name} id={alert.factory_id} /></td>
                    <td className="px-5 py-3.5 text-xs text-[#53616E]">
                      <span className="font-medium text-[#263746]">{alert.prediction_label}</span>
                      <p className="mt-0.5 text-[#89949E]">{alert.model_name}</p>
                    </td>
                    <td className="px-5 py-3.5">
                      <RiskBadge level={alert.risk_level} score={alert.risk_score} />
                    </td>
                    <td className="px-5 py-3.5"><StatusBadge status={alert.status} /></td>
                    <td className="px-5 py-3.5 text-right">
                      <button
                        type="button"
                        onClick={() => void openAlert(alert.id)}
                        className="rounded-md border border-[#DCE2E7] px-3 py-1.5 text-xs font-medium text-[#416F85] hover:bg-[#F4F7F8]"
                      >
                        Investigate
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {!loading && !listError && total > alerts.length && (
          <p className="border-t border-[#E9EDF0] px-5 py-3 text-xs text-[#82909C]">
            Showing the newest {alerts.length} of {total} alerts.
          </p>
        )}
      </section>

      {selected && (
        <section className="rounded-lg border border-[#E5E9ED] bg-white p-5" aria-label="Alert investigation">
          <div className="mb-5 flex flex-wrap items-start justify-between gap-3">
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <span className={`rounded px-2 py-0.5 text-[10px] font-bold uppercase tracking-wide ${severityStyles[selected.severity]}`}>
                  {selected.severity}
                </span>
                <h2 className="text-base font-semibold text-[#263746]">
                  Alert #{selected.id}
                </h2>
                <FactoryChip name={selected.factory_name} id={selected.factory_id} />
                <StatusBadge status={selected.status} />
              </div>
              <p className="mt-1 text-xs text-[#82909C]">
                {selected.prediction_label} by {selected.model_name}
                {selected.prediction.model_version && ` v${selected.prediction.model_version}`}
                {' · '}detected {new Date(selected.created_at).toLocaleString()}
                {' · '}dataset #{selected.prediction.uploaded_dataset_id}
                {selected.prediction.record_index !== null && `, record ${selected.prediction.record_index}`}
              </p>
            </div>

            <div className="flex items-center gap-2">
              <RiskBadge level={selected.risk_level} score={selected.risk_score} />
              <button
                type="button"
                onClick={() => setSelected(null)}
                className="rounded-md border border-[#DCE2E7] px-3 py-1.5 text-xs text-[#53616E] hover:bg-[#F5F7F8]"
              >
                Close
              </button>
            </div>
          </div>

          <div className="grid grid-cols-1 gap-6 xl:grid-cols-5">
            <div className="xl:col-span-3">
              <div className="mb-2 flex flex-wrap items-center gap-2">
                <h3 className="text-sm font-semibold text-[#263746]">Why the model raised this alert</h3>
                <FactoryChip name={selected.factory_name} id={selected.factory_id} />
              </div>
              {selected.prediction.explanation ? (
                <ExplanationChart
                  explanation={selected.prediction.explanation}
                  label={selected.prediction.prediction_label}
                />
              ) : (
                <p className="rounded-md bg-[#F6F8F9] p-4 text-xs text-[#53616E]">
                  The model did not provide an explanation for this detection.
                </p>
              )}
            </div>

            <div className="space-y-5 xl:col-span-2">
              <div>
                <h3 className="mb-2 text-sm font-semibold text-[#263746]">Decision</h3>
                <label htmlFor="alert-note" className="text-xs text-[#82909C]">
                  Note (required to resolve, dismiss or reopen)
                </label>
                <textarea
                  id="alert-note"
                  value={note}
                  onChange={(event) => setNote(event.target.value)}
                  maxLength={1000}
                  rows={3}
                  placeholder="What did you find, and what was done?"
                  className="mt-1 w-full rounded-md border border-[#DDE3E8] bg-white p-2.5 text-sm outline-none focus:border-[#45677D]"
                />
                <div className="mt-2 flex flex-wrap gap-2">
                  {actions[selected.status].map((action) => (
                    <button
                      key={action.to}
                      type="button"
                      disabled={saving}
                      onClick={() => void changeStatus(action.to, action.needsNote)}
                      className={`rounded-md px-3 py-1.5 text-xs font-medium disabled:opacity-50 ${
                        action.to === 'resolved'
                          ? 'bg-[#24485F] text-white hover:bg-[#19394E]'
                          : 'border border-[#DCE2E7] text-[#416F85] hover:bg-[#F4F7F8]'
                      }`}
                    >
                      {action.label}
                    </button>
                  ))}
                </div>
                {actionError && (
                  <p className="mt-2 text-xs text-red-700" role="alert">{actionError}</p>
                )}
              </div>

              <div>
                <h3 className="mb-2 text-sm font-semibold text-[#263746]">History</h3>
                <ol className="space-y-3 border-l border-[#DDE3E8] pl-4">
                  {selected.events.map((event) => (
                    <li key={event.id} className="relative text-xs">
                      <span className="absolute -left-[21px] top-1 h-2.5 w-2.5 rounded-full border-2 border-white bg-[#45677D]" />
                      <div className="flex flex-wrap items-center gap-1.5 text-[#53616E]">
                        <StatusBadge status={event.to_status} />
                        <span>
                          {event.username ? `by ${event.username}` : 'raised by the detection pipeline'}
                        </span>
                        <span className="text-[#89949E]">· {new Date(event.created_at).toLocaleString()}</span>
                      </div>
                      {event.note && (
                        <p className="mt-1 whitespace-pre-wrap rounded bg-[#F6F8F9] px-2.5 py-1.5 text-[#263746]">
                          {event.note}
                        </p>
                      )}
                    </li>
                  ))}
                </ol>
              </div>
            </div>
          </div>
        </section>
      )}
    </>
  )
}
