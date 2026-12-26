import { useCallback, useEffect, useState } from 'react'
import {
  ArrowRight,
  Cable,
  Check,
  Copy,
  Download,
  Factory as FactoryIcon,
  KeyRound,
  Loader2,
  Lock,
  Power,
  Server,
} from 'lucide-react'

import FactoryChip from '../components/FactoryChip'
import { datasetTypeLabels } from '../constants'
import api from '../services/api'
import type {
  ConnectionDataType,
  ConnectionToken,
  FactoryConnection,
  FactoryItem,
} from '../types'

type ConnectionsPageProps = {
  factories: FactoryItem[]
  canManage: boolean
}

const LIST_REFRESH_MS = 15000
const SETUP_REFRESH_MS = 4000

const statusStyles: Record<string, string> = {
  Online: 'bg-emerald-500/10 text-emerald-700 ring-emerald-600/20',
  Offline: 'bg-amber-500/10 text-amber-700 ring-amber-600/20',
  Inactive: 'bg-slate-500/10 text-slate-600 ring-slate-500/20',
  Waiting: 'bg-sky-500/10 text-sky-700 ring-sky-600/20',
}

const exampleFiles: Record<string, string> = {
  traffic_logs: 'traffic.csv',
  iot_logs: 'iot_events.csv',
  system_logs: 'system.csv',
  authorization_logs: 'auth.csv',
}

const errorText = (error: unknown, fallback: string) => {
  const detail = (error as { response?: { data?: { detail?: unknown } } })?.response?.data?.detail
  return typeof detail === 'string' ? detail : fallback
}

// The API sends UTC; some databases drop the offset, so add it back.
const parseUtc = (value: string) =>
  new Date(/(Z|[+-]\d{2}:?\d{2})$/.test(value) ? value : `${value}Z`)

const timeAgo = (value: string | null) => {
  if (!value) return 'never'
  const seconds = Math.max(0, (Date.now() - parseUtc(value).getTime()) / 1000)
  if (seconds < 60) return 'just now'
  if (seconds < 3600) return `${Math.floor(seconds / 60)} min ago`
  if (seconds < 86400) return `${Math.floor(seconds / 3600)} h ago`
  return `${Math.floor(seconds / 86400)} d ago`
}

const displayStatus = (connection: FactoryConnection) =>
  connection.status === 'Offline' && !connection.last_seen ? 'Waiting' : connection.status

function CopyButton({ text, label = 'Copy' }: { text: string; label?: string }) {
  const [copied, setCopied] = useState(false)

  return (
    <button
      type="button"
      onClick={() => {
        void navigator.clipboard.writeText(text).then(() => {
          setCopied(true)
          window.setTimeout(() => setCopied(false), 1500)
        })
      }}
      className="inline-flex shrink-0 items-center gap-1 rounded-md border border-[#DDE3E8] bg-white px-2 py-1 text-[11px] font-medium text-[#53616E] hover:bg-[#F5F7F8]"
    >
      {copied ? <Check size={12} /> : <Copy size={12} />}
      {copied ? 'Copied' : label}
    </button>
  )
}

function CodeBlock({ title, code }: { title: string; code: string }) {
  return (
    <div className="rounded-md border border-[#E1E6EA] bg-[#F8FAFB]">
      <div className="flex items-center justify-between border-b border-[#E9EDF0] px-3 py-1.5">
        <span className="text-[11px] font-medium text-[#6B7883]">{title}</span>
        <CopyButton text={code} />
      </div>
      <pre className="overflow-x-auto px-3 py-2 font-mono text-[11.5px] leading-5 text-[#263746]">{code}</pre>
    </div>
  )
}

function HowItWorks() {
  const steps = [
    { icon: FactoryIcon, title: 'Factory logs', text: 'Network, IoT, system or access logs stay inside the factory.' },
    { icon: Server, title: 'Collector', text: 'A small program next to the logs reads new lines as they are written.' },
    { icon: Lock, title: 'Outbound HTTPS', text: 'Sends batches every few seconds. Nothing is opened into the factory network.' },
    { icon: Cable, title: 'INDUSHIELD', text: 'Checks, pseudonymizes and analyses the data; alerts follow within seconds.' },
  ]

  return (
    <div className="mb-6 grid gap-3 rounded-lg border border-[#E5E9ED] bg-white p-5 md:grid-cols-4">
      {steps.map((step, index) => (
        <div key={step.title} className="relative flex gap-3">
          <div className="h-fit rounded-md bg-[#F0F4F6] p-2 text-[#45677D]">
            <step.icon size={16} />
          </div>
          <div className="min-w-0">
            <p className="text-xs font-semibold text-[#263746]">{step.title}</p>
            <p className="mt-0.5 text-[11px] leading-4 text-[#82909C]">{step.text}</p>
          </div>
          {index < steps.length - 1 && (
            <ArrowRight size={14} className="absolute -right-2 top-2 hidden text-[#B5C0C8] md:block" />
          )}
        </div>
      ))}
    </div>
  )
}

