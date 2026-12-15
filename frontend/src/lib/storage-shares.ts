import type { StorageFile, StoragePage } from '@/lib/storage'

export const STORAGE_SHARE_PAGE = '/storage-view'
export const STORAGE_SHARE_API = '/api/public/v1/storage-view'
export const STORAGE_SHARE_HEADER = 'X-Storage-Share'
export const STORAGE_SHARE_PAGE_SIZE = 50

export const isStorageSharePage = (pathname: string) =>
  pathname.toLowerCase().replace(/\/+$/, '') === STORAGE_SHARE_PAGE

export function storageShareToken(hash: string): string {
  const token = hash.slice(1)
  return /^stsh_[A-Za-z0-9_-]{43}$/.test(token) ? token : ''
}

export function storageShareUrl(token: string): string {
  const url = new URL(STORAGE_SHARE_PAGE, location.origin)
  url.hash = token
  return url.href
}

export const collectionSharesUrl = (collectionId: string) =>
  `/api/storage/collections/${encodeURIComponent(collectionId)}/shares`

export function publicStorageOptions(token: string, signal?: AbortSignal) {
  return {
    headers: { [STORAGE_SHARE_HEADER]: token },
    signal,
    credentials: 'omit' as const,
    cache: 'no-store' as const,
    redirect: 'error' as const,
    referrerPolicy: 'no-referrer' as const,
  }
}

export type StorageShareScope = 'collection' | 'file'

export type StorageShareCreateInput = {
  name: string
  file_id: string | null
  expires_in_hours: number | null
}

export type StorageShare = {
  id: string
  name: string
  scope: StorageShareScope
  file_id: string | null
  file_name: string | null
  created: number
  updated: number
  expires_at: number | null
  expired: boolean
  available: boolean
}

export type StorageShareCreated = StorageShare & { token: string }

export type PublicStorageView = {
  name: string
  scope: StorageShareScope
  expires_at: number | null
  file: StorageFile | null
}

export type PublicStorageFiles = StoragePage<StorageFile>
