import { useState } from 'react'
import { Bell } from 'lucide-react'

import type { Notification } from '../types'
import FactoryChip from './FactoryChip'

type NotificationsMenuProps = {
  notifications: Notification[]
  unreadCount: number
  onMarkAsRead: (notificationId: number) => void
  enabled: boolean
}

export default function NotificationsMenu({
  notifications,
  unreadCount,
  onMarkAsRead,
  enabled,
}: NotificationsMenuProps) {
  const [isNotificationsOpen, setIsNotificationsOpen] = useState(false)

  return (
    <div className="relative">
    <button
    onClick={() => setIsNotificationsOpen((previous) => !previous)}
    className="relative rounded-md border border-[#E5E9ED] p-2 text-[#687684] transition hover:bg-[#F4F6F8]"
    title="Notifications"
    >
    <Bell size={18} />

    {enabled && unreadCount > 0 && (
    <span className="absolute -right-1 -top-1 flex h-5 min-w-5 items-center justify-center rounded-full bg-[#C56B56] px-1 text-[10px] font-bold text-white">
    {unreadCount > 99 ? '99+' : unreadCount}
    </span>
    )}
    </button>

    {isNotificationsOpen && (
    <div className="absolute right-0 top-12 z-50 w-[340px] overflow-hidden rounded-lg border border-[#E5E9ED] bg-white shadow-xl sm:w-[400px]">
    <div className="flex items-center justify-between border-b border-[#E5E9ED] px-4 py-3">
    <div>
    <h3 className="text-sm font-semibold text-[#263746]">
    Notifications
    </h3>
    <p className="mt-0.5 text-xs text-[#89939D]">
    {unreadCount} unread notifications
    </p>
    </div>

    <button
    onClick={() => setIsNotificationsOpen(false)}
    className="rounded-md p-1 text-[#89939D] hover:bg-[#F4F6F8]"
    >
    <span className="text-lg">×</span>
    </button>
    </div>

    <div className="max-h-[400px] overflow-y-auto">
    {!enabled || notifications.length === 0 ? (
    <div className="px-4 py-10 text-center">
    <Bell className="mx-auto mb-2 text-[#AAB4BD]" size={25} />
    <p className="text-sm text-[#687684]">
      {enabled
        ? 'No notifications yet'
        : 'Notifications are turned off in Settings'}
    </p>
    </div>
    ) : (
    notifications.map((notification) => (
    <button
      key={notification.id}
      onClick={() => {
        if (!notification.is_read) {
          onMarkAsRead(notification.id)
        }
      }}
      className={`block w-full border-b border-[#EEF1F3] px-4 py-3 text-left transition hover:bg-[#F8FAFB] ${
        !notification.is_read ? 'bg-[#F4F8FA]' : 'bg-white'
      }`}
    >
      <div className="flex items-start gap-3">
        <span
          className={`mt-1.5 h-2 w-2 shrink-0 rounded-full ${
            !notification.is_read
              ? 'bg-[#C56B56]'
              : 'bg-[#C9D1D8]'
          }`}
        />

        <div className="min-w-0 flex-1">
          <div className="flex items-center justify-between gap-2">
            <p className="text-sm font-semibold text-[#263746]">
              {notification.title}
            </p>

            <span
              className={`shrink-0 rounded px-2 py-0.5 text-[10px] font-semibold ${
                notification.notification_type === 'critical'
                  ? 'bg-red-50 text-red-600'
                  : notification.notification_type === 'warning'
                    ? 'bg-amber-50 text-amber-600'
                    : 'bg-blue-50 text-blue-600'
              }`}
            >
              {notification.notification_type}
            </span>
          </div>

          {notification.factory_name && (
            <p className="mt-1.5">
              <FactoryChip
                name={notification.factory_name}
                id={notification.factory_id}
              />
            </p>
          )}

          <p className="mt-1 text-xs leading-5 text-[#687684]">
            {notification.message}
          </p>

          <p className="mt-2 text-[10px] text-[#9AA4AD]">
            {new Date(notification.created_at).toLocaleString()}
            {!notification.is_read && (
              <span className="ml-2 font-semibold text-[#398C70]">
                • Click to mark as read
              </span>
            )}
          </p>
        </div>
      </div>
    </button>
    ))
    )}
    </div>
    </div>
    )}
    </div>
  )
}
