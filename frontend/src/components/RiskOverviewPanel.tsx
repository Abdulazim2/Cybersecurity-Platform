import { useEffect, useState } from 'react'
import { ShieldAlert } from 'lucide-react'

import api from '../services/api'
import { datasetTypeLabels, REFRESH_INTERVAL_MS } from '../constants'
import type { RiskOverview } from '../types'
import { formatRisk, riskBarColors } from '../utils/risk'
import RiskBadge from './RiskBadge'

const WINDOW_HOURS = 72

export default function RiskOverviewPanel() {
  const [overview, setOverview] = useState<RiskOverview | null>(null)
  const [failed, setFailed] = useState(false)

  useEffect(() => {
    const load = async () => {
      try {
        const response = await api.get<RiskOverview>('/risk/overview', {
          params: { window_hours: WINDOW_HOURS },
        })
        setOverview(response.data)
        setFailed(false)
      } catch (error) {
        console.error('Failed to load risk overview:', error)
        setFailed(true)
      }
    }

    void load()

    const interval = window.setInterval(load, REFRESH_INTERVAL_MS)

    return () => window.clearInterval(interval)
  }, [])

  const company = overview?.company

  return (
    <section className="mb-6 rounded-lg border border-[#E5E9ED] bg-white">
      <div className="flex flex-col gap-4 border-b border-[#E9EDF0] p-5 md:flex-row md:items-center md:justify-between">
        <div className="flex items-start gap-3">
          <div className="rounded-md bg-[#F0F4F6] p-2 text-[#45677D]">
            <ShieldAlert size={18} />
          </div>

          <div>
            <h3 className="text-sm font-semibold">Risk Overview</h3>
            <p className="mt-1 text-xs text-[#89949E]">
              Combined risk from all detection models, last {WINDOW_HOURS} hours.
              Older detections fade (half-life {overview?.half_life_hours ?? 6} h).
            </p>
          </div>
        </div>

        {company && (
          <div className="flex flex-wrap items-center gap-x-6 gap-y-2">
            <div>
              <p className="text-[11px] font-medium uppercase tracking-wide text-[#82909C]">
                Company risk
              </p>
              <div className="mt-1 flex items-center gap-2">
                <span className="text-2xl font-semibold tracking-tight">
                  {formatRisk(company.score)}
                </span>
                <RiskBadge level={company.level} />
              </div>
            </div>

            <div className="text-xs text-[#53616E]">
              <p>
                <span className="font-semibold">{company.factories_at_risk}</span>
                {' '}of {company.factories} factories at high risk
              </p>
              <p className="mt-1">
                <span className="font-semibold text-red-700">{company.attacks}</span> attacks
                {' · '}
                <span className="font-semibold text-amber-700">{company.suspicious}</span> suspicious
              </p>
            </div>
          </div>
        )}
      </div>

      {failed && !overview ? (
        <p className="p-5 text-sm text-[#687684]">Risk data is unavailable right now.</p>
      ) : !overview ? (
        <p className="p-5 text-sm text-[#687684]">Loading risk data…</p>
      ) : overview.factories.length === 0 ? (
        <p className="p-5 text-sm text-[#687684]">No active factories yet.</p>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full min-w-[820px] text-left">
            <thead>
              <tr className="border-b border-[#E9EDF0] text-[11px] font-medium uppercase tracking-wide text-[#82909C]">
                <th className="px-5 py-3">Factory</th>
                <th className="px-5 py-3">Risk</th>
                <th className="px-5 py-3">Detections</th>
                <th className="min-w-[260px] px-5 py-3">Contributing data</th>
                <th className="px-5 py-3">Last detection</th>
              </tr>
            </thead>

            <tbody>
              {overview.factories.map((factory) => (
                <tr key={factory.factory_id} className="border-b border-[#F0F2F4] last:border-0">
                  <td className="px-5 py-3.5 text-sm font-medium text-[#263746]">
                    {factory.factory_name}
                  </td>

                  <td className="px-5 py-3.5">
                    <div className="flex items-center gap-3">
                      <div
                        className="h-1.5 w-24 overflow-hidden rounded-full bg-[#EDF0F2]"
                        role="meter"
                        aria-label={`${factory.factory_name} risk`}
                        aria-valuemin={0}
                        aria-valuemax={1}
                        aria-valuenow={factory.score}
                      >
                        <div
                          className={`h-full rounded-full ${riskBarColors[factory.level]}`}
                          style={{ width: `${Math.round(factory.score * 100)}%` }}
                        />
                      </div>
                      <RiskBadge level={factory.level} score={factory.score} />
                    </div>
                  </td>

                  <td className="px-5 py-3.5 text-xs text-[#53616E]">
                    {factory.attacks + factory.suspicious === 0 ? (
                      'None'
                    ) : (
                      <>
                        <span className="font-semibold text-red-700">{factory.attacks}</span> attacks,{' '}
                        <span className="font-semibold text-amber-700">{factory.suspicious}</span> suspicious
                      </>
                    )}
                  </td>

                  <td className="px-5 py-3.5">
                    <div className="flex flex-wrap gap-1.5">
                      {Object.entries(factory.by_data_type).length === 0 ? (
                        <span className="text-xs text-[#89949E]">—</span>
                      ) : (
                        Object.entries(factory.by_data_type).map(([type, score]) => (
                          <span
                            key={type}
                            className="rounded bg-[#F0F4F6] px-2 py-0.5 text-[11px] text-[#53616E]"
                            title={`Highest faded risk from ${datasetTypeLabels[type] ?? type}`}
                          >
                            {datasetTypeLabels[type] ?? type}{' '}
                            <span className="font-mono">{formatRisk(score)}</span>
                          </span>
                        ))
                      )}
                    </div>
                  </td>

                  <td className="whitespace-nowrap px-5 py-3.5 text-xs text-[#53616E]">
                    {factory.last_detection_at
                      ? new Date(factory.last_detection_at).toLocaleString()
                      : '—'}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  )
}
