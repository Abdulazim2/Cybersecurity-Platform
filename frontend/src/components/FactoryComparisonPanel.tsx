import { useEffect, useState } from 'react'
import { ArrowDownRight, ArrowRight, ArrowUpRight, Download, Scale } from 'lucide-react'

import api from '../services/api'
import type { DailyDetections, FactoryComparison, FactoryComparisonResponse } from '../types'
import { downloadCsv } from '../utils/csv'
import RiskBadge from './RiskBadge'

const PERIODS = [7, 30, 90] as const

const percent = (value: number | null) =>
  value === null ? '—' : `${(value * 100).toFixed(value > 0 && value < 0.1 ? 1 : 0)}%`

const duration = (hours: number | null) => {
  if (hours === null) return '—'
  if (hours < 1) return `${Math.max(1, Math.round(hours * 60))} min`
  if (hours < 48) return `${hours.toFixed(1)} h`
  return `${(hours / 24).toFixed(1)} d`
}

function Change({ current, previous }: { current: number; previous: number }) {
  if (current === previous) {
    return (
      <span className="inline-flex items-center gap-0.5 text-[11px] text-[#82909C]" title="Same as the previous period">
        <ArrowRight size={12} /> same
      </span>
    )
  }

  // More detections is worse, so up is red.
  const up = current > previous
  const label =
    previous === 0 ? 'new' : `${up ? '+' : '−'}${Math.round((Math.abs(current - previous) / previous) * 100)}%`

  return (
    <span
      className={`inline-flex items-center gap-0.5 text-[11px] font-medium ${up ? 'text-red-700' : 'text-emerald-700'}`}
      title={`Previous period: ${previous}`}
    >
      {up ? <ArrowUpRight size={12} /> : <ArrowDownRight size={12} />}
      {label}
    </span>
  )
}

function Sparkline({ trend }: { trend: DailyDetections[] }) {
  const peak = Math.max(1, ...trend.map((day) => day.attacks + day.suspicious))
  const total = trend.reduce((sum, day) => sum + day.attacks + day.suspicious, 0)

  return (
    <div
      className="flex h-8 w-32 items-end gap-px"
      role="img"
      aria-label={`${total} detections over ${trend.length} days`}
    >
      {trend.map((day) => {
        const attacks = (day.attacks / peak) * 100
        const suspicious = (day.suspicious / peak) * 100

        return (
          <div
            key={day.date}
            className="flex h-full min-w-[2px] flex-1 flex-col justify-end"
            title={`${day.date}: ${day.attacks} attacks, ${day.suspicious} suspicious`}
          >
            {day.suspicious > 0 && <div className="bg-amber-400" style={{ height: `${suspicious}%` }} />}
            {day.attacks > 0 && <div className="bg-red-500" style={{ height: `${attacks}%` }} />}
            {day.attacks + day.suspicious === 0 && <div className="h-px bg-[#E1E6EA]" />}
          </div>
        )
      })}
    </div>
  )
}

const exportComparison = (days: number, factories: FactoryComparison[]) => {
  downloadCsv(`factory-comparison-${days}d.csv`, [
    [
      'Factory', 'Risk score', 'Risk level', 'Predictions', 'Attacks', 'Suspicious',
      'Previous attacks', 'Previous suspicious', 'Detection rate', 'Open alerts',
      'Closed alerts', 'False positives', 'False positive rate', 'Mean hours to close',
    ],
    ...factories.map((item) => [
      item.factory_name, item.risk_score, item.risk_level, item.predictions,
      item.attacks, item.suspicious, item.previous_attacks, item.previous_suspicious,
      item.detection_rate ?? '', item.open_alerts, item.closed_alerts,
      item.false_positives, item.false_positive_rate ?? '', item.mean_hours_to_close ?? '',
    ]),
  ])
}

