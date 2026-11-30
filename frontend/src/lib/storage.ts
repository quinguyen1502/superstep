import { ApiError } from '@/lib/api'

export const collectionsUrl = '/api/storage/collections'
export const collectionUrl = (id: string) => `${collectionsUrl}/${encodeURIComponent(id)}`
export const storagePath = (id: string) => `/storage/${encodeURIComponent(id)}`
export const fileUrl = (collectionId: string, fileId: string) => `${collectionUrl(collectionId)}/files/${encodeURIComponent(fileId)}`

export type StorageCollection = { id: string; name: string; team_id: string | null; can_write: boolean }
export type StorageDetail = StorageCollection & {
  usage: { files: number; bytes: number; file_limit: number; byte_limit: number; upload_byte_limit: number }
}
export type StorageFile = { id: string; name: string; content_type: string; size: number; created: number }
export type StoragePage<T> = { items: T[]; next_offset: number | null }
export type StorageCatalog = StoragePage<StorageCollection> & { can_create: boolean }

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
