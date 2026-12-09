import type { DashboardStatistics, NetworkEvent } from '../types'

// Download the dashboard summary and network events as a CSV file.
export function exportDashboardReport(
  dashboardStats: DashboardStatistics | null,
  networkEvents: NetworkEvent[]
) {
  const rows: unknown[][] = [
    ['Section', 'Metric', 'Value'],
    ['Dashboard', 'Total Datasets', dashboardStats?.total_datasets ?? 0],
    ['Dashboard', 'Total Records', dashboardStats?.total_records ?? 0],
    ['Dashboard', 'Network Events', dashboardStats?.total_network_events ?? 0],
    ['Dashboard', 'AI Predictions', dashboardStats?.total_predictions ?? 0],
    [],
    [
      'Network Events',
      'ID',
      'Factory ID',
      'Protocol',
      'Source IP',
      'Destination IP',
      'Event Time',
      'Created At',
      'Packets',
      'Bytes Transferred'
    ],
    ...networkEvents.map((event) => [
      'Network Event',
      event.id,
      event.factory_id,
      event.protocol,
      event.source_ip,
      event.destination_ip,
      event.event_time ?? '',
      event.created_at ?? '',
      event.packet_count ?? '',
      event.bytes_transferred ?? ''
    ])
  ]

  const csvCell = (value: unknown) =>
    `"${String(value ?? '').replace(/"/g, '""')}"`

  const csvContent =
    '\uFEFF' +
    rows.map((row) => row.map(csvCell).join(',')).join('\r\n')

  const blob = new Blob([csvContent], {
    type: 'text/csv;charset=utf-8;'
  })

  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')

  link.href = url
  link.download = `cybersecurity-dashboard-report-${new Date().toISOString().slice(0, 10)}.csv`

  document.body.appendChild(link)
  link.click()
  document.body.removeChild(link)
  URL.revokeObjectURL(url)
}
