import { useState } from 'react'
import type { Dispatch, SetStateAction } from 'react'

import api from '../services/api'
import type { CompanyItem, CurrentUser, FactoryItem } from '../types'
import FactoryComparisonPanel from '../components/FactoryComparisonPanel'

type FactoriesPageProps = {
  factories: FactoryItem[]
  setFactories: Dispatch<SetStateAction<FactoryItem[]>>
  companies: CompanyItem[]
  companiesError: string
  currentUser: CurrentUser | null
}

export default function FactoriesPage({
  factories,
  setFactories,
  companies,
  companiesError,
  currentUser,
}: FactoriesPageProps) {
  const [factorySearch, setFactorySearch] = useState('')
  const [factoryFormOpen, setFactoryFormOpen] = useState(false)
  const [editingFactory, setEditingFactory] = useState<FactoryItem | null>(null)
  const [factoryName, setFactoryName] = useState('')
  const [factoryLocation, setFactoryLocation] = useState('')
  const [factoryCompanyId, setFactoryCompanyId] = useState('')
  const [factoriesLoading, setFactoriesLoading] = useState(false)
  const [factorySaving, setFactorySaving] = useState(false)
  const [factoryError, setFactoryError] = useState('')
  const [factoryMessage, setFactoryMessage] = useState('')

  const visibleFactoryError = factoryError || companiesError

  // Refresh factories from backend
  const loadFactories = async () => {
    setFactoriesLoading(true)
    setFactoryError('')

    try {
      const response = await api.get<FactoryItem[]>('/factories/')
      setFactories(response.data)
    } catch (error) {
      console.error('Failed to load factories:', error)
      setFactoryError('Could not load factories. Please try again.')
    } finally {
      setFactoriesLoading(false)
    }
  }

  // Open form for creating a factory
  const openFactoryForm = () => {
    setEditingFactory(null)
    setFactoryName('')
    setFactoryLocation('')
    setFactoryCompanyId('')
    setFactoryError('')
    setFactoryMessage('')
    setFactoryFormOpen(true)
  }

  // Open form for editing a factory
  const openFactoryEditForm = (factory: FactoryItem) => {
    setEditingFactory(factory)
    setFactoryName(factory.name)
    setFactoryLocation(factory.location ?? '')
    setFactoryCompanyId(String(factory.company_id))
    setFactoryError('')
    setFactoryMessage('')
    setFactoryFormOpen(true)
  }

  // Save a new factory or update an existing one
  const handleSaveFactory = async () => {
    const trimmedName = factoryName.trim()

    if (trimmedName.length < 2) {
      setFactoryError('Factory name must contain at least 2 characters.')
      return
    }

    if (
      currentUser?.role_name === 'Super Admin' &&
      !editingFactory &&
      !factoryCompanyId
    ) {
      setFactoryError('Please select a company.')
      return
    }

    setFactorySaving(true)
    setFactoryError('')
    setFactoryMessage('')

    try {
      const payload = {
        name: trimmedName,
        location: factoryLocation.trim() || null,
      }

      if (editingFactory) {
        await api.put(`/factories/${editingFactory.id}`, payload)
        setFactoryMessage('Factory updated successfully.')
      } else {
        await api.post('/factories/', {
          ...payload,
          ...(currentUser?.role_name === 'Super Admin'
            ? { company_id: Number(factoryCompanyId) }
            : {}),
        })
        setFactoryMessage('Factory created successfully.')
      }

      setFactoryFormOpen(false)
      setEditingFactory(null)
      setFactoryName('')
      setFactoryLocation('')
      setFactoryCompanyId('')

      await loadFactories()
    } catch (error: any) {
      console.error('Failed to save factory:', error)
      setFactoryError(
        error.response?.data?.detail || 'Could not save factory. Please try again.'
      )
    } finally {
      setFactorySaving(false)
    }
  }

  // Soft-delete a factory
  const handleDeleteFactory = async (factory: FactoryItem) => {
    const confirmed = window.confirm(
      `Are you sure you want to deactivate "${factory.name}"?`
    )

    if (!confirmed) return

    setFactoryError('')
    setFactoryMessage('')

    try {
      await api.delete(`/factories/${factory.id}`)
      setFactoryMessage('Factory deactivated successfully.')
      await loadFactories()
    } catch (error: any) {
      console.error('Failed to deactivate factory:', error)
      setFactoryError(
        error.response?.data?.detail ||
          'Could not deactivate factory. Please try again.'
      )
    }
  }

  return (
    <section>
      <div className="mb-7 flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
        <div>
          <p className="text-xs font-medium text-[#82909C]">
            INFRASTRUCTURE MANAGEMENT
          </p>
          <h1 className="mt-2 text-2xl font-semibold tracking-tight">
            Factories
          </h1>
          <p className="mt-1 text-sm text-[#82909C]">
            View and manage registered factories.
          </p>
        </div>

        {(currentUser?.role_name === 'Admin' ||
          currentUser?.role_name === 'Super Admin') && (
          <button
            onClick={openFactoryForm}
            className="rounded-md bg-[#24485F] px-4 py-2.5 text-sm font-medium text-white hover:bg-[#19394E]"
          >
            + Add Factory
          </button>
        )}
      </div>

      <div className="mb-6 grid grid-cols-1 gap-4 sm:grid-cols-2">
        <div className="rounded-lg border border-[#E5E9ED] bg-white p-5">
          <p className="text-xs font-medium text-[#7C8995]">
            Active Factories
          </p>
          <p className="mt-3 text-3xl font-semibold">
            {factories.length}
          </p>
        </div>

        <div className="rounded-lg border border-[#E5E9ED] bg-white p-5">
          <p className="text-xs font-medium text-[#7C8995]">
            Your Role
          </p>
          <p className="mt-3 text-lg font-semibold">
            {currentUser?.role_name || 'Unknown'}
          </p>
        </div>
      </div>

      <FactoryComparisonPanel />

      {factoryMessage && (
        <div className="mb-4 rounded-md border border-green-200 bg-green-50 p-3 text-sm text-green-700">
          {factoryMessage}
        </div>
      )}

      {visibleFactoryError && (
        <div className="mb-4 rounded-md border border-red-200 bg-red-50 p-3 text-sm text-red-700">
          {visibleFactoryError}
        </div>
      )}

      {factoryFormOpen && (
        <div className="mb-6 rounded-lg border border-[#E5E9ED] bg-white p-5">
          <h2 className="mb-5 text-lg font-semibold text-[#263746]">
            {editingFactory ? 'Edit Factory' : 'Add New Factory'}
          </h2>

          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            <div>
              <label className="mb-2 block text-sm font-medium text-[#53616E]">
                Factory Name
              </label>
              <input
                value={factoryName}
                onChange={(e) => setFactoryName(e.target.value)}
                placeholder="Enter factory name"
                className="w-full rounded-md border border-[#DDE3E8] px-3 py-2.5 text-sm outline-none focus:border-[#45677D]"
              />
            </div>

            <div>
              <label className="mb-2 block text-sm font-medium text-[#53616E]">
                Location
              </label>
              <input
                value={factoryLocation}
                onChange={(e) => setFactoryLocation(e.target.value)}
                placeholder="Enter factory location"
                className="w-full rounded-md border border-[#DDE3E8] px-3 py-2.5 text-sm outline-none focus:border-[#45677D]"
              />
            </div>

            {currentUser?.role_name === 'Super Admin' &&
              !editingFactory && (
                <div className="md:col-span-2">
                  <label className="mb-2 block text-sm font-medium text-[#53616E]">
                    Company
                  </label>
                  <select
                    value={factoryCompanyId}
                    onChange={(e) =>
                      setFactoryCompanyId(e.target.value)
                    }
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
          </div>

          <div className="mt-5 flex gap-2">
            <button
              onClick={handleSaveFactory}
              disabled={factorySaving}
              className="rounded-md bg-[#24485F] px-4 py-2.5 text-sm font-medium text-white hover:bg-[#19394E] disabled:opacity-50"
            >
              {factorySaving
                ? 'Saving...'
                : editingFactory
                  ? 'Save Changes'
                  : 'Create Factory'}
            </button>

            <button
              onClick={() => {
                setFactoryFormOpen(false)
                setEditingFactory(null)
                setFactoryError('')
              }}
              className="rounded-md border border-[#DDE3E8] px-4 py-2.5 text-sm font-medium text-[#53616E] hover:bg-[#F6F8F9]"
            >
              Cancel
            </button>
          </div>
        </div>
      )}

      <div className="mb-4">
        <input
          value={factorySearch}
          onChange={(e) => setFactorySearch(e.target.value)}
          placeholder="Search factories by name or location..."
          className="w-full rounded-md border border-[#DDE3E8] bg-white px-4 py-3 text-sm outline-none focus:border-[#45677D]"
        />
      </div>

      <div className="overflow-hidden rounded-lg border border-[#E5E9ED] bg-white">
        {factoriesLoading ? (
          <p className="p-8 text-center text-sm text-[#82909C]">
            Loading factories...
          </p>
        ) : factories.filter((factory) =>
            `${factory.name} ${factory.location || ''}`
              .toLowerCase()
              .includes(factorySearch.toLowerCase())
          ).length === 0 ? (
          <p className="p-8 text-center text-sm text-[#82909C]">
            No factories found.
          </p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left">
              <thead className="bg-[#F6F8F9]">
                <tr className="text-xs text-[#82909C]">
                  <th className="px-5 py-4 font-medium">Factory</th>
                  <th className="px-5 py-4 font-medium">Location</th>
                  <th className="px-5 py-4 font-medium">Company ID</th>
                  {(currentUser?.role_name === 'Admin' ||
                    currentUser?.role_name === 'Super Admin') && (
                    <th className="px-5 py-4 font-medium">Actions</th>
                  )}
                </tr>
              </thead>

              <tbody>
                {factories
                  .filter((factory) =>
                    `${factory.name} ${factory.location || ''}`
                      .toLowerCase()
                      .includes(factorySearch.toLowerCase())
                  )
                  .map((factory) => (
                    <tr
                      key={factory.id}
                      className="border-t border-[#E5E9ED] text-sm"
                    >
                      <td className="px-5 py-4 font-medium text-[#263746]">
                        {factory.name}
                      </td>
                      <td className="px-5 py-4 text-[#53616E]">
                        {factory.location || 'Not specified'}
                      </td>
                      <td className="px-5 py-4 text-[#53616E]">
                        {factory.company_id}
                      </td>

                      {(currentUser?.role_name === 'Admin' ||
                        currentUser?.role_name === 'Super Admin') && (
                        <td className="px-5 py-4">
                          <div className="flex gap-3">
                            <button
                              onClick={() =>
                                openFactoryEditForm(factory)
                              }
                              className="font-medium text-[#45677D] hover:underline"
                            >
                              Edit
                            </button>
                            <button
                              onClick={() =>
                                handleDeleteFactory(factory)
                              }
                              className="font-medium text-red-600 hover:underline"
                            >
                              Deactivate
                            </button>
                          </div>
                        </td>
                      )}
                    </tr>
                  ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
               </section>
  )
}
