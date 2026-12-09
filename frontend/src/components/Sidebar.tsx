import { useState } from 'react'
import { ChevronDown, LogOut, Settings, ShieldCheck } from 'lucide-react'

import { navigation } from '../constants'
import type { CurrentUser, NavigateFn } from '../types'

type SidebarProps = {
  activePage: string
  currentUser: CurrentUser | null
  onNavigate: NavigateFn
  onSignOut: () => void
  mobileOpen: boolean
  onCloseMobile: () => void
}

export default function Sidebar({
  activePage,
  currentUser,
  onNavigate: navigateTo,
  onSignOut,
  mobileOpen,
  onCloseMobile,
}: SidebarProps) {
  const [isAccountMenuOpen, setIsAccountMenuOpen] = useState(false)

  // On small screens the sidebar is a drawer: close it after navigating.
  const onNavigate: NavigateFn = (page) => {
    navigateTo(page)
    onCloseMobile()
  }

  return (
    <>
    {mobileOpen && (
      <div
        className="fixed inset-0 z-30 bg-[#17232D]/45 lg:hidden"
        aria-hidden="true"
        onClick={onCloseMobile}
      />
    )}

    <aside
      id="app-sidebar"
      className={`fixed inset-y-0 left-0 z-40 w-[250px] flex-col border-r border-[#E5E9ED] bg-white lg:z-20 lg:flex ${
        mobileOpen ? 'flex' : 'hidden'
      }`}
    >

      <div className="flex h-[76px] items-center gap-3 border-b border-[#E9EDF0] px-6">
        <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-[#203D50] text-white">
          <ShieldCheck size={23} />
        </div>

        <div>
          <h1 className="text-sm font-bold tracking-wide">
            INDUSTRIAL
          </h1>
          <p className="text-[11px] tracking-[2px] text-[#75818D]">
            SECURITY PLATFORM
          </p>
        </div>
      </div>

      <div className="px-4 pt-7">
        <p className="mb-3 px-3 text-[10px] font-semibold tracking-[1.5px] text-[#98A2AC]">
          WORKSPACE
        </p>

        <nav className="space-y-1">
          {navigation.map((item) => {
            const Icon = item.icon
            const active = activePage === item.label

            return (
              <button
                key={item.label}
                onClick={() => onNavigate(item.label)}
                className={`flex w-full items-center gap-3 rounded-md px-3 py-3 text-left text-[13px] transition ${
                  active
                    ? 'bg-[#EAF0F4] font-semibold text-[#24485F]'
                    : 'text-[#667482] hover:bg-[#F4F6F8]'
                }`}
              >
                <Icon size={18} />
                {item.label}
              </button>
            )
          })}
        </nav>
      </div>

      <div className="mt-auto border-t border-[#E9EDF0] p-5">

        <button
          type="button"
          onClick={() => onNavigate('Settings')}
          className={`flex w-full items-center gap-3 rounded-md px-2 py-2 text-sm transition ${
            activePage === 'Settings'
              ? 'bg-[#EAF0F4] font-semibold text-[#24485F]'
              : 'text-[#667482] hover:bg-[#F4F6F8]'
          }`}
        >
          <Settings size={18} />
          Settings
        </button>

        <div className="relative mt-5">

    <button
    type="button"
    onClick={() => setIsAccountMenuOpen(!isAccountMenuOpen)}
    className="flex w-full items-center gap-3 rounded-md px-2 py-2 text-left transition hover:bg-[#F4F6F8]"
    >
    <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-[#E8EEF2] text-sm font-semibold text-[#315E79]">
    {(currentUser?.username || 'User').slice(0, 2).toUpperCase()}
    </div>

    <div className="min-w-0 flex-1">
    <p className="truncate text-xs font-semibold">
      {currentUser?.username || 'User'}
    </p>

    <p className="truncate text-[11px] text-[#8A959F]">
      {currentUser?.email || 'Account'}
    </p>

    <p className="truncate text-[11px] font-medium text-[#315E79]">
      {currentUser?.role_name || 'No Role'}
    </p>
    </div>

    <ChevronDown
    size={15}
    className={`shrink-0 text-[#89939D] transition-transform ${
      isAccountMenuOpen ? 'rotate-180' : ''
    }`}
    />
    </button>

    {isAccountMenuOpen && (
    <div className="absolute bottom-full left-0 z-50 mb-2 w-full rounded-lg border border-[#E1E6EA] bg-white p-3 shadow-lg">

    <p className="text-xs font-semibold text-[#263746]">
      Account Details
    </p>

    <div className="mt-3 space-y-2 text-xs">
      <div>
        <p className="text-[#89939D]">Username</p>
        <p className="font-medium text-[#263746]">
          {currentUser?.username}
        </p>
      </div>

      <div>
        <p className="text-[#89939D]">Email</p>
        <p className="break-all font-medium text-[#263746]">
          {currentUser?.email}
        </p>
      </div>

      <div>
        <p className="text-[#89939D]">Role</p>
        <p className="font-medium text-[#315E79]">
          {currentUser?.role_name || 'No Role'}
        </p>
      </div>
    </div>

    <button
      type="button"
      onClick={() => {
        onNavigate('My Profile')
        setIsAccountMenuOpen(false)
      }}
      className="flex w-full items-center gap-2 rounded-md px-2 py-2 text-sm text-[#52616D] transition hover:bg-[#F4F6F8]"
    >
      My Profile
    </button>
    <button
      type="button"
      onClick={() => {
        setIsAccountMenuOpen(false)
        onSignOut()
      }}
      className="mt-4 flex w-full items-center gap-2 border-t border-[#E9EDF0] pt-3 text-sm text-red-600 transition hover:text-red-700"
    >
      <LogOut size={16} />
      Sign Out
    </button>

    </div>
    )}

    </div>

      </div>
    </aside>
    </>
  )
}
