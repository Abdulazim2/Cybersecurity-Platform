import type { CurrentUser, NavigateFn } from '../types'

type ProfilePageProps = {
  currentUser: CurrentUser | null
  onNavigate: NavigateFn
}

export default function ProfilePage({ currentUser, onNavigate }: ProfilePageProps) {


  return (
    <section className="space-y-6">

      <div className="rounded-lg border border-[#E5E9ED] bg-white p-6">
        <div className="flex flex-col gap-5 sm:flex-row sm:items-center">
          <div className="flex h-20 w-20 items-center justify-center rounded-full bg-[#E8EEF2] text-2xl font-semibold text-[#315E79]">
            {(currentUser?.username || 'User').slice(0, 2).toUpperCase()}
          </div>

          <div className="flex-1">
            <h1 className="text-xl font-semibold text-[#263746]">
              {currentUser?.username || 'User'}
            </h1>

            <p className="mt-1 text-sm text-[#82909C]">
              {currentUser?.email || 'No email available'}
            </p>

            <span className="mt-3 inline-flex rounded-md bg-[#EAF0F4] px-3 py-1 text-xs font-semibold text-[#315E79]">
              {currentUser?.role_name || 'No Role'}
            </span>
          </div>

          <button
            type="button"
            onClick={() => onNavigate('Overview')}
            className="rounded-md bg-[#24485F] px-4 py-2 text-sm font-medium text-white transition hover:bg-[#19394E]"
          >
            Back to Overview
          </button>
        </div>
      </div>

      <div>
        <h2 className="mb-4 text-sm font-semibold text-[#263746]">
          Personal Information
        </h2>

        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">

          <div className="rounded-lg border border-[#E5E9ED] bg-white p-5">
            <p className="text-xs text-[#89949E]">Username</p>
            <p className="mt-2 text-sm font-semibold text-[#263746]">
              {currentUser?.username || 'Not available'}
            </p>
          </div>

          <div className="rounded-lg border border-[#E5E9ED] bg-white p-5">
            <p className="text-xs text-[#89949E]">Email Address</p>
            <p className="mt-2 break-all text-sm font-semibold text-[#263746]">
              {currentUser?.email || 'Not available'}
            </p>
          </div>

          <div className="rounded-lg border border-[#E5E9ED] bg-white p-5">
            <p className="text-xs text-[#89949E]">Company ID</p>
            <p className="mt-2 text-sm font-semibold text-[#263746]">
              {currentUser?.company_id ?? 'Not available'}
            </p>
          </div>

          <div className="rounded-lg border border-[#E5E9ED] bg-white p-5">
            <p className="text-xs text-[#89949E]">Account Status</p>
            <p className={`mt-2 text-sm font-semibold ${
              currentUser?.is_active
                ? 'text-[#438264]'
                : 'text-red-600'
            }`}>
              {currentUser?.is_active ? 'Active' : 'Inactive'}
            </p>
          </div>

          <div className="rounded-lg border border-[#E5E9ED] bg-white p-5 md:col-span-2">
            <p className="text-xs text-[#89949E]">Role</p>
            <p className="mt-2 text-sm font-semibold text-[#315E79]">
              {currentUser?.role_name || 'No Role'}
            </p>

            <p className="mt-2 text-sm text-[#82909C]">
              {currentUser?.role_description || 'No role description available'}
            </p>
          </div>

        </div>
      </div>

    </section>
  )
}
