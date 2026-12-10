import { useEffect, useState } from 'react'
import { ShieldCheck, ShieldOff } from 'lucide-react'

import { datasetTypeLabels } from '../constants'
import api from '../services/api'

type PrivacyStatus = {
  pseudonymization_enabled: boolean
  pseudonymized_fields: Record<string, string[]>
}

type PrivacyPanelProps = {
  // Only company admins can compute tokens (the endpoint enforces it).
  canLookup: boolean
}

export default function PrivacyPanel({ canLookup }: PrivacyPanelProps) {
  const [status, setStatus] = useState<PrivacyStatus | null>(null)
  const [kind, setKind] = useState<'ip' | 'user'>('ip')
  const [value, setValue] = useState('')
  const [token, setToken] = useState('')
  const [lookupError, setLookupError] = useState('')

  useEffect(() => {
    api
      .get<PrivacyStatus>('/privacy/status')
      .then((response) => setStatus(response.data))
      .catch((error) => console.error('Failed to load privacy status:', error))
  }, [])

  const lookup = async () => {
    setToken('')
    setLookupError('')

    try {
      const response = await api.post<{ token: string }>('/privacy/pseudonym', {
        kind,
        value: value.trim(),
      })
      setToken(response.data.token)
    } catch (error) {
      const detail = (error as { response?: { data?: { detail?: unknown } } })
        ?.response?.data?.detail
      setLookupError(typeof detail === 'string' ? detail : 'Lookup failed.')
    }
  }

  if (!status) return null

  const enabled = status.pseudonymization_enabled
  const fields = Object.entries(status.pseudonymized_fields).filter(
    ([, names]) => names.length > 0,
  )

  return (
    <div
      className={`rounded-lg border p-5 ${
        enabled ? 'border-emerald-600/25 bg-emerald-500/5' : 'border-amber-600/25 bg-amber-500/5'
      }`}
    >
      <div className="flex items-start gap-3">
        {enabled ? (
          <ShieldCheck size={20} className="mt-0.5 shrink-0 text-emerald-700" />
        ) : (
          <ShieldOff size={20} className="mt-0.5 shrink-0 text-amber-700" />
        )}

        <div className="min-w-0 flex-1">
          <h2 className="text-sm font-semibold text-[#263746]">
            {enabled
              ? 'Identifiers are pseudonymized on upload'
              : 'Pseudonymization is off'}
          </h2>
          <p className="mt-1 text-xs text-[#53616E]">
            {enabled
              ? 'IP addresses and usernames are replaced by keyed tokens before storage. The same value keeps the same token, so events still correlate, but the real value is never stored.'
              : 'Uploaded identifiers are stored as they are. An administrator can enable pseudonymization with the PSEUDONYMIZATION_KEY setting.'}
          </p>
          <p className="mt-2 text-[11px] text-[#82909C]">
            {fields
              .map(([type, names]) => `${datasetTypeLabels[type] ?? type}: ${names.join(', ')}`)
              .join(' · ')}
            {' · '}IP addresses inside system log messages
          </p>

          {enabled && canLookup && (
            <div className="mt-4 border-t border-[#E5E9ED] pt-4">
              <p className="text-xs font-medium text-[#263746]">Find a known value</p>
              <p className="mt-0.5 text-[11px] text-[#82909C]">
                Get the token of an IP address or username to search for it. Tokens cannot be turned back into values.
              </p>
              <div className="mt-2 flex flex-wrap gap-2">
                <select
                  value={kind}
                  onChange={(event) => setKind(event.target.value as 'ip' | 'user')}
                  className="rounded-md border border-[#DDE3E8] bg-white px-2 py-1.5 text-xs"
                  aria-label="Value type"
                >
                  <option value="ip">IP address</option>
                  <option value="user">Username</option>
                </select>
                <input
                  value={value}
                  onChange={(event) => setValue(event.target.value)}
                  maxLength={255}
                  placeholder={kind === 'ip' ? '10.0.0.5' : 'm.hassan'}
                  className="min-w-0 flex-1 rounded-md border border-[#DDE3E8] bg-white px-2.5 py-1.5 text-xs"
                  aria-label="Value"
                />
                <button
                  type="button"
                  disabled={!value.trim()}
                  onClick={() => void lookup()}
                  className="rounded-md bg-[#24485F] px-3 py-1.5 text-xs font-medium text-white hover:bg-[#19394E] disabled:opacity-50"
                >
                  Get token
                </button>
              </div>
              {token && (
                <p className="mt-2 text-xs text-[#53616E]">
                  Token: <code className="rounded bg-white px-1.5 py-0.5 font-mono text-[#263746]">{token}</code>
                </p>
              )}
              {lookupError && <p className="mt-2 text-xs text-red-700">{lookupError}</p>}
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
