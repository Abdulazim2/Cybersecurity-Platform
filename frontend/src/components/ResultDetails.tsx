import type { ReactNode } from 'react'

import type { Prediction } from '../types'
import { likelihood, nextSteps, resultMeaning } from '../utils/modelText'
import ExplanationChart from './ExplanationChart'

const Heading = ({ children }: { children: ReactNode }) => (
  <h3 className="mb-2 text-sm font-semibold text-[#263746]">{children}</h3>
)

// One model result in plain words; the raw data stays under "Technical
// details". Shared by the Alerts and AI Predictions pages.
export default function ResultDetails({ prediction }: { prediction: Prediction }) {
  const meaning = resultMeaning(prediction)
  const chance = likelihood(prediction)
  const steps = nextSteps(prediction)

  return (
    <div className="space-y-6">
      {(meaning || chance) && (
        <div>
          <Heading>What this means</Heading>
          {meaning && <p className="text-sm leading-6 text-[#53616E]">{meaning}</p>}
          {chance && (
            <p className="mt-1 text-sm text-[#53616E]">
              Model estimate: <span className="font-medium text-[#263746]">{chance.chance}</span>
              {chance.limit && ` (it raises an alert above ${chance.limit})`}
            </p>
          )}
        </div>
      )}

      <div>
        <Heading>Why the model decided this</Heading>
        {prediction.explanation ? (
          <ExplanationChart
            explanation={prediction.explanation}
            modelName={prediction.model_name}
            threatClass={prediction.threat_class}
          />
        ) : (
          <p className="rounded-md bg-[#F6F8F9] p-4 text-xs text-[#53616E]">
            {prediction.shap_explanation
              ? 'The model sent an explanation in a format the dashboard cannot draw. It is under Technical details.'
              : 'No reasons were saved with this result.'}
          </p>
        )}
      </div>

      {steps.length > 0 && (
        <div>
          <Heading>What to check next</Heading>
          <ol className="list-decimal space-y-1 pl-5 text-sm leading-6 text-[#53616E]">
            {steps.map((step) => <li key={step}>{step}</li>)}
          </ol>
        </div>
      )}

      <details>
        <summary className="cursor-pointer text-xs font-medium text-[#416F85]">
          Technical details
        </summary>
        <dl className="mt-3 grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-xs text-[#53616E]">
          <dt className="text-[#82909C]">Model</dt>
          <dd>{prediction.model_name}</dd>
          <dt className="text-[#82909C]">Version</dt>
          <dd className="break-all">{prediction.model_version || 'Not specified'}</dd>
          <dt className="text-[#82909C]">Label</dt>
          <dd>{prediction.prediction_label || 'Not specified'}</dd>
          <dt className="text-[#82909C]">Source</dt>
          <dd>
            Dataset #{prediction.uploaded_dataset_id}
            {prediction.record_index !== null && `, record ${prediction.record_index}`}
          </dd>
        </dl>
        <pre className="mt-3 max-h-80 overflow-auto rounded-md bg-[#F6F8F9] p-4 text-xs text-[#53616E]">
          {JSON.stringify(
            { output: prediction.prediction_output, explanation: prediction.shap_explanation },
            null,
            2,
          )}
        </pre>
      </details>
    </div>
  )
}
