import type { RiskLevel } from '../types'
import { formatRisk, riskLevelLabel, riskLevelStyles } from '../utils/risk'

type RiskBadgeProps = {
  level: RiskLevel
  score?: number
}

export default function RiskBadge({ level, score }: RiskBadgeProps) {
  return (
    <span
      className={`inline-flex items-center gap-1.5 whitespace-nowrap rounded-md px-2 py-0.5 text-[11px] font-semibold ring-1 ring-inset ${riskLevelStyles[level]}`}
    >
      {riskLevelLabel(level)}
      {score !== undefined && (
        <span className="font-mono font-medium opacity-80">
          {formatRisk(score)}
        </span>
      )}
    </span>
  )
}
