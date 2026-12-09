import { useEffect, useState } from 'react'
import type { Dispatch, SetStateAction } from 'react'

import { REFRESH_INTERVAL_MS } from '../constants'
import api from '../services/api'
import type { CompanyItem, CurrentUser, RoleItem, UserItem } from '../types'

type UsersPageProps = {
  users: UserItem[]
  setUsers: Dispatch<SetStateAction<UserItem[]>>
  companies: CompanyItem[]
  currentUser: CurrentUser | null
}

export default function UsersPage({
  users,
  setUsers,
  companies,
  currentUser,
}: UsersPageProps) {
  const [roles, setRoles] = useState<RoleItem[]>([])
  const [usersLoading, setUsersLoading] = useState(false)
  const [usersSaving, setUsersSaving] = useState(false)
  const [usersError, setUsersError] = useState('')
  const [usersMessage, setUsersMessage] = useState('')
  const [userSearch, setUserSearch] = useState('')
  const [userStatusFilter, setUserStatusFilter] = useState('All')
  const [userFormOpen, setUserFormOpen] = useState(false)
  const [editingUser, setEditingUser] = useState<UserItem | null>(null)
  const [userUsername, setUserUsername] = useState('')
  const [userEmail, setUserEmail] = useState('')
  const [userPassword, setUserPassword] = useState('')
  const [userRoleId, setUserRoleId] = useState('')
  const [userCompanyId, setUserCompanyId] = useState('')

  // Load users and roles while this page is open.
  useEffect(() => {
    const loadUsersAndRoles = async () => {
      setUsersLoading(true)
      setUsersError('')

      try {
        const [usersResponse, rolesResponse] = await Promise.all([
          api.get<UserItem[]>('/users/'),
          api.get<RoleItem[]>('/roles/'),
        ])

        setUsers(usersResponse.data)
        setRoles(rolesResponse.data)
      } catch (error: any) {
        console.error('Failed to load users and roles:', error)

        setUsersError(
          error.response?.data?.detail ||
            'Could not load users and roles. Please try again.'
        )
      } finally {
        setUsersLoading(false)
      }
    }

    loadUsersAndRoles()

    const interval = window.setInterval(loadUsersAndRoles, REFRESH_INTERVAL_MS)

    return () => window.clearInterval(interval)
  }, [setUsers])

    // Open form for creating a new user
  const openUserForm = () => {
    setEditingUser(null)
    setUserUsername('')
    setUserEmail('')
    setUserPassword('')
    setUserRoleId('')
    setUserCompanyId('')
    setUsersError('')
    setUsersMessage('')
    setUserFormOpen(true)
  }

  // Open form for editing an existing user
  const openUserEditForm = (user: UserItem) => {
    setEditingUser(user)
    setUserUsername(user.username)
    setUserEmail(user.email)
    setUserPassword('')
    setUserRoleId(String(user.role_id))
    setUserCompanyId(String(user.company_id))
    setUsersError('')
    setUsersMessage('')
    setUserFormOpen(true)
  }

  // Save a new user or update an existing user
  const handleSaveUser = async () => {
    const username = userUsername.trim()
    const email = userEmail.trim()
    const password = userPassword.trim()

    if (username.length < 3) {
      setUsersError('Username must contain at least 3 characters.')
      return
    }

    if (!email) {
      setUsersError('Please enter an email address.')
      return
    }

    if (!userRoleId) {
      setUsersError('Please select a role.')
      return
    }

    if (!editingUser && password.length < 8) {
      setUsersError('Password must contain at least 8 characters.')
      return
    }

    if (
      currentUser?.role_name === 'Super Admin' &&
      !userCompanyId
    ) {
      setUsersError('Please select a company.')
      return
    }

    setUsersSaving(true)
    setUsersError('')
    setUsersMessage('')

    try {
      if (editingUser) {
        const payload: {
          username: string
          email: string
          role_id: number
          password?: string
        } = {
          username,
          email,
          role_id: Number(userRoleId),
        }

        if (password) {
          if (password.length < 8) {
            setUsersError('Password must contain at least 8 characters.')
            setUsersSaving(false)
            return
          }

          payload.password = password
        }

        await api.put(`/users/${editingUser.id}`, payload)

        setUsersMessage('User updated successfully.')
      } else {
        await api.post('/users/register', {
          username,
          email,
          password,
          role_id: Number(userRoleId),
          company_id:
            currentUser?.role_name === 'Super Admin'
              ? Number(userCompanyId)
              : currentUser?.company_id,
        })

        setUsersMessage('User created successfully.')
      }

      setUserFormOpen(false)
      setEditingUser(null)

      setUserUsername('')
      setUserEmail('')
      setUserPassword('')
      setUserRoleId('')
      setUserCompanyId('')

      const response = await api.get<UserItem[]>('/users/')
      setUsers(response.data)
    } catch (error: any) {
      console.error('Failed to save user:', error)

      setUsersError(
        error.response?.data?.detail ||
          'Could not save user. Please try again.'
      )
    } finally {
      setUsersSaving(false)
    }
  }

  // Deactivate a user without deleting historical records
  const handleDeactivateUser = async (user: UserItem) => {
    const confirmed = window.confirm(
      `Are you sure you want to deactivate "${user.username}"?`
    )

    if (!confirmed) return

    setUsersError('')
    setUsersMessage('')

    try {
      await api.delete(`/users/${user.id}`)

      setUsersMessage('User deactivated successfully.')

      const response = await api.get<UserItem[]>('/users/')
      setUsers(response.data)
    } catch (error: any) {
      console.error('Failed to deactivate user:', error)

      setUsersError(
        error.response?.data?.detail ||
          'Could not deactivate user. Please try again.'
      )
    }
  }

  return (
    <section className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">
          Users & Roles
        </h1>

        <p className="mt-1 text-sm text-[#82909C]">
          Manage platform users and their access permissions.
        </p>
      </div>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
        <div className="rounded-lg border border-[#E5E9ED] bg-white p-5">
          <p className="text-sm text-[#82909C]">Total Users</p>
          <h2 className="mt-2 text-2xl font-semibold">
            {users.length}
          </h2>
        </div>

        <div className="rounded-lg border border-[#E5E9ED] bg-white p-5">
          <p className="text-sm text-[#82909C]">Active Users</p>
          <h2 className="mt-2 text-2xl font-semibold text-green-700">
            {users.filter((user) => user.is_active).length}
          </h2>
        </div>

        <div className="rounded-lg border border-[#E5E9ED] bg-white p-5">
          <p className="text-sm text-[#82909C]">Inactive Users</p>
          <h2 className="mt-2 text-2xl font-semibold text-red-600">
            {users.filter((user) => !user.is_active).length}
          </h2>
        </div>
      </div>

      {usersError && (
        <div className="rounded-md border border-red-200 bg-red-50 p-3 text-sm text-red-700">
          {usersError}
        </div>
      )}

      {usersMessage && (
        <div className="rounded-md border border-green-200 bg-green-50 p-3 text-sm text-green-700">
          {usersMessage}
        </div>
      )}

      <div className="flex flex-col justify-between gap-3 sm:flex-row">
        <input
          value={userSearch}
          onChange={(e) => setUserSearch(e.target.value)}
          placeholder="Search by username or email..."
          className="w-full rounded-md border border-[#DDE3E8] bg-white px-4 py-3 text-sm outline-none focus:border-[#45677D] sm:max-w-md"
        />

        <div className="flex gap-2">
          <select
            value={userStatusFilter}
            onChange={(e) => setUserStatusFilter(e.target.value)}
            className="rounded-md border border-[#DDE3E8] bg-white px-3 py-2 text-sm"
          >
            <option value="All">All Users</option>
            <option value="Active">Active</option>
            <option value="Inactive">Inactive</option>
          </select>

          {currentUser?.role_name === 'Admin' ||
          currentUser?.role_name === 'Super Admin' ? (
            <button
              onClick={openUserForm}
              className="rounded-md bg-[#24485F] px-4 py-2 text-sm font-medium text-white hover:bg-[#19394E]"
            >
              Add User
            </button>
          ) : null}
        </div>
      </div>

      <div className="overflow-hidden rounded-lg border border-[#E5E9ED] bg-white">
        {usersLoading ? (
          <p className="p-8 text-center text-sm text-[#82909C]">
            Loading users...
          </p>
        ) : users.filter((user) => {
            const matchesSearch =
              `${user.username} ${user.email}`
                .toLowerCase()
                .includes(userSearch.toLowerCase())

            const matchesStatus =
              userStatusFilter === 'All' ||
              (userStatusFilter === 'Active' && user.is_active) ||
              (userStatusFilter === 'Inactive' && !user.is_active)

            return matchesSearch && matchesStatus
          }).length === 0 ? (
          <p className="p-8 text-center text-sm text-[#82909C]">
            No users found.
          </p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left">
              <thead className="bg-[#F6F8F9]">
                <tr className="text-xs text-[#82909C]">
                  <th className="px-5 py-4 font-medium">Username</th>
                  <th className="px-5 py-4 font-medium">Email</th>
                  <th className="px-5 py-4 font-medium">Role</th>
                  <th className="px-5 py-4 font-medium">Company ID</th>
                  <th className="px-5 py-4 font-medium">Status</th>
                  {(currentUser?.role_name === 'Admin' ||
                    currentUser?.role_name === 'Super Admin') && (
                    <th className="px-5 py-4 font-medium">Actions</th>
                  )}
                </tr>
              </thead>

              <tbody>
                {users
                  .filter((user) => {
                    const matchesSearch =
                      `${user.username} ${user.email}`
                        .toLowerCase()
                        .includes(userSearch.toLowerCase())

                    const matchesStatus =
                      userStatusFilter === 'All' ||
                      (userStatusFilter === 'Active' && user.is_active) ||
                      (userStatusFilter === 'Inactive' && !user.is_active)

                    return matchesSearch && matchesStatus
                  })
                  .map((user) => {
                    const userRole = roles.find(
                      (role) => role.id === user.role_id
                    )

                    return (
                      <tr
                        key={user.id}
                        className="border-t border-[#E5E9ED] text-sm"
                      >
                        <td className="px-5 py-4 font-medium text-[#263746]">
                          {user.username}
                        </td>

                        <td className="px-5 py-4 text-[#53616E]">
                          {user.email}
                        </td>

                        <td className="px-5 py-4 text-[#53616E]">
                          {userRole?.name || 'Unknown Role'}
                        </td>

                        <td className="px-5 py-4 text-[#53616E]">
                          {user.company_id}
                        </td>

                        <td className="px-5 py-4">
                          <span
                            className={`rounded-full px-2.5 py-1 text-xs font-medium ${
                              user.is_active
                                ? 'bg-green-50 text-green-700'
                                : 'bg-red-50 text-red-700'
                            }`}
                          >
                            {user.is_active ? 'Active' : 'Inactive'}
                          </span>
                        </td>

                        {(currentUser?.role_name === 'Admin' ||
                          currentUser?.role_name === 'Super Admin') && (
                          <td className="px-5 py-4">
                            <div className="flex gap-3">
                              <button
                                onClick={() => openUserEditForm(user)}
                                disabled={!user.is_active}
                                className="font-medium text-[#45677D] hover:underline disabled:cursor-not-allowed disabled:opacity-40"
                              >
                                Edit
                              </button>

                              <button
                                onClick={() => handleDeactivateUser(user)}
                                disabled={
                                  !user.is_active ||
                                  user.id === currentUser?.id
                                }
                                className="font-medium text-red-600 hover:underline disabled:cursor-not-allowed disabled:opacity-40"
                              >
                                Deactivate
                              </button>
                            </div>
                          </td>
                        )}
                      </tr>
                    )
                  })}
              </tbody>
            </table>
          </div>
        )}
      </div>

      <div className="rounded-lg border border-[#E5E9ED] bg-white p-5">
        <h2 className="text-base font-semibold text-[#263746]">
          Available Roles
        </h2>

        <div className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {roles.map((role) => (
            <div
              key={role.id}
              className="rounded-md border border-[#E5E9ED] p-4"
            >
              <h3 className="font-medium text-[#263746]">
                {role.name}
              </h3>

              <p className="mt-1 text-xs text-[#82909C]">
                {role.description || 'No description available.'}
              </p>
            </div>
          ))}
        </div>
                   </div>

      {/* Add / Edit User Form */}
      {userFormOpen && (
        <div className="rounded-lg border border-[#E5E9ED] bg-white p-6">
          <div className="mb-5">
            <h2 className="text-lg font-semibold text-[#263746]">
              {editingUser ? 'Edit User' : 'Add New User'}
            </h2>

            <p className="mt-1 text-sm text-[#82909C]">
              {editingUser
                ? 'Update the user account information.'
                : 'Create a new platform user account.'}
            </p>
          </div>

          <form
            onSubmit={(e) => {
              e.preventDefault()
              void handleSaveUser()
            }}
            className="grid gap-4 sm:grid-cols-2"
          >
            <div>
              <label className="mb-2 block text-sm font-medium text-[#53616E]">
                Username
              </label>
              <input
                type="text"
                value={userUsername}
                onChange={(e) => setUserUsername(e.target.value)}
                minLength={3}
                maxLength={50}
                required
                className="w-full rounded-md border border-[#DDE3E8] px-3 py-2.5 text-sm outline-none focus:border-[#45677D]"
                placeholder="Enter username"
              />
            </div>

            <div>
              <label className="mb-2 block text-sm font-medium text-[#53616E]">
                Email
              </label>
              <input
                type="email"
                value={userEmail}
                onChange={(e) => setUserEmail(e.target.value)}
                required
                className="w-full rounded-md border border-[#DDE3E8] px-3 py-2.5 text-sm outline-none focus:border-[#45677D]"
                placeholder="user@example.com"
              />
            </div>

            <div>
              <label className="mb-2 block text-sm font-medium text-[#53616E]">
                {editingUser
                  ? 'New Password (optional)'
                  : 'Password'}
              </label>
              <input
                type="password"
                value={userPassword}
                onChange={(e) => setUserPassword(e.target.value)}
                minLength={8}
                required={!editingUser}
                className="w-full rounded-md border border-[#DDE3E8] px-3 py-2.5 text-sm outline-none focus:border-[#45677D]"
                placeholder={
                  editingUser
                    ? 'Leave blank to keep current password'
                    : 'At least 8 characters'
                }
              />
            </div>

            <div>
              <label className="mb-2 block text-sm font-medium text-[#53616E]">
                Role
              </label>
              <select
                value={userRoleId}
                onChange={(e) => setUserRoleId(e.target.value)}
                required
                className="w-full rounded-md border border-[#DDE3E8] bg-white px-3 py-2.5 text-sm outline-none focus:border-[#45677D]"
              >
                <option value="">Select a role</option>
                {roles
                  .filter(
                    (role) =>
                      currentUser?.role_name === 'Super Admin' ||
                      (role.name !== 'Admin' &&
                        role.name !== 'Super Admin')
                  )
                  .map((role) => (
                    <option key={role.id} value={role.id}>
                      {role.name}
                    </option>
                  ))}
              </select>
            </div>

            {!editingUser &&
              currentUser?.role_name === 'Super Admin' && (
                <div>
                  <label className="mb-2 block text-sm font-medium text-[#53616E]">
                    Company
                  </label>
                  <select
                    value={userCompanyId}
                    onChange={(e) =>
                      setUserCompanyId(e.target.value)
                    }
                    required
                    className="w-full rounded-md border border-[#DDE3E8] bg-white px-3 py-2.5 text-sm outline-none focus:border-[#45677D]"
                  >
                    <option value="">Select a company</option>
                    {companies.map((company) => (
                      <option key={company.id} value={company.id}>
                        {company.name}
                      </option>
                    ))}
                  </select>
                </div>
              )}

            <div className="flex items-end gap-3 sm:col-span-2">
              <button
                type="submit"
                disabled={usersSaving}
                className="rounded-md bg-[#24485F] px-5 py-2.5 text-sm font-medium text-white hover:bg-[#19394E] disabled:cursor-not-allowed disabled:opacity-50"
              >
                {usersSaving
                  ? 'Saving...'
                  : editingUser
                    ? 'Save Changes'
                    : 'Create User'}
              </button>

              <button
                type="button"
                onClick={() => {
                  setUserFormOpen(false)
                  setEditingUser(null)
                }}
                disabled={usersSaving}
                className="rounded-md border border-[#DDE3E8] px-5 py-2.5 text-sm font-medium text-[#53616E] hover:bg-[#F6F8F9]"
              >
                Cancel
              </button>
            </div>
          </form>
        </div>
      )}
    </section>
  )
}
