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