type SetupProps = {
  token: ConnectionToken
  connection: FactoryConnection | undefined
  dataType: ConnectionDataType | undefined
  factoryName: string
  onClose: () => void
}

function SetupPanel({ token, connection, dataType, factoryName, onClose }: SetupProps) {
  const [downloadError, setDownloadError] = useState('')
  const platformUrl = String(api.defaults.baseURL || window.location.origin).replace(/\/$/, '')
  const file = exampleFiles[token.data_type] ?? 'logs.csv'
  const receiving = (connection?.records_received ?? 0) > 0

  const powershell = [
    `$env:INDUSHIELD_TOKEN = "${token.sensor_token}"`,
    `python indushield_collector.py --url ${platformUrl} --file C:\\logs\\${file}`,
  ].join('\n')

  const linux = [
    `export INDUSHIELD_TOKEN='${token.sensor_token}'`,
    `python3 indushield_collector.py --url ${platformUrl} --file /var/log/indushield/${file}`,
  ].join('\n')

  const download = async () => {
    setDownloadError('')
    try {
      const response = await api.get('/sensors/collector/download', { responseType: 'blob' })
      const url = URL.createObjectURL(response.data as Blob)
      const link = document.createElement('a')
      link.href = url
      link.download = 'indushield_collector.py'
      link.click()
      URL.revokeObjectURL(url)
    } catch {
      setDownloadError('Download failed. Try again.')
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-start justify-center overflow-y-auto bg-[#0F1C26]/40 p-4 sm:p-8">
      <div className="w-full max-w-2xl rounded-lg border border-[#E5E9ED] bg-white shadow-xl" role="dialog" aria-modal="true" aria-labelledby="setup-title">
        <div className="border-b border-[#E9EDF0] p-5">
          <p className="text-xs font-medium text-[#82909C]">
            {factoryName} · {datasetTypeLabels[token.data_type] ?? token.data_type}
          </p>
          <h2 id="setup-title" className="mt-1 text-lg font-semibold text-[#263746]">
            Set up “{token.name}”
          </h2>
        </div>

        <div className="space-y-5 p-5">
          <section>
            <h3 className="text-sm font-semibold text-[#263746]">1. Keep the connection token</h3>
            <div className="mt-2 rounded-md border border-amber-600/25 bg-amber-500/5 p-3">
              <div className="flex items-center gap-2">
                <KeyRound size={14} className="shrink-0 text-amber-700" />
                <code className="min-w-0 flex-1 break-all font-mono text-xs text-[#263746]">{token.sensor_token}</code>
                <CopyButton text={token.sensor_token} />
              </div>
              <p className="mt-2 text-[11px] text-amber-800">
                Shown only now: the platform stores a hash, not the token. If it is lost, replace it from the connection list.
              </p>
            </div>
          </section>

          <section>
            <h3 className="text-sm font-semibold text-[#263746]">2. Put the collector next to the logs</h3>
            <p className="mt-1 text-xs text-[#6B7883]">
              One Python file, nothing to install (Python 3.10 or later). Run it on a machine that can read the log file and reach this platform.
            </p>
            <button
              type="button"
              onClick={() => void download()}
              className="mt-2 inline-flex items-center gap-1.5 rounded-md border border-[#DDE3E8] px-3 py-1.5 text-xs font-medium text-[#24485F] hover:bg-[#F5F7F8]"
            >
              <Download size={13} /> Download indushield_collector.py
            </button>
            {downloadError && <p className="mt-1 text-xs text-red-700">{downloadError}</p>}
            {dataType && (
              <p className="mt-2 text-[11px] text-[#6B7883]">
                The log (CSV with a header row, or JSON lines) needs these columns:{' '}
                <span className="font-mono text-[#263746]">{dataType.required.join(', ')}</span>
                {dataType.optional.length > 0 && (
                  <>
                    {' '}· optional: <span className="font-mono">{dataType.optional.join(', ')}</span>
                  </>
                )}
              </p>
            )}
          </section>

          <section className="space-y-2">
            <h3 className="text-sm font-semibold text-[#263746]">3. Start it</h3>
            <CodeBlock title="Windows (PowerShell)" code={powershell} />
            <CodeBlock title="Linux" code={linux} />
            <p className="text-[11px] text-[#82909C]">
              Change the file path to your log. Use an https:// address in production: the collector refuses to send the token over plain HTTP except to this computer.
            </p>
          </section>

          <div
            className={`flex items-center gap-2 rounded-md p-3 text-xs ${
              receiving ? 'bg-emerald-500/10 text-emerald-800' : 'bg-[#F5F7F8] text-[#53616E]'
            }`}
            role="status"
          >
            {receiving ? <Check size={14} /> : <Loader2 size={14} className="animate-spin" />}
            {receiving
              ? `Connected: ${connection?.records_received.toLocaleString()} records received.`
              : 'Waiting for the first data from the collector…'}
          </div>
        </div>

        <div className="flex justify-end border-t border-[#E9EDF0] p-4">
          <button
            type="button"
            onClick={onClose}
            className="rounded-md bg-[#24485F] px-4 py-2 text-sm font-medium text-white hover:bg-[#19394E]"
          >
            {receiving ? 'Done' : 'Finish later'}
          </button>
        </div>
      </div>
    </div>
  )
}

export default function ConnectionsPage({ factories, canManage }: ConnectionsPageProps) {
  const [connections, setConnections] = useState<FactoryConnection[] | null>(null)
  const [dataTypes, setDataTypes] = useState<ConnectionDataType[]>([])
  const [loadError, setLoadError] = useState('')
  const [formOpen, setFormOpen] = useState(false)
  const [name, setName] = useState('')
  const [factoryId, setFactoryId] = useState('')
  const [dataType, setDataType] = useState('traffic_logs')
  const [saving, setSaving] = useState(false)
  const [formError, setFormError] = useState('')
  const [actionError, setActionError] = useState('')
  const [setupToken, setSetupToken] = useState<ConnectionToken | null>(null)

  const load = useCallback(async () => {
    try {
      const response = await api.get<FactoryConnection[]>('/sensors/')
      setConnections(response.data)
      setLoadError('')
    } catch (error) {
      setLoadError(errorText(error, 'Could not load the connections.'))
    }
  }, [])

  useEffect(() => {
    if (!canManage) return

    void api
      .get<ConnectionDataType[]>('/sensors/data-types')
      .then((response) => setDataTypes(response.data))
      .catch(() => setDataTypes([]))
  }, [canManage])

  // Refresh faster while the setup panel waits for the first data.
  useEffect(() => {
    if (!canManage) return

    const first = window.setTimeout(() => void load(), 0)
    const interval = window.setInterval(
      () => void load(),
      setupToken ? SETUP_REFRESH_MS : LIST_REFRESH_MS,
    )

    return () => {
      window.clearTimeout(first)
      window.clearInterval(interval)
    }
  }, [canManage, load, setupToken])

  const factoryName = (id: number) =>
    factories.find((factory) => factory.id === id)?.name ??
    list.find((connection) => connection.factory_id === id)?.factory_name ??
    `Factory #${id}`

  const create = async () => {
    setSaving(true)
    setFormError('')

    try {
      const response = await api.post<ConnectionToken>('/sensors/', {
        name: name.trim(),
        factory_id: Number(factoryId),
        data_type: dataType,
      })
      setFormOpen(false)
      setName('')
      setSetupToken(response.data)
      void load()
    } catch (error) {
      setFormError(errorText(error, 'Could not create the connection.'))
    } finally {
      setSaving(false)
    }
  }

  const rotate = async (connection: FactoryConnection) => {
    if (!window.confirm(`Replace the token of “${connection.name}”? The collector stops until it gets the new token.`)) return

    setActionError('')
    try {
      const response = await api.post<ConnectionToken>(`/sensors/${connection.id}/rotate-token`)
      setSetupToken(response.data)
    } catch (error) {
      setActionError(errorText(error, 'Could not replace the token.'))
    }
  }

  const toggle = async (connection: FactoryConnection) => {
    if (connection.is_active && !window.confirm(`Disable “${connection.name}”? Its data will be refused until it is enabled again.`)) return

    setActionError('')
    try {
      await api.patch(`/sensors/${connection.id}/status`, { is_active: !connection.is_active })
      void load()
    } catch (error) {
      setActionError(errorText(error, 'Could not change the connection.'))
    }
  }

  if (!canManage) {
    return (
      <section>
        <h1 className="text-2xl font-semibold tracking-tight">Factory Connections</h1>
        <p className="mt-3 rounded-lg border border-[#E5E9ED] bg-white p-5 text-sm text-[#53616E]">
          Only administrators can connect factories. Live data from connected factories appears in Datasets, Alerts and the risk overview.
        </p>
      </section>
    )
  }

  const list = connections ?? []
  const online = list.filter((item) => item.status === 'Online').length
  const received = list.reduce((sum, item) => sum + item.records_received, 0)
  const setupConnection = setupToken ? list.find((item) => item.id === setupToken.id) : undefined

  return (
    <section>
      <div className="mb-7 flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
        <div>
          <p className="text-xs font-medium text-[#82909C]">INFRASTRUCTURE MANAGEMENT</p>
          <h1 className="mt-2 text-2xl font-semibold tracking-tight">Factory Connections</h1>
          <p className="mt-1 text-sm text-[#82909C]">
            Send factory logs to the platform live, instead of uploading files.
          </p>
        </div>
        <button
          type="button"
          onClick={() => {
            setFormError('')
            setFactoryId(factoryId || String(factories[0]?.id ?? ''))
            setFormOpen(true)
          }}
          disabled={factories.length === 0}
          className="rounded-md bg-[#24485F] px-4 py-2.5 text-sm font-medium text-white hover:bg-[#19394E] disabled:opacity-50"
        >
          + Connect a factory
        </button>
      </div>

      <div className="mb-6 grid grid-cols-1 gap-4 sm:grid-cols-3">
        {[
          ['Connections', list.length.toLocaleString()],
          ['Online now', `${online} of ${list.length}`],
          ['Records received', received.toLocaleString()],
        ].map(([label, value]) => (
          <div key={label} className="rounded-lg border border-[#E5E9ED] bg-white p-5">
            <p className="text-xs font-medium text-[#7C8995]">{label}</p>
            <p className="mt-3 text-2xl font-semibold">{value}</p>
          </div>
        ))}
      </div>

      <HowItWorks />

      {formOpen && (
        <div className="mb-6 rounded-lg border border-[#E5E9ED] bg-white p-5">
          <h3 className="text-sm font-semibold">New connection</h3>
          <p className="mt-1 text-xs text-[#82909C]">
            One connection per log source. Each gets its own token, so one can be replaced or disabled without touching the others.
          </p>
          <div className="mt-4 grid gap-3 sm:grid-cols-3">
            <label className="text-xs font-medium text-[#53616E]">
              Name
              <input
                value={name}
                onChange={(event) => setName(event.target.value)}
                maxLength={150}
                placeholder="Plant A firewall"
                className="mt-1 w-full rounded-md border border-[#DDE3E8] px-3 py-2 text-sm font-normal"
              />
            </label>
            <label className="text-xs font-medium text-[#53616E]">
              Factory
              <select
                value={factoryId}
                onChange={(event) => setFactoryId(event.target.value)}
                className="mt-1 w-full rounded-md border border-[#DDE3E8] bg-white px-3 py-2 text-sm font-normal"
              >
                {factories.map((factory) => (
                  <option key={factory.id} value={factory.id}>{factory.name}</option>
                ))}
              </select>
            </label>
            <label className="text-xs font-medium text-[#53616E]">
              Data
              <select
                value={dataType}
                onChange={(event) => setDataType(event.target.value)}
                className="mt-1 w-full rounded-md border border-[#DDE3E8] bg-white px-3 py-2 text-sm font-normal"
              >
                {Object.entries(datasetTypeLabels).map(([value, label]) => (
                  <option key={value} value={value}>{label}</option>
                ))}
              </select>
            </label>
          </div>
          {formError && <p className="mt-3 text-xs text-red-700">{formError}</p>}
          <div className="mt-4 flex justify-end gap-2">
            <button
              type="button"
              onClick={() => setFormOpen(false)}
              className="rounded-md border border-[#DDE3E8] px-4 py-2 text-sm text-[#53616E] hover:bg-[#F5F7F8]"
            >
              Cancel
            </button>
            <button
              type="button"
              onClick={() => void create()}
              disabled={saving || name.trim().length < 2 || !factoryId}
              className="rounded-md bg-[#24485F] px-4 py-2 text-sm font-medium text-white hover:bg-[#19394E] disabled:opacity-50"
            >
              {saving ? 'Creating…' : 'Create and get token'}
            </button>
          </div>
        </div>
      )}

      {actionError && <p className="mb-3 text-sm text-red-700">{actionError}</p>}

      <div className="rounded-lg border border-[#E5E9ED] bg-white">
        {loadError && <p className="p-5 text-sm text-red-700">{loadError}</p>}
        {!loadError && connections === null && <p className="p-5 text-sm text-[#82909C]">Loading connections…</p>}
        {!loadError && connections?.length === 0 && (
          <div className="p-8 text-center">
            <Cable size={22} className="mx-auto text-[#9AA7B1]" />
            <p className="mt-2 text-sm font-medium text-[#263746]">No factory is connected yet</p>
            <p className="mt-1 text-xs text-[#82909C]">Connect a factory to receive its logs live.</p>
          </div>
        )}

        {list.length > 0 && (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[860px] text-left text-sm">
              <thead>
                <tr className="border-b border-[#E9EDF0] text-[11px] font-medium uppercase tracking-wide text-[#82909C]">
                  <th className="px-5 py-3">Connection</th>
                  <th className="px-3 py-3">Factory</th>
                  <th className="px-3 py-3">Data</th>
                  <th className="px-3 py-3">Status</th>
                  <th className="px-3 py-3">Records</th>
                  <th className="px-3 py-3">Token</th>
                  <th className="px-5 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody>
                {list.map((connection) => {
                  const shown = displayStatus(connection)

                  return (
                    <tr key={connection.id} className="border-b border-[#F0F2F4] last:border-0">
                      <td className="px-5 py-3 font-medium text-[#263746]">{connection.name}</td>
                      <td className="px-3 py-3"><FactoryChip name={connection.factory_name} id={connection.factory_id} /></td>
                      <td className="px-3 py-3 text-[#53616E]">
                        {datasetTypeLabels[connection.data_type] ?? connection.data_type}
                      </td>
                      <td className="px-3 py-3">
                        <span className={`inline-flex rounded-md px-2 py-0.5 text-[11px] font-semibold ring-1 ring-inset ${statusStyles[shown]}`}>
                          {shown === 'Waiting' ? 'Waiting for data' : shown}
                        </span>
                        <div className="mt-0.5 text-[11px] text-[#82909C]">Last seen {timeAgo(connection.last_seen)}</div>
                      </td>
                      <td className="px-3 py-3 text-[#53616E]">{connection.records_received.toLocaleString()}</td>
                      <td className="px-3 py-3 font-mono text-xs text-[#6B7883]">
                        {connection.token_hint ? `isk_…${connection.token_hint}` : '—'}
                      </td>
                      <td className="px-5 py-3">
                        <div className="flex justify-end gap-2">
                          <button
                            type="button"
                            onClick={() => void rotate(connection)}
                            className="inline-flex items-center gap-1 rounded-md border border-[#DDE3E8] px-2.5 py-1 text-xs text-[#53616E] hover:bg-[#F5F7F8]"
                          >
                            <KeyRound size={12} /> New token
                          </button>
                          <button
                            type="button"
                            onClick={() => void toggle(connection)}
                            className={`inline-flex items-center gap-1 rounded-md border px-2.5 py-1 text-xs ${
                              connection.is_active
                                ? 'border-red-200 text-red-700 hover:bg-red-50'
                                : 'border-emerald-200 text-emerald-700 hover:bg-emerald-50'
                            }`}
                          >
                            <Power size={12} /> {connection.is_active ? 'Disable' : 'Enable'}
                          </button>
                        </div>
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {setupToken && (
        <SetupPanel
          token={setupToken}
          connection={setupConnection}
          dataType={dataTypes.find((item) => item.data_type === setupToken.data_type)}
          factoryName={factoryName(setupToken.factory_id)}
          onClose={() => setSetupToken(null)}
        />
      )}
    </section>
  )
}
