import { useEffect, useState } from 'react'
import type { Dispatch, SetStateAction } from 'react'
import { BrainCircuit } from 'lucide-react'

import { REFRESH_INTERVAL_MS } from '../constants'
import api from '../services/api'
import type { Prediction } from '../types'
import ExplanationChart from '../components/ExplanationChart'
import FactoryChip from '../components/FactoryChip'
import RiskBadge from '../components/RiskBadge'
import { threatClassStyles } from '../utils/risk'

type PredictionsPageProps = {
  predictions: Prediction[]
  setPredictions: Dispatch<SetStateAction<Prediction[]>>
}

export default function PredictionsPage({
  predictions,
  setPredictions,
}: PredictionsPageProps) {
  const [predictionsLoading, setPredictionsLoading] = useState(true)
  const [predictionsError, setPredictionsError] = useState('')
  const [selectedPrediction, setSelectedPrediction] = useState<Prediction | null>(null)

  // Load predictions while this page is open.
  useEffect(() => {
    const loadPredictions = async () => {
      setPredictionsLoading(true)
      setPredictionsError('')

      try {
        const response = await api.get<Prediction[]>('/predictions/')
        setPredictions(response.data)
      } catch (error) {
        console.error('Failed to load predictions:', error)
        setPredictionsError('Failed to load AI predictions. Please try again.')
      } finally {
        setPredictionsLoading(false)
      }
    }

    loadPredictions()

    const interval = window.setInterval(loadPredictions, REFRESH_INTERVAL_MS)

    return () => window.clearInterval(interval)
  }, [setPredictions])

  return (
    <section className="space-y-6">

      {/* Page Header */}
      <div>
        <div className="flex items-center gap-2">
          <BrainCircuit size={22} className="text-[#416F85]" />
          <h1 className="text-2xl font-semibold tracking-tight text-[#263746]">
            AI Predictions
          </h1>
        </div>

        <p className="mt-2 text-sm text-[#82909C]">
          Review recorded AI prediction results from your datasets.
        </p>
      </div>

      {/* Statistics */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">

        <div className="rounded-lg border border-[#E5E9ED] bg-white p-5">
          <p className="text-sm text-[#82909C]">Total Predictions</p>
          <p className="mt-2 text-2xl font-semibold text-[#263746]">
            {predictions.length.toLocaleString()}
          </p>
        </div>

        <div className="rounded-lg border border-[#E5E9ED] bg-white p-5">
          <p className="text-sm text-[#82909C]">Labeled Predictions</p>
          <p className="mt-2 text-2xl font-semibold text-[#263746]">
            {predictions.filter(
              (prediction) => prediction.prediction_label
            ).length.toLocaleString()}
          </p>
        </div>

        <div className="rounded-lg border border-[#E5E9ED] bg-white p-5">
          <p className="text-sm text-[#82909C]">Models Used</p>
          <p className="mt-2 text-2xl font-semibold text-[#263746]">
            {new Set(
              predictions.map((prediction) => prediction.model_name)
            ).size.toLocaleString()}
          </p>
        </div>

      </div>

      {/* Loading */}
      {predictionsLoading && (
        <div className="rounded-lg border border-[#E5E9ED] bg-white p-8 text-center">
          <p className="text-sm text-[#82909C]">
            Loading AI predictions...
          </p>
        </div>
      )}

      {/* Error */}
      {!predictionsLoading && predictionsError && (
        <div className="rounded-lg border border-red-200 bg-red-50 p-5">
          <p className="text-sm text-red-700">
            {predictionsError}
          </p>
        </div>
      )}

      {/* Predictions Table */}
      {!predictionsLoading && !predictionsError && (
        <div className="overflow-hidden rounded-lg border border-[#E5E9ED] bg-white">

          <div className="border-b border-[#E5E9ED] p-5">
            <h2 className="text-base font-semibold text-[#263746]">
              Prediction History
            </h2>
            <p className="mt-1 text-xs text-[#82909C]">
              Recorded prediction results from the backend.
            </p>
          </div>

          {predictions.length === 0 ? (
            <div className="p-10 text-center">
              <BrainCircuit
                size={32}
                className="mx-auto text-[#A0AAB3]"
              />
              <p className="mt-3 text-sm font-medium text-[#53616E]">
                No predictions available
              </p>
              <p className="mt-1 text-xs text-[#89949E]">
                Prediction results will appear here when they are recorded.
              </p>
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">

                <thead>
                  <tr className="border-b border-[#E5E9ED] bg-[#F8FAFB] text-xs text-[#82909C]">
                    <th className="px-5 py-3">Date</th>
                    <th className="px-5 py-3">Factory</th>
                    <th className="px-5 py-3">Model</th>
                    <th className="px-5 py-3">Prediction</th>
                    <th className="px-5 py-3">Confidence Score</th>
                    <th className="px-5 py-3">Risk</th>
                    <th className="px-5 py-3">Dataset ID</th>
                    <th className="px-5 py-3">Details</th>
                  </tr>
                </thead>

                <tbody>
                  {predictions.map((prediction) => (
                    <tr
                      key={prediction.id}
                      className="border-b border-[#F0F2F4] hover:bg-[#FAFBFC]"
                    >
                      <td className="whitespace-nowrap px-5 py-4 text-xs text-[#53616E]">
                        {new Date(prediction.created_at).toLocaleString()}
                      </td>

                      <td className="px-5 py-4">
                        <FactoryChip
                          name={prediction.factory_name}
                          id={prediction.factory_id}
                        />
                      </td>

                      <td className="px-5 py-4 text-xs font-medium text-[#263746]">
                        {prediction.model_name}
                        {prediction.model_version && (
                          <p className="mt-1 text-[#89949E]">
                            Version {prediction.model_version}
                          </p>
                        )}
                      </td>

                      <td className="px-5 py-4">
                        <span
                          className={`rounded-md px-2.5 py-1 text-xs font-medium ${
                            prediction.threat_class
                              ? threatClassStyles[prediction.threat_class]
                              : 'bg-[#EFF4F6] text-[#416F85]'
                          }`}
                        >
                          {prediction.prediction_label || 'Not specified'}
                        </span>
                      </td>

                      <td className="px-5 py-4 text-xs text-[#53616E]">
                        {prediction.confidence_score !== null
                          ? prediction.confidence_score
                          : 'Not available'}
                      </td>

                      <td className="px-5 py-4">
                        <RiskBadge
                          level={prediction.risk_level}
                          score={prediction.risk_score}
                        />
                      </td>

                      <td className="px-5 py-4 text-xs text-[#53616E]">
                        #{prediction.uploaded_dataset_id}
                      </td>

                      <td className="px-5 py-4">
                        <button
                          type="button"
                          onClick={() =>
                            setSelectedPrediction(prediction)
                          }
                          className="rounded-md border border-[#DCE2E7] px-3 py-1.5 text-xs font-medium text-[#416F85] hover:bg-[#F4F7F8]"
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
      )}

      {/* Selected Prediction Details */}
      {selectedPrediction && (
        <div className="rounded-lg border border-[#E5E9ED] bg-white p-5">

          <div className="mb-5 flex items-center justify-between">
            <div>
              <h2 className="text-base font-semibold text-[#263746]">
                Prediction Details
              </h2>
              <p className="mt-1 text-xs text-[#82909C]">
                Prediction ID: #{selectedPrediction.id}
              </p>
            </div>

            <button
              type="button"
              onClick={() => setSelectedPrediction(null)}
              className="rounded-md border border-[#DCE2E7] px-3 py-1.5 text-xs text-[#53616E] hover:bg-[#F5F7F8]"
            >
              Close
            </button>
          </div>

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">

            <div>
              <p className="text-xs text-[#82909C]">Factory</p>
              <p className="mt-1 text-sm text-[#263746]">
                {selectedPrediction.factory_name}
              </p>
            </div>

            <div>
              <p className="text-xs text-[#82909C]">Dataset ID</p>
              <p className="mt-1 text-sm text-[#263746]">
                {selectedPrediction.uploaded_dataset_id}
              </p>
            </div>

            <div>
              <p className="text-xs text-[#82909C]">Record Index</p>
              <p className="mt-1 text-sm text-[#263746]">
                {selectedPrediction.record_index ?? 'Not specified'}
              </p>
            </div>

            <div>
              <p className="text-xs text-[#82909C]">Model</p>
              <p className="mt-1 text-sm text-[#263746]">
                {selectedPrediction.model_name}
              </p>
            </div>

            <div>
              <p className="text-xs text-[#82909C]">Created At</p>
              <p className="mt-1 text-sm text-[#263746]">
                {new Date(selectedPrediction.created_at).toLocaleString()}
              </p>
            </div>

          </div>

          <div className="mt-6 space-y-4">

            <div>
              <div className="mb-2 flex flex-wrap items-center gap-2">
                <h3 className="text-sm font-semibold text-[#263746]">
                  Why the model decided this
                </h3>
                <FactoryChip
                  name={selectedPrediction.factory_name}
                  id={selectedPrediction.factory_id}
                />
              </div>

              {selectedPrediction.explanation ? (
                <ExplanationChart
                  explanation={selectedPrediction.explanation}
                  label={selectedPrediction.prediction_label}
                />
              ) : (
                <p className="rounded-md bg-[#F6F8F9] p-4 text-xs text-[#53616E]">
                  {selectedPrediction.shap_explanation
                    ? 'The model sent an explanation in a format the dashboard cannot draw. The raw data is below.'
                    : 'No explanation was provided for this prediction.'}
                </p>
              )}

              {selectedPrediction.shap_explanation && (
                <details className="mt-3">
                  <summary className="cursor-pointer text-xs font-medium text-[#416F85]">
                    Raw explanation data
                  </summary>
                  <pre className="mt-2 overflow-x-auto rounded-md bg-[#F6F8F9] p-4 text-xs text-[#53616E]">
                    {JSON.stringify(selectedPrediction.shap_explanation, null, 2)}
                  </pre>
                </details>
              )}
            </div>

            <div>
              <h3 className="mb-2 text-sm font-semibold text-[#263746]">
                Prediction Output
              </h3>
              <pre className="overflow-x-auto rounded-md bg-[#F6F8F9] p-4 text-xs text-[#53616E]">
                {selectedPrediction.prediction_output
                  ? JSON.stringify(selectedPrediction.prediction_output, null, 2)
                  : 'No prediction output available.'}
              </pre>
            </div>

          </div>
        </div>
      )}

              </section>
  )
}
