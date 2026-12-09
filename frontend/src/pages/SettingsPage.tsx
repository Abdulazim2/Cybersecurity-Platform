import type { NavigateFn } from '../types'

export default function SettingsPage({ onNavigate }: { onNavigate: NavigateFn }) {


  return (
    <section className="mx-auto max-w-4xl space-y-6">
      <div>
        <p className="text-xs font-medium text-[#82909C]">PREFERENCES</p>
        <h1 className="mt-2 text-2xl font-semibold text-[#263746]">Settings</h1>
        <p className="mt-1 text-sm text-[#82909C]">
          Manage your platform preferences.
        </p>
      </div>

      <div className="rounded-lg border border-[#E5E9ED] bg-white p-6">
        <h2 className="text-base font-semibold text-[#263746]">Appearance</h2>
        <p className="mt-1 text-sm text-[#82909C]">
          Choose how the platform should look.
        </p>

        <select
          className="mt-4 w-full max-w-xs rounded-md border border-[#DCE2E7] bg-white px-3 py-2 text-sm text-[#263746]"
          defaultValue={localStorage.getItem('platform_theme') || 'light'}
          onChange={(e) => {
            localStorage.setItem('platform_theme', e.target.value)
            document.documentElement.classList.toggle('dark', e.target.value === 'dark')
          }}
        >
          <option value="light">Light Mode</option>
          <option value="dark">Dark Mode</option>
        </select>
      </div>

      <div className="rounded-lg border border-[#E5E9ED] bg-white p-6">
        <h2 className="text-base font-semibold text-[#263746]">Notifications</h2>
        <p className="mt-1 text-sm text-[#82909C]">
          Enable or disable platform notification preferences.
        </p>

        <label className="mt-5 flex items-center justify-between gap-4">
          <span className="text-sm font-medium text-[#52616D]">
            Enable Notifications
          </span>
          <input
            type="checkbox"
            defaultChecked={localStorage.getItem('platform_notifications') !== 'false'}
            onChange={(e) => {
              localStorage.setItem('platform_notifications', String(e.target.checked))
            }}
            className="h-4 w-4 accent-[#315E79]"
          />
        </label>
      </div>

      <button
        type="button"
        onClick={() => onNavigate('Overview')}
        className="rounded-md bg-[#24485F] px-4 py-2 text-sm font-medium text-white transition hover:bg-[#19394E]"
      >
        Back to Overview
      </button>
    </section>
  )
}
