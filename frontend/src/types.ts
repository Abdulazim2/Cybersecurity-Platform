// Shared API and UI types for the dashboard.

export type DashboardStatistics = {
  total_datasets: number
  total_records: number
  total_network_events: number
  total_predictions: number
  datasets_by_type: {
    dataset_type: string
    files_count: number
    records_count: number
  }[]
  predictions_by_label: {
    prediction_label: string
    count: number
  }[]
  factories: {
    factory_id: number
    factory_name: string
    datasets_count: number
    records_count: number
    predictions_count: number
  }[]
}

export type Notification = {
  id: number
  company_id: number
  prediction_id: number | null
  title: string
  message: string
  notification_type: string
  is_read: boolean
  created_at: string
}

export type NetworkEvent = {
  id: number
  company_id: number
  factory_id: number
  source_ip: string
  destination_ip: string
  protocol: string
  source_port: number | null
  destination_port: number | null
  packet_count: number | null
  bytes_transferred: number | null
  duration: number | null
  event_time: string | null
  created_at: string | null
}

export type Prediction = {
  id: number
  company_id: number
  factory_id: number
  uploaded_dataset_id: number
  record_index: number | null
  model_name: string
  model_version: string | null
  prediction_label: string | null
  confidence_score: number | null
  shap_explanation: Record<string, unknown> | null
  prediction_output: Record<string, unknown> | unknown[] | null
  created_at: string
  // Computed by the backend from the label and confidence.
  threat_class: 'attack' | 'suspicious' | 'normal' | null
  risk_score: number
  risk_level: RiskLevel
  // Normalized from shap_explanation by the backend; null if unrecognized.
  explanation: PredictionExplanation | null
}

export type PredictionExplanation = {
  method: string
  base_value: number | null
  contributions: {
    feature: string
    contribution: number
    value: string | number | null
  }[]
  omitted: number
  summary: string
}

export type RiskLevel = 'low' | 'medium' | 'high' | 'critical'

export type FactoryRisk = {
  factory_id: number
  factory_name: string
  company_id: number
  score: number
  level: RiskLevel
  attacks: number
  suspicious: number
  last_detection_at: string | null
  by_data_type: Record<string, number>
}

export type RiskOverview = {
  generated_at: string
  window_hours: number
  half_life_hours: number
  company: {
    score: number
    level: RiskLevel
    factories: number
    factories_at_risk: number
    attacks: number
    suspicious: number
  }
  factories: FactoryRisk[]
}

export type DailyDetections = {
  date: string
  attacks: number
  suspicious: number
}

export type FactoryComparison = {
  factory_id: number
  factory_name: string
  company_id: number
  risk_score: number
  risk_level: RiskLevel
  predictions: number
  detection_rate: number | null
  attacks: number
  suspicious: number
  previous_attacks: number
  previous_suspicious: number
  open_alerts: number
  closed_alerts: number
  false_positives: number
  false_positive_rate: number | null
  mean_hours_to_close: number | null
  trend: DailyDetections[]
}

export type FactoryComparisonResponse = {
  generated_at: string
  days: number
  period_start: string
  previous_period_start: string
  factories: FactoryComparison[]
}

export type FactoryItem = {
  id: number
  name: string
  location: string | null
  company_id: number
}

export type CompanyItem = {
  id: number
  name: string
  industry: string | null
  email: string | null
}

export type UserItem = {
  id: number
  username: string
  email: string
  company_id: number
  role_id: number
  is_active: boolean
}

export type RoleItem = {
  id: number
  name: string
  description: string | null
}

export type UploadedDataset = {
  dataset_id: number
  company_id: number
  factory_id: number
  uploaded_by: number
  dataset_type: string
  filename: string
  records_count: number
  pseudonymized: boolean
  source?: 'upload' | 'live'
  created_at: string
  columns?: string[]
  records?: Record<string, unknown>[]
}

export type CurrentUser = {
  id: number
  username: string
  email: string
  company_id: number
  role_id: number | null
  role_name: string | null
  role_description: string | null
  is_active: boolean
}

export type SystemHealth = {
  status: string
  service: string
  database: string
  last_check: string | null
}

export type MlPipelineStatus = {
  status: string
  model_loaded: boolean
  message: string
  model_name?: string | null
  model_version?: string | null
}

export type TimeRange = '24h' | '7d' | '30d' | 'all'

export type NavigateFn = (page: string) => void

export type AlertStatus = 'open' | 'acknowledged' | 'resolved' | 'false_positive'

export type AlertSummary = {
  id: number
  company_id: number
  factory_id: number
  factory_name: string
  prediction_id: number
  severity: 'critical' | 'warning'
  status: AlertStatus
  status_note: string | null
  prediction_label: string | null
  model_name: string
  risk_score: number
  risk_level: RiskLevel
  created_at: string
  updated_at: string | null
}

export type AlertEvent = {
  id: number
  from_status: AlertStatus | null
  to_status: AlertStatus
  note: string | null
  user_id: number | null
  username: string | null
  created_at: string
}

export type AlertDetail = AlertSummary & {
  prediction: Prediction
  events: AlertEvent[]
}

export type AlertCounts = Record<AlertStatus, number>

export type AlertFeedback = {
  alert_id: number
  prediction_id: number
  uploaded_dataset_id: number
  record_index: number | null
  model_name: string
  model_version: string | null
  prediction_label: string | null
  confidence_score: number | null
  verdict: 'true_positive' | 'false_positive'
  note: string | null
  decided_at: string | null
}

export type ConnectionStatus = 'Online' | 'Offline' | 'Inactive'

export type FactoryConnection = {
  id: number
  name: string
  factory_id: number
  is_active: boolean
  last_seen: string | null
  created_at: string | null
  status: ConnectionStatus
  data_type: string
  token_hint: string | null
  records_received: number
}

// Returned only when a connection is created or its token is replaced.
export type ConnectionToken = {
  id: number
  name: string
  factory_id: number
  data_type: string
  token_hint: string | null
  sensor_token: string
}

export type ConnectionDataType = {
  data_type: string
  required: string[]
  optional: string[]
}
