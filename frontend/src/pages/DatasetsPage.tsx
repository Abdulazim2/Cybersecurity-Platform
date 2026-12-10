import { useState } from 'react'
import type { Dispatch, SetStateAction } from 'react'
import { Cable, ShieldCheck } from 'lucide-react'

import api from '../services/api'
import PrivacyPanel from '../components/PrivacyPanel'
import type { FactoryItem, UploadedDataset } from '../types'

type DatasetsPageProps = {
  factories: FactoryItem[]
  uploadedDatasets: UploadedDataset[]
  setUploadedDatasets: Dispatch<SetStateAction<UploadedDataset[]>>
  datasetsLoading: boolean
  datasetsError: string
  setDatasetsError: Dispatch<SetStateAction<string>>
  canLookupPseudonyms: boolean
}

export default function DatasetsPage({
  factories,
  uploadedDatasets,
  setUploadedDatasets,
  datasetsLoading,
  datasetsError,
  setDatasetsError,
  canLookupPseudonyms,
}: DatasetsPageProps) {
  const [datasetSearch, setDatasetSearch] = useState('')
  const [selectedDataset, setSelectedDataset] = useState<UploadedDataset | null>(null)
  const [datasetDetailsLoading, setDatasetDetailsLoading] = useState(false)
  const [selectedFactory, setSelectedFactory] = useState('')
  const [selectedDatasetType, setSelectedDatasetType] = useState('system_logs')
  const [selectedFile, setSelectedFile] = useState<File | null>(null)
  const [uploadingDataset, setUploadingDataset] = useState(false)
  const [uploadMessage, setUploadMessage] = useState('')
  const [uploadError, setUploadError] = useState('')

  return (
    <section className="space-y-6">

      <div>
        <h1 className="text-2xl font-semibold text-[#263746]">Datasets</h1>
        <p className="mt-1 text-sm text-[#82909C]">
          Upload, manage, and inspect industrial security datasets.
        </p>
      </div>

      <PrivacyPanel canLookup={canLookupPseudonyms} />

      <div className="rounded-lg border border-[#E5E9ED] bg-white p-5">
        <h2 className="mb-1 text-base font-semibold text-[#263746]">
          Upload New Dataset
        </h2>
        <p className="mb-5 text-xs text-[#82909C]">
          Supported formats: CSV and JSON. Maximum file size: 10 MB.
        </p>

        <form
          onSubmit={async (event) => {
            event.preventDefault()
            setUploadMessage('')
            setUploadError('')

            if (!selectedFactory || !selectedFile) {
              setUploadError('Please select a factory and a file.')
              return
            }

            const formData = new FormData()
            formData.append('factory_id', selectedFactory)
            formData.append('dataset_type', selectedDatasetType)
            formData.append('file', selectedFile)

            setUploadingDataset(true)

            try {
              await api.post('/data-upload/', formData)

              setUploadMessage('Dataset uploaded successfully!')
              setSelectedFile(null)

              const response = await api.get<UploadedDataset[]>('/data-upload/')
              setUploadedDatasets(response.data)
            } catch (error) {
              const message = (
                error as { response?: { data?: { detail?: string } } }
              ).response?.data?.detail

              setUploadError(message || 'Dataset upload failed.')
            } finally {
              setUploadingDataset(false)
            }
          }}
          className="grid grid-cols-1 gap-4 md:grid-cols-2"
        >

          <div>
            <label className="mb-2 block text-xs font-semibold text-[#53616E]">
              Factory
            </label>
            <select
              value={selectedFactory}
              onChange={(event) => setSelectedFactory(event.target.value)}
              required
              className="w-full rounded-md border border-[#DCE2E7] bg-white px-3 py-2.5 text-sm outline-none focus:border-[#315E79]"
            >
              <option value="">Select a factory</option>
              {factories.map((factory) => (
                <option key={factory.id} value={factory.id}>
                  {factory.name}
                </option>
              ))}
            </select>
            {factories.length === 0 && (
              <p className="mt-2 text-xs text-[#A06B35]">
                No factories available for your company.
              </p>
            )}
          </div>

          <div>
            <label className="mb-2 block text-xs font-semibold text-[#53616E]">
              Dataset Type
            </label>
            <select
              value={selectedDatasetType}
              onChange={(event) => setSelectedDatasetType(event.target.value)}
              className="w-full rounded-md border border-[#DCE2E7] bg-white px-3 py-2.5 text-sm outline-none focus:border-[#315E79]"
            >
              <option value="system_logs">System Logs</option>
              <option value="traffic_logs">Traffic Logs</option>
              <option value="iot_logs">IoT Behaviour Logs</option>
              <option value="authorization_logs">Authorization Logs</option>
            </select>
          </div>

          <div className="md:col-span-2">
            <label className="mb-2 block text-xs font-semibold text-[#53616E]">
              Dataset File
            </label>
            <input
              type="file"
              accept=".csv,.json"
              onChange={(event) => setSelectedFile(event.target.files?.[0] ?? null)}
              required
              className="w-full rounded-md border border-[#DCE2E7] bg-white px-3 py-2.5 text-sm text-[#53616E] file:mr-3 file:rounded file:border-0 file:bg-[#EAF0F4] file:px-3 file:py-1.5 file:text-xs file:font-semibold file:text-[#315E79]"
            />
            {selectedFile && (
              <p className="mt-2 text-xs text-[#53616E]">
                Selected: {selectedFile.name}
              </p>
            )}
          </div>

          {uploadMessage && (
            <p className="md:col-span-2 rounded-md bg-[#EAF5EF] p-3 text-sm text-[#438264]">
              {uploadMessage}
            </p>
          )}

          {uploadError && (
            <p className="md:col-span-2 rounded-md bg-[#FCEEEE] p-3 text-sm text-[#B44B4B]">
              {uploadError}
            </p>
          )}

          <div className="md:col-span-2">
            <button
              type="submit"
              disabled={uploadingDataset || factories.length === 0 || !selectedFile}
              className="rounded-md bg-[#24485F] px-5 py-2.5 text-sm font-medium text-white transition hover:bg-[#19394E] disabled:cursor-not-allowed disabled:opacity-50"
            >
              {uploadingDataset ? 'Uploading...' : 'Upload Dataset'}
            </button>
          </div>

        </form>
      </div>

      <div className="rounded-lg border border-[#E5E9ED] bg-white p-5">
        <div className="mb-5 flex flex-col justify-between gap-3 sm:flex-row sm:items-center">
          <div>
            <h2 className="text-base font-semibold text-[#263746]">
              Uploaded Datasets
            </h2>
            <p className="mt-1 text-xs text-[#82909C]">
              Datasets uploaded by your company.
            </p>
          </div>

          <input
            type="text"
            value={datasetSearch}
            onChange={(event) => setDatasetSearch(event.target.value)}
            placeholder="Search datasets..."
            className="w-full rounded-md border border-[#DCE2E7] px-3 py-2 text-sm outline-none focus:border-[#315E79] sm:w-64"
          />
        </div>

        {datasetsLoading ? (
          <p className="py-10 text-center text-sm text-[#89949E]">
            Loading datasets...
          </p>
        ) : datasetsError ? (
          <p className="rounded-md bg-[#FCEEEE] p-4 text-sm text-[#B44B4B]">
            {datasetsError}
          </p>
        ) : uploadedDatasets.filter((dataset) => {
          const search = datasetSearch.toLowerCase()
          const factoryName = factories.find(
            (factory) => factory.id === dataset.factory_id
          )?.name || ''

          return (
            dataset.filename.toLowerCase().includes(search) ||
            dataset.dataset_type.toLowerCase().includes(search) ||
            factoryName.toLowerCase().includes(search)
          )
        }).length === 0 ? (
          <p className="py-10 text-center text-sm text-[#89949E]">
            {uploadedDatasets.length === 0
              ? 'No datasets uploaded yet.'
              : 'No datasets match your search.'}
          </p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-[#E5E9ED] text-[#82909C]">
                  <th className="pb-3 pr-4">FILE NAME</th>
                  <th className="pb-3 pr-4">TYPE</th>
                  <th className="pb-3 pr-4">FACTORY</th>
                  <th className="pb-3 pr-4">RECORDS</th>
                  <th className="pb-3 pr-4">UPLOAD DATE</th>
                  <th className="pb-3">ACTION</th>
                </tr>
              </thead>

              <tbody>
                {uploadedDatasets
                  .filter((dataset) => {
                    const search = datasetSearch.toLowerCase()
                    const factoryName = factories.find(
                      (factory) => factory.id === dataset.factory_id
                    )?.name || ''

                    return (
                      dataset.filename.toLowerCase().includes(search) ||
                      dataset.dataset_type.toLowerCase().includes(search) ||
                      factoryName.toLowerCase().includes(search)
                    )
                  })
                  .map((dataset) => (
                    <tr
                      key={dataset.dataset_id}
                      className="border-b border-[#F0F2F4] last:border-0"
                    >
                      <td className="py-4 pr-4 font-medium text-[#52616D]">
                        {dataset.filename}
                        {dataset.source === 'live' && (
                          <span
                            className="ml-2 inline-flex items-center gap-1 rounded bg-sky-500/10 px-1.5 py-0.5 align-middle text-[10px] font-semibold text-sky-700"
                            title="Sent live by a factory connection (one dataset per connection per hour)"
                          >
                            <Cable size={11} /> Live
                          </span>
                        )}
                        {dataset.pseudonymized && (
                          <span
                            className="ml-2 inline-flex items-center gap-1 rounded bg-emerald-500/10 px-1.5 py-0.5 align-middle text-[10px] font-semibold text-emerald-700"
                            title="IP addresses and usernames were replaced by tokens on upload"
                          >
                            <ShieldCheck size={11} /> Pseudonymized
                          </span>
                        )}
                      </td>

                      <td className="py-4 pr-4 text-[#778590]">
                        {dataset.dataset_type.replaceAll('_', ' ')}
                      </td>

                      <td className="py-4 pr-4 text-[#778590]">
                        {factories.find(
                          (factory) => factory.id === dataset.factory_id
                        )?.name || `Factory #${dataset.factory_id}`}
                      </td>

                      <td className="py-4 pr-4 text-[#778590]">
                        {dataset.records_count.toLocaleString()}
                      </td>

                      <td className="py-4 pr-4 text-[#778590]">
                        {new Date(dataset.created_at).toLocaleDateString()}
                      </td>

                      <td className="py-4">
                        <button
                          type="button"
                          disabled={datasetDetailsLoading}
                          onClick={async () => {
                            setDatasetDetailsLoading(true)
                            setSelectedDataset(null)

                            try {
                              const response = await api.get(
                                `/data-upload/${dataset.dataset_id}`
                              )
                              setSelectedDataset(response.data)
                            } catch (error) {
                              const message = (
                                error as { response?: { data?: { detail?: string } } }
                              ).response?.data?.detail

                              setDatasetsError(
                                message || 'Could not load dataset details.'
                              )
                            } finally {
                              setDatasetDetailsLoading(false)
                            }
                          }}
                          className="rounded-md border border-[#DCE2E7] px-3 py-1.5 text-xs font-medium text-[#315E79] hover:bg-[#EAF0F4] disabled:opacity-50"
                        >
                          View Details
                        </button>
                      </td>
                    </tr>
                  ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {datasetDetailsLoading && (
        <p className="text-center text-sm text-[#82909C]">
          Loading dataset details...
        </p>
      )}

      {selectedDataset && (
        <div className="rounded-lg border border-[#E5E9ED] bg-white p-5">
          <div className="mb-4 flex items-center justify-between">
            <div>
              <h2 className="text-base font-semibold text-[#263746]">
                Dataset Details
              </h2>
              <p className="mt-1 text-xs text-[#82909C]">
                {selectedDataset.filename}
              </p>
            </div>

            <button
              type="button"
              onClick={() => setSelectedDataset(null)}
              className="rounded-md border border-[#DCE2E7] px-3 py-1.5 text-xs text-[#53616E] hover:bg-[#F5F7F8]"
            >
              Close
            </button>
          </div>

          <p className="mb-4 text-xs text-[#778590]">
            Records: {selectedDataset.records_count.toLocaleString()}
            {selectedDataset.pseudonymized && ' · Identifiers pseudonymized'}
          </p>

          {selectedDataset.columns && selectedDataset.records && (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-[#E5E9ED] text-[#82909C]">
                    {selectedDataset.columns.map((column) => (
                      <th key={column} className="pb-3 pr-4">
                        {column}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {selectedDataset.records.slice(0, 20).map((record, index) => (
                    <tr key={index} className="border-b border-[#F0F2F4]">
                      {selectedDataset.columns!.map((column) => (
                        <td key={column} className="py-3 pr-4 text-[#53616E]">
                          {String(record[column] ?? '—')}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>

              {selectedDataset.records.length > 20 && (
                <p className="mt-3 text-xs text-[#89949E]">
                  Showing the first 20 records.
                </p>
              )}
            </div>
          )}
        </div>
      )}

               </section>
  )
}
