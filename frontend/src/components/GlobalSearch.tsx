import { useState } from 'react'
import { Search } from 'lucide-react'

import type {
  FactoryItem,
  NavigateFn,
  NetworkEvent,
  Prediction,
  UploadedDataset,
  UserItem,
} from '../types'

type GlobalSearchProps = {
  users: UserItem[]
  factories: FactoryItem[]
  uploadedDatasets: UploadedDataset[]
  networkEvents: NetworkEvent[]
  predictions: Prediction[]
  globalSearchLoading: boolean
  onClose: () => void
  onNavigate: NavigateFn
}

// Mounted only while open, so the query resets every time it opens.
export default function GlobalSearch({
  users,
  factories,
  uploadedDatasets,
  networkEvents,
  predictions,
  globalSearchLoading,
  onClose,
  onNavigate,
}: GlobalSearchProps) {
  const [globalSearchQuery, setGlobalSearchQuery] = useState('')

  const searchTerm = globalSearchQuery.trim().toLowerCase()

  const globalSearchResults = searchTerm
    ? [
        ...users
          .filter((item) =>
            `${item.username} ${item.email}`.toLowerCase().includes(searchTerm)
          )
          .map((item) => ({
            id: `user-${item.id}`,
            category: 'User',
            title: item.username,
            subtitle: item.email,
            page: 'Users & Roles',
          })),

        ...factories
          .filter((item) =>
            `${item.name} ${item.location || ''}`.toLowerCase().includes(searchTerm)
          )
          .map((item) => ({
            id: `factory-${item.id}`,
            category: 'Factory',
            title: item.name,
            subtitle: item.location || 'Factory',
            page: 'Factories',
          })),

        ...uploadedDatasets
          .filter((item) =>
            `${item.filename} ${item.dataset_type} ${item.factory_name}`.toLowerCase().includes(searchTerm)
          )
          .map((item) => ({
            id: `dataset-${item.dataset_id}`,
            category: 'Dataset',
            title: item.filename,
            subtitle: `${item.factory_name} · ${item.dataset_type} · ${item.records_count} records`,
            page: 'Datasets',
          })),

        ...networkEvents
          .filter((item) =>
            `${item.source_ip} ${item.destination_ip} ${item.protocol} ${item.factory_name}`
              .toLowerCase()
              .includes(searchTerm)
          )
          .map((item) => ({
            id: `event-${item.id}`,
            category: 'Network Event',
            title: `${item.source_ip} → ${item.destination_ip}`,
            subtitle: `${item.factory_name} · ${item.protocol} · Event #${item.id}`,
            page: 'Network Monitoring',
          })),

        ...predictions
          .filter((item) =>
            `${item.model_name} ${item.prediction_label || ''} ${item.factory_name}`
              .toLowerCase()
              .includes(searchTerm)
          )
          .map((item) => ({
            id: `prediction-${item.id}`,
            category: 'AI Prediction',
            title: item.model_name,
            subtitle: `${item.factory_name} · ${item.prediction_label || 'Unlabeled'} · Dataset #${item.uploaded_dataset_id}`,
            page: 'AI Predictions',
          })),
      ].slice(0, 15)
    : []

  return (
    <div
      className="fixed inset-0 z-[100] flex items-start justify-center bg-[#17232D]/45 px-4 pt-[12vh]"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget) {
          onClose()
        }
      }}
    >
      <section
        role="dialog"
        aria-modal="true"
        aria-label="Global search"
        className="w-full max-w-[620px] overflow-hidden rounded-xl border border-[#E5E9ED] bg-white shadow-2xl"
      >
        <div className="flex items-center gap-3 border-b border-[#E5E9ED] px-5 py-4">
          <Search size={19} className="text-[#89939D]" />

          <input
            autoFocus
            type="text"
            value={globalSearchQuery}
            onChange={(event) => setGlobalSearchQuery(event.target.value)}
            placeholder="Search users, factories, datasets, events..."
            className="min-w-0 flex-1 bg-transparent text-sm text-[#263746] outline-none placeholder:text-[#A0AAB3]"
          />

          <button
            type="button"
            onClick={() => onClose()}
            className="rounded border border-[#E5E9ED] px-2 py-1 text-[11px] text-[#89939D] hover:bg-[#F4F6F8]"
          >
            ESC
          </button>
        </div>

        <div className="max-h-[60vh] overflow-y-auto p-3">
          {!searchTerm && (
            <p className="px-3 py-8 text-center text-sm text-[#89939D]">
              Start typing to search across your workspace.
            </p>
          )}

          {searchTerm && globalSearchLoading && (
            <p className="px-3 py-5 text-center text-sm text-[#89939D]">
              Loading search data...
            </p>
          )}

          {searchTerm && globalSearchResults.length === 0 && !globalSearchLoading && (
            <p className="px-3 py-8 text-center text-sm text-[#89939D]">
              No matching results found.
            </p>
          )}

          {globalSearchResults.map((result) => (
            <button
              key={result.id}
              type="button"
              onClick={() => {
                onNavigate(result.page)
                onClose()
              }}
              className="flex w-full items-center justify-between gap-4 rounded-lg px-3 py-3 text-left transition hover:bg-[#F4F7F9]"
            >
              <div className="min-w-0">
                <p className="truncate text-sm font-medium text-[#263746]">
                  {result.title}
                </p>
                <p className="mt-1 truncate text-xs text-[#89939D]">
                  {result.subtitle}
                </p>
              </div>

              <span className="shrink-0 rounded bg-[#EFF4F6] px-2 py-1 text-[10px] font-medium text-[#416F85]">
                {result.category}
              </span>
            </button>
          ))}
        </div>

        <div className="border-t border-[#E5E9ED] px-5 py-3 text-[11px] text-[#89939D]">
          Search across available workspace data
        </div>
      </section>
    </div>
  )
}
