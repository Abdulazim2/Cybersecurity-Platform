import type { RiskLevel } from '../types'

// Badge colours per risk level (light and dark mode friendly).
export const riskLevelStyles: Record<RiskLevel, string> = {
  low: 'bg-emerald-500/10 text-emerald-700 ring-emerald-600/20',
  medium: 'bg-amber-500/10 text-amber-700 ring-amber-600/20',
  high: 'bg-orange-500/10 text-orange-700 ring-orange-600/25',
  critical: 'bg-red-500/10 text-red-700 ring-red-600/25',
}

export const riskBarColors: Record<RiskLevel, string> = {
  low: 'bg-emerald-500',
  medium: 'bg-amber-500',
  high: 'bg-orange-500',
  critical: 'bg-red-600',
}

export const riskLevelLabel = (level: RiskLevel) =>
  level.charAt(0).toUpperCase() + level.slice(1)

export const threatClassStyles: Record<string, string> = {
  attack: 'bg-red-500/10 text-red-700',
  suspicious: 'bg-amber-500/10 text-amber-700',
  normal: 'bg-emerald-500/10 text-emerald-700',
}

export const formatRisk = (score: number) => score.toFixed(2)