export default function FactoryComparisonPanel() {
  const [days, setDays] = useState<(typeof PERIODS)[number]>(7)
  const [data, setData] = useState<FactoryComparisonResponse | null>(null)
  const [failed, setFailed] = useState(false)

  useEffect(() => {
    let active = true

    api
      .get<FactoryComparisonResponse>('/risk/comparison', { params: { days } })
      .then((response) => {
        if (!active) return
        setData(response.data)
        setFailed(false)
      })
      .catch((error) => {
        console.error('Failed to load factory comparison:', error)
        if (active) setFailed(true)
      })

    return () => {
      active = false
    }
  }, [days])

  const factories = data?.days === days ? data.factories : null

  return (
    <section className="mb-6 rounded-lg border border-[#E5E9ED] bg-white">
      <div className="flex flex-col gap-4 border-b border-[#E9EDF0] p-5 md:flex-row md:items-center md:justify-between">
        <div className="flex items-start gap-3">
          <div className="rounded-md bg-[#F0F4F6] p-2 text-[#45677D]">
            <Scale size={18} />
          </div>
          <div>
            <h3 className="text-sm font-semibold">Factory Comparison</h3>
            <p className="mt-1 text-xs text-[#89949E]">
              Detections over the last {days} days compared with the {days} days before,
              and how fast analysts handle the alerts.
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2">
          <div className="flex rounded-md border border-[#DDE3E8] p-0.5" role="group" aria-label="Period">
            {PERIODS.map((period) => (
              <button
                key={period}
                type="button"
                onClick={() => setDays(period)}
                aria-pressed={days === period}
                className={`rounded px-2.5 py-1 text-xs font-medium ${
                  days === period ? 'bg-[#24485F] text-white' : 'text-[#53616E] hover:bg-[#F5F7F8]'
                }`}
              >
                {period}d
              </button>
            ))}
          </div>
          <button
            type="button"
            disabled={!factories?.length}
            onClick={() => factories && exportComparison(days, factories)}
            className="inline-flex items-center gap-1.5 rounded-md border border-[#DDE3E8] px-2.5 py-1.5 text-xs font-medium text-[#53616E] hover:bg-[#F5F7F8] disabled:opacity-50"
          >
            <Download size={13} /> Export
          </button>
        </div>
      </div>

      {failed && <p className="p-5 text-sm text-red-700">Could not load the comparison.</p>}
      {!failed && !factories && <p className="p-5 text-sm text-[#82909C]">Loading comparison…</p>}
      {!failed && factories?.length === 0 && (
        <p className="p-5 text-sm text-[#82909C]">No active factories to compare.</p>
      )}

      {!failed && factories && factories.length > 0 && (
        <div className="overflow-x-auto">
          <table className="w-full min-w-[960px] text-left text-sm">
            <thead>
              <tr className="border-b border-[#E9EDF0] text-[11px] font-medium uppercase tracking-wide text-[#82909C]">
                <th className="px-5 py-3">Factory</th>
                <th className="px-3 py-3">Risk now</th>
                <th className="px-3 py-3">Attacks</th>
                <th className="px-3 py-3">Suspicious</th>
                <th className="px-3 py-3">Daily detections</th>
                <th className="px-3 py-3" title="Flagged predictions / analysed predictions">Detection rate</th>
                <th className="px-3 py-3">Open alerts</th>
                <th className="px-3 py-3" title="Share of closed alerts dismissed as false positives">False positives</th>
                <th className="px-5 py-3" title="From alert to resolved or dismissed">Time to close</th>
              </tr>
            </thead>
            <tbody>
              {factories.map((item) => (
                <tr key={item.factory_id} className="border-b border-[#F0F2F4] last:border-0">
                  <td className="px-5 py-3 font-medium text-[#263746]">{item.factory_name}</td>
                  <td className="px-3 py-3">
                    <RiskBadge level={item.risk_level} score={item.risk_score} />
                  </td>
                  <td className="px-3 py-3">
                    <div className="font-semibold text-[#263746]">{item.attacks}</div>
                    <Change current={item.attacks} previous={item.previous_attacks} />
                  </td>
                  <td className="px-3 py-3">
                    <div className="font-semibold text-[#263746]">{item.suspicious}</div>
                    <Change current={item.suspicious} previous={item.previous_suspicious} />
                  </td>
                  <td className="px-3 py-3">
                    <Sparkline trend={item.trend} />
                  </td>
                  <td className="px-3 py-3 text-[#53616E]">
                    {percent(item.detection_rate)}
                    <div className="text-[11px] text-[#82909C]">of {item.predictions.toLocaleString()}</div>
                  </td>
                  <td className="px-3 py-3">
                    <span className={item.open_alerts > 0 ? 'font-semibold text-red-700' : 'text-[#82909C]'}>
                      {item.open_alerts}
                    </span>
                  </td>
                  <td className="px-3 py-3 text-[#53616E]">
                    {percent(item.false_positive_rate)}
                    {item.closed_alerts > 0 && (
                      <div className="text-[11px] text-[#82909C]">
                        {item.false_positives} of {item.closed_alerts} closed
                      </div>
                    )}
                  </td>
                  <td className="px-5 py-3 text-[#53616E]">{duration(item.mean_hours_to_close)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <div className="flex items-center gap-4 px-5 py-3 text-[11px] text-[#82909C]">
            <span className="inline-flex items-center gap-1.5"><span className="h-2 w-2 bg-red-500" /> Attacks</span>
            <span className="inline-flex items-center gap-1.5"><span className="h-2 w-2 bg-amber-400" /> Suspicious</span>
            <span>Detections an analyst dismissed as false positives are not counted.</span>
          </div>
        </div>
      )}
    </section>
  )
}
