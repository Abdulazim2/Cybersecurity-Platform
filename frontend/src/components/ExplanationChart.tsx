import type { Prediction, PredictionExplanation } from '../types'
import { factorName, factorValue } from '../utils/modelText'

type ExplanationChartProps = {
  explanation: PredictionExplanation
  modelName: string
  threatClass: Prediction['threat_class']
}

const SHOWN = 5

// What drove the result, strongest first. A bar's length is the factor's
// share of all the influence listed.
export default function ExplanationChart({
  explanation,
  modelName,
  threatClass,
}: ExplanationChartProps) {
  const total = explanation.contributions.reduce(
    (sum, entry) => sum + Math.abs(entry.contribution),
    0,
  )
  const factors = explanation.contributions
    .map((entry) => ({ ...entry, share: total ? Math.abs(entry.contribution) / total : 0 }))
    .filter((entry) => entry.share >= 0.01)
  const supporting = factors.filter((entry) => entry.contribution > 0).slice(0, SHOWN)
  const opposing = factors.filter((entry) => entry.contribution < 0).slice(0, SHOWN)
  const isAlert = threatClass === 'attack' || threatClass === 'suspicious'

  const list = (entries: typeof factors, color: string) => (
    <ul className="space-y-3">
      {entries.map((entry) => {
        const value = factorValue(modelName, entry)

        return (
          <li key={entry.feature}>
            <div className="mb-1 flex items-baseline justify-between gap-4 text-xs">
              <span className="min-w-0 break-words text-[#53616E]">
                <span className="font-medium text-[#263746]">
                  {factorName(modelName, entry.feature)}
                </span>
                {value !== null && `: ${value}`}
              </span>
              <span className="shrink-0 text-[#82909C]">{Math.round(entry.share * 100)}%</span>
            </div>
            <div className="h-1.5 rounded-full bg-[#EEF1F4]">
              <div
                className={`h-1.5 rounded-full ${color}`}
                style={{ width: `${entry.share * 100}%` }}
              />
            </div>
          </li>
        )
      })}
    </ul>
  )

  return (
    <div className="space-y-5">
      {supporting.length > 0 && (
        <div>
          <p className="mb-3 text-xs text-[#82909C]">
            {isAlert ? 'What made the model raise it' : 'What looked normal'}
          </p>
          {list(supporting, isAlert ? 'bg-red-500' : 'bg-emerald-500')}
        </div>
      )}

      {opposing.length > 0 && (
        <div>
          <p className="mb-3 text-xs text-[#82909C]">
            {isAlert ? 'What looked normal' : 'What looked less normal'}
          </p>
          {list(opposing, isAlert ? 'bg-emerald-500' : 'bg-amber-500')}
        </div>
      )}

      <p className="text-[11px] text-[#82909C]">
        Percentages show each factor&apos;s share of the influence on this result, not the
        chance of an attack.
      </p>
    </div>
  )
}
