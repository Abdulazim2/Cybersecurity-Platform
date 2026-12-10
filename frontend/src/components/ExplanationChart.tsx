import type { PredictionExplanation } from '../types'

type ExplanationChartProps = {
  explanation: PredictionExplanation
  label: string | null
}

const formatContribution = (value: number) =>
  `${value > 0 ? '+' : ''}${value.toFixed(2)}`

// Diverging bar chart: red bars push the model toward its predicted
// label, blue bars push away from it. Bar length is relative to the
// strongest feature.
export default function ExplanationChart({ explanation, label }: ExplanationChartProps) {
  const strongest = Math.max(
    ...explanation.contributions.map((entry) => Math.abs(entry.contribution)),
    Number.EPSILON,
  )
  const target = label?.trim() ? `'${label.trim()}'` : 'this result'

  return (
    <div>
      <p className="rounded-md border-l-4 border-red-500 bg-[#F6F8F9] px-4 py-3 text-sm text-[#263746]">
        {explanation.summary}
      </p>

      <ul className="mt-4 space-y-2" aria-label="Feature contributions">
        {explanation.contributions.map((entry) => {
          const width = `${(Math.abs(entry.contribution) / strongest) * 50}%`
          const positive = entry.contribution > 0

          return (
            <li
              key={entry.feature}
              className="grid grid-cols-[minmax(0,10rem)_1fr_3.5rem] items-center gap-3 text-xs sm:grid-cols-[minmax(0,14rem)_1fr_4rem]"
            >
              <span className="truncate text-[#53616E]" title={entry.feature}>
                <span className="font-medium text-[#263746]">{entry.feature}</span>
                {entry.value !== null && (
                  <span className="text-[#82909C]"> = {String(entry.value)}</span>
                )}
              </span>

              <div className="relative h-4 rounded-sm bg-[#F6F8F9]">
                <div className="absolute inset-y-0 left-1/2 w-px bg-[#CBD3DA]" />
                <div
                  className={`absolute inset-y-0.5 rounded-sm ${
                    positive ? 'left-1/2 bg-red-500' : 'right-1/2 bg-blue-500'
                  }`}
                  style={{ width }}
                />
              </div>

              <span
                className={`text-right font-mono font-medium ${
                  positive ? 'text-red-700' : 'text-blue-700'
                }`}
              >
                {formatContribution(entry.contribution)}
              </span>
            </li>
          )
        })}
      </ul>

      <div className="mt-4 flex flex-wrap items-center gap-x-5 gap-y-2 text-[11px] text-[#82909C]">
        <span className="flex items-center gap-1.5">
          <span className="h-2.5 w-2.5 rounded-sm bg-red-500" />
          Pushes toward {target}
        </span>
        <span className="flex items-center gap-1.5">
          <span className="h-2.5 w-2.5 rounded-sm bg-blue-500" />
          Pushes away from it
        </span>
        <span>Method: {explanation.method.toUpperCase()}</span>
        {explanation.base_value !== null && (
          <span>Base value: {explanation.base_value.toFixed(2)}</span>
        )}
        {explanation.omitted > 0 && (
          <span>{explanation.omitted} weaker features not shown</span>
        )}
      </div>
    </div>
  )
}
