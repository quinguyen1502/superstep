import { useEffect, useState } from 'react'
import { api, ApiError } from '@/lib/api'

export const collectionsUrl = '/api/storage/collections'
export const collectionUrl = (id: string) => `${collectionsUrl}/${encodeURIComponent(id)}`
export const collectionAccessUrl = (id: string) => `${collectionUrl(id)}/access`
export const collectionTokensUrl = (id: string) => `${collectionUrl(id)}/tokens`
export const collectionGrantUrl = (id: string, workflowId: string) =>
  `${collectionAccessUrl(id)}/grants/${encodeURIComponent(workflowId)}`
export const storagePath = (id: string) => `/storage/${encodeURIComponent(id)}`
export const fileUrl = (collectionId: string, fileId: string) =>
  `${collectionUrl(collectionId)}/files/${encodeURIComponent(fileId)}`

export type StorageCollection = { id: string; name: string; team_id: string | null; can_write: boolean }
export type StorageDetail = StorageCollection & {
  usage: { files: number; bytes: number; file_limit: number; byte_limit: number; upload_byte_limit: number }
}
export type StorageFile = { id: string; name: string; content_type: string; size: number; created: number }
export type StoragePage<T> = { items: T[]; next_offset: number | null }
export type StorageCatalog = StoragePage<StorageCollection> & { can_create: boolean }
export type StorageGrantPermission = 'read' | 'write' | 'read_write'
export type StorageNodeOperation = 'read_file' | 'write_file' | 'list_files'
export type StorageAgentOperation = 'list_files' | 'read_file' | 'write_file'
export const storageNodeOperations: readonly StorageNodeOperation[] = ['read_file', 'write_file', 'list_files']
export const storageAgentOperations: readonly StorageAgentOperation[] = ['list_files', 'read_file', 'write_file']
export const storageGrantPermissions: readonly StorageGrantPermission[] = ['read', 'write', 'read_write']

export type StorageGrant = {
  workflow_id: string; workflow_name: string | null; permission: StorageGrantPermission; created: number
}
export type StorageApiToken = {
  id: string; name: string; permission: StorageGrantPermission; allow_delete: boolean; prefix: string; created: number
}
export type StorageApiTokenCreated = StorageApiToken & { token: string }
export type StorageAccess = { grants: StorageGrant[]; workflows: { id: string; name: string | null }[] }
export type StorageGrantStatus = {
  granted: boolean; permission?: StorageGrantPermission | null; in_scope: boolean; can_manage: boolean
}
export type StorageFileSource = 'file' | 'input'
export type StorageFileBinding = {
  collection_id: string
  source: StorageFileSource
  file_id?: string
  field?: string
}

export function storagePermissionAllows(
  granted: StorageGrantPermission | null | undefined,
  required: StorageGrantPermission,
): boolean {
  if (!granted) return false
  if (required === 'read') return granted === 'read' || granted === 'read_write'
  if (required === 'write') return granted === 'write' || granted === 'read_write'
  return granted === 'read_write'
}

export function mergeStoragePermission(
  current: StorageGrantPermission | null | undefined,
  required: StorageGrantPermission,
): StorageGrantPermission {
  if (!current) return required
  if (current === required) return current
  return 'read_write'
}

let storageEnabledPromise: Promise<boolean> | undefined

export function useStorageEnabled(initial = false) {
  const [enabled, setEnabled] = useState(initial)
  useEffect(() => {
    let mounted = true
    storageEnabledPromise ??= api<{ storage_enabled?: boolean }>('/api/health')
      .then(data => !!data.storage_enabled)
      .catch(() => {
        storageEnabledPromise = undefined
        return false
      })
    void storageEnabledPromise.then(value => { if (mounted) setEnabled(value) })
    return () => { mounted = false }
  }, [])
  return enabled
}

export function storageAccessLost(error: unknown) {
  return error instanceof ApiError && (
    error.status === 401 || error.status === 403 || error.code === 'STORAGE_DISABLED' || error.code === 'STORAGE_COLLECTION_NOT_FOUND'
  )
}

export function fileSize(bytes: number, language: string) {
  const units = ['B', 'KiB', 'MiB', 'GiB']
  const index = Math.min(Math.floor(Math.log2(Math.max(bytes, 1)) / 10), units.length - 1)
  const amount = new Intl.NumberFormat(language, { maximumFractionDigits: 1 }).format(bytes / 1024 ** index)
  return `${amount} ${units[index]}`
}

export function saveBlobDownload(blob: Blob, filename: string) {
  const objectUrl = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = objectUrl
  link.download = filename
  link.click()
  setTimeout(() => URL.revokeObjectURL(objectUrl), 0)
}
