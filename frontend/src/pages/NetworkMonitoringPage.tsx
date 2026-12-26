import { useState } from 'react'
import { Search } from 'lucide-react'

import FactoryChip from '../components/FactoryChip'
import type { NetworkEvent } from '../types'

type NetworkMonitoringPageProps = {
  networkEvents: NetworkEvent[]
  networkEventsLoading: boolean
}

export default function NetworkMonitoringPage({
  networkEvents,
  networkEventsLoading,
}: NetworkMonitoringPageProps) {
  const [networkSearch, setNetworkSearch] = useState('')
  const [protocolFilter, setProtocolFilter] = useState('All')
  const [selectedNetworkEvent, setSelectedNetworkEvent] = useState<NetworkEvent | null>(null)

  const filteredNetworkEvents = networkEvents.filter((event) => {
    const searchTerm = networkSearch.trim().toLowerCase()

    const matchesSearch =
      !searchTerm ||
      event.source_ip.toLowerCase().includes(searchTerm) ||
      event.destination_ip.toLowerCase().includes(searchTerm) ||
      event.protocol.toLowerCase().includes(searchTerm) ||
      event.factory_name.toLowerCase().includes(searchTerm)

    const matchesProtocol =
      protocolFilter === 'All' ||
      event.protocol.toUpperCase() === protocolFilter

    return matchesSearch && matchesProtocol
  })

  return (
    <section className="space-y-6">

      <div>
        <p className="text-xs font-medium text-[#82909C]">
          NETWORK SECURITY
        </p>
        <h1 className="mt-2 text-2xl font-semibold text-[#263746]">
          Network Monitoring
        </h1>
        <p className="mt-1 text-sm text-[#82909C]">
          Monitor and inspect recorded network traffic events.
        </p>
      </div>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">

        <div className="rounded-lg border border-[#E5E9ED] bg-white p-5">
          <p className="text-xs font-medium text-[#82909C]">
            Total Events
          </p>
          <p className="mt-2 text-2xl font-semibold text-[#263746]">
            {networkEvents.length}
          </p>
          <p className="mt-1 text-xs text-[#89949E]">
            Recorded network events
          </p>
        </div>

        <div className="rounded-lg border border-[#E5E9ED] bg-white p-5">
          <p className="text-xs font-medium text-[#82909C]">
            TCP Events
          </p>
          <p className="mt-2 text-2xl font-semibold text-[#315E79]">
            {networkEvents.filter((event) => event.protocol.toUpperCase() === 'TCP').length}
          </p>
          <p className="mt-1 text-xs text-[#89949E]">
            TCP protocol traffic
          </p>
        </div>

        <div className="rounded-lg border border-[#E5E9ED] bg-white p-5">
          <p className="text-xs font-medium text-[#82909C]">
            UDP Events
          </p>
          <p className="mt-2 text-2xl font-semibold text-[#438264]">
            {networkEvents.filter((event) => event.protocol.toUpperCase() === 'UDP').length}
          </p>
          <p className="mt-1 text-xs text-[#89949E]">
            UDP protocol traffic
          </p>
        </div>

      </div>

      <div className="rounded-lg border border-[#E5E9ED] bg-white p-5">

        <div className="mb-5 flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
          <div>
            <h2 className="text-base font-semibold text-[#263746]">
              Network Events
            </h2>
            <p className="mt-1 text-xs text-[#89949E]">
              Search, filter and inspect recorded events.
            </p>
          </div>

          <span className="text-xs text-[#82909C]">
            Showing {filteredNetworkEvents.length} of {networkEvents.length} events
          </span>
        </div>

        <div className="mb-5 flex flex-col gap-3 sm:flex-row">

          <div className="flex flex-1 items-center gap-2 rounded-md border border-[#DCE2E7] px-3 py-2.5">
            <Search size={16} className="text-[#89949E]" />
            <input
              type="text"
              value={networkSearch}
              onChange={(e) => setNetworkSearch(e.target.value)}
              placeholder="Search IP address or factory..."
              className="w-full bg-transparent text-sm text-[#263746] outline-none placeholder:text-[#A0AAB3]"
            />
          </div>

          <select
            value={protocolFilter}
            onChange={(e) => setProtocolFilter(e.target.value)}
            className="rounded-md border border-[#DCE2E7] bg-white px-3 py-2.5 text-sm text-[#52616D] outline-none"
          >
            <option value="All">All Protocols</option>
            <option value="TCP">TCP</option>
            <option value="UDP">UDP</option>
          </select>

        </div>

        {selectedNetworkEvent && (
          <div className="mb-5 rounded-lg border border-[#DCE2E7] bg-[#F8FAFB] p-5">

            <div className="mb-4 flex items-center justify-between">
              <div>
                <h3 className="text-sm font-semibold text-[#263746]">
                  Event Details
                </h3>
                <p className="mt-1 text-xs text-[#82909C]">
                  Event ID: {selectedNetworkEvent.id}
                </p>
              </div>

              <button
                type="button"
                onClick={() => setSelectedNetworkEvent(null)}
                className="rounded-md border border-[#DCE2E7] bg-white px-3 py-1.5 text-xs text-[#52616D] hover:bg-[#F0F3F5]"
              >
                Close
              </button>
            </div>

            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">

              <div>
                <p className="text-xs text-[#89949E]">Protocol</p>
                <p className="mt-1 text-sm font-semibold text-[#263746]">
                  {selectedNetworkEvent.protocol}
                </p>
              </div>

              <div>
                <p className="text-xs text-[#89949E]">Source IP</p>
                <p className="mt-1 text-sm font-semibold text-[#263746]">
                  {selectedNetworkEvent.source_ip}
                </p>
              </div>

              <div>
                <p className="text-xs text-[#89949E]">Destination IP</p>
                <p className="mt-1 text-sm font-semibold text-[#263746]">
                  {selectedNetworkEvent.destination_ip}
                </p>
              </div>

              <div>
                <p className="text-xs text-[#89949E]">Source Port</p>
                <p className="mt-1 text-sm font-semibold text-[#263746]">
                  {selectedNetworkEvent.source_port ?? '—'}
                </p>
              </div>

              <div>
                <p className="text-xs text-[#89949E]">Destination Port</p>
                <p className="mt-1 text-sm font-semibold text-[#263746]">
                  {selectedNetworkEvent.destination_port ?? '—'}
                </p>
              </div>

              <div>
                <p className="text-xs text-[#89949E]">Packet Count</p>
                <p className="mt-1 text-sm font-semibold text-[#263746]">
                  {selectedNetworkEvent.packet_count?.toLocaleString() ?? '—'}
                </p>
              </div>

              <div>
                <p className="text-xs text-[#89949E]">Bytes Transferred</p>
                <p className="mt-1 text-sm font-semibold text-[#263746]">
                  {selectedNetworkEvent.bytes_transferred?.toLocaleString() ?? '—'}
                </p>
              </div>

              <div>
                <p className="text-xs text-[#89949E]">Duration</p>
                <p className="mt-1 text-sm font-semibold text-[#263746]">
                  {selectedNetworkEvent.duration != null
                    ? `${selectedNetworkEvent.duration} seconds`
                    : '—'}
                </p>
              </div>

              <div>
                <p className="text-xs text-[#89949E]">Factory</p>
                <p className="mt-1 text-sm font-semibold text-[#263746]">
                  {selectedNetworkEvent.factory_name}
                </p>
              </div>

              <div className="sm:col-span-2 lg:col-span-3">
                <p className="text-xs text-[#89949E]">Event Time</p>
                <p className="mt-1 text-sm font-semibold text-[#263746]">
                  {(selectedNetworkEvent.event_time || selectedNetworkEvent.created_at)
                    ? new Date(selectedNetworkEvent.event_time || selectedNetworkEvent.created_at!).toLocaleString()
                    : '—'}
                </p>
              </div>

            </div>
          </div>
        )}

        <div className="overflow-x-auto">
          <table className="w-full min-w-[850px] text-left text-xs">

            <thead>
              <tr className="border-b border-[#E9EDF0] text-[10px] font-semibold tracking-wide text-[#89949E]">
                <th className="pb-3 pr-4">PROTOCOL</th>
                <th className="pb-3 pr-4">FACTORY</th>
                <th className="pb-3 pr-4">SOURCE IP</th>
                <th className="pb-3 pr-4">DESTINATION IP</th>
                <th className="pb-3 pr-4">PACKETS</th>
                <th className="pb-3 pr-4">BYTES</th>
                <th className="pb-3 pr-4">EVENT TIME</th>
                <th className="pb-3">ACTION</th>
              </tr>
            </thead>

            <tbody>
              {networkEventsLoading ? (
                <tr>
                  <td colSpan={8} className="py-10 text-center text-[#89949E]">
                    Loading network events...
                  </td>
                </tr>
              ) : filteredNetworkEvents.length === 0 ? (
                <tr>
                  <td colSpan={8} className="py-10 text-center text-[#89949E]">
                    {networkEvents.length === 0
                      ? 'No network events have been recorded yet.'
                      : 'No events match your search or filter.'}
                  </td>
                </tr>
              ) : (
                filteredNetworkEvents.map((event) => {
                  const eventDate = event.event_time || event.created_at

                  return (
                    <tr key={event.id} className="border-b border-[#F0F2F4] last:border-0">
                      <td className="py-4 pr-4">
                        <span className={`rounded px-2 py-1 text-[10px] font-semibold ${
                          event.protocol.toUpperCase() === 'TCP'
                            ? 'bg-[#EAF0F4] text-[#315E79]'
                            : event.protocol.toUpperCase() === 'UDP'
                              ? 'bg-[#EAF5EF] text-[#438264]'
                              : 'bg-[#F1F3F5] text-[#667482]'
                        }`}>
                          {event.protocol}
                        </span>
                      </td>

                      <td className="py-4 pr-4">
                        <FactoryChip name={event.factory_name} id={event.factory_id} />
                      </td>

                      <td className="py-4 pr-4 font-medium text-[#52616D]">
                        {event.source_ip}
                        <span className="block mt-1 text-[10px] text-[#A0AAB3]">
                          Port: {event.source_port ?? '—'}
                        </span>
                      </td>

                      <td className="py-4 pr-4 font-medium text-[#52616D]">
                        {event.destination_ip}
                        <span className="block mt-1 text-[10px] text-[#A0AAB3]">
                          Port: {event.destination_port ?? '—'}
                        </span>
                      </td>

                      <td className="py-4 pr-4 text-[#778590]">
                        {event.packet_count?.toLocaleString() ?? '—'}
                      </td>

                      <td className="py-4 pr-4 text-[#778590]">
                        {event.bytes_transferred?.toLocaleString() ?? '—'}
                      </td>

                      <td className="py-4 pr-4 text-[#778590]">
                        {eventDate ? new Date(eventDate).toLocaleString() : '—'}
                      </td>

                      <td className="py-4">
                        <button
                          type="button"
                          onClick={() => setSelectedNetworkEvent(event)}
                          className="rounded-md border border-[#DCE2E7] px-3 py-1.5 text-xs font-medium text-[#315E79] transition hover:bg-[#EAF0F4]"
                        >
                          Details
                        </button>
                      </td>
                    </tr>
                  )
                })
              )}
            </tbody>

          </table>
        </div>

      </div>

    </section>
  )
}
