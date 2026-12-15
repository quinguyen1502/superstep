import type { components } from './schema.js'
import type { RequestOptions } from './client.js'
import { APIConnectionError, ConfigError } from './errors.js'
import { checkAbort, unwrap } from './transport.js'

type Schemas = components['schemas']

export type StorageFile = Schemas['StoragePublicFile']
export type StorageFileList = Schemas['StoragePublicFileList']
export type StorageDeleteResult = Schemas['StoragePublicDeleted']

export interface StorageClientOptions {
  baseUrl: string
  collectionId: string
  /** A Storage API token (`sttok_...`) scoped to this collection. */
  token: string
  fetch?: typeof fetch
}

export interface StorageListOptions extends RequestOptions {
  q?: string
  limit?: number
  offset?: number
}

export interface StorageUploadOptions extends RequestOptions {
  contentType?: string
  /** Reuse this key when retrying a failed upload without duplicating files. */
  idempotencyKey?: string
}

const RETRY_STATUS = new Set([502, 503, 504])

async function newIdempotencyKey(): Promise<string> {
  if (globalThis.crypto?.randomUUID) return globalThis.crypto.randomUUID()
  try {
    const module = 'node:crypto'
    return (await import(module)).randomUUID()
  } catch {
    throw new ConfigError(
      'Idempotency key generation requires Web Crypto or Node crypto. Pass idempotencyKey for this runtime.',
      { code: 'CONFIG_MISSING' },
    )
  }
}

function filesUrl(baseUrl: string, collectionId: string): string {
  let base: URL
  try { base = new URL(baseUrl) } catch { throw new ConfigError('Invalid Storage baseUrl', { code: 'CONFIG_INVALID' }) }
  if (!['https:', 'http:'].includes(base.protocol) || !base.hostname || base.username || base.password || base.search || base.hash) {
    throw new ConfigError('Storage baseUrl must be an HTTP(S) URL without credentials, query or fragment', { code: 'CONFIG_INVALID' })
  }
  if (!/^[A-Za-z0-9_-]{1,100}$/.test(collectionId)) throw new ConfigError('Invalid collectionId', { code: 'CONFIG_INVALID' })
  return `${base.origin}${base.pathname.replace(/\/+$/, '')}/api/v1/storage/collections/${collectionId}/files`
}

function fileItemUrl(baseFilesUrl: string, fileId: string): string {
  if (!/^[A-Za-z0-9_-]{1,100}$/.test(fileId)) throw new ConfigError('Invalid fileId', { code: 'CONFIG_INVALID' })
  return `${baseFilesUrl}/${encodeURIComponent(fileId)}`
}

async function toBytes(content: Uint8Array | ArrayBuffer | Blob | string): Promise<Uint8Array> {
  if (typeof content === 'string') return new TextEncoder().encode(content)
  if (content instanceof Uint8Array) return content
  if (content instanceof ArrayBuffer) return new Uint8Array(content)
  return new Uint8Array(await content.arrayBuffer())
}

/** A client for one Storage API v1 collection token. */
export class StorageClient {
  private readonly url: string
  private readonly fetchImpl: typeof fetch
  readonly #token: string

  constructor(options: StorageClientOptions) {
    if (!options.token) throw new ConfigError('Storage clients require an API token', { code: 'CONFIG_MISSING' })
    this.url = filesUrl(options.baseUrl, options.collectionId)
    this.#token = options.token
    const fetchImpl = (options.fetch ?? globalThis.fetch)?.bind(globalThis)
    if (!fetchImpl) throw new ConfigError('No fetch available: pass options.fetch', { code: 'CONFIG_MISSING' })
    this.fetchImpl = fetchImpl
  }

  listFiles(options: StorageListOptions = {}): Promise<StorageFileList> {
    const params = new URLSearchParams()
    if (options.q) params.set('q', options.q)
    if (options.limit !== undefined) params.set('limit', String(options.limit))
    if (options.offset !== undefined) params.set('offset', String(options.offset))
    const suffix = params.size ? `?${params.toString()}` : ''
    return this.requestJson<StorageFileList>(`${this.url}${suffix}`, { method: 'GET', signal: options.signal })
  }

  getFile(fileId: string, options: RequestOptions = {}): Promise<StorageFile> {
    return this.requestJson<StorageFile>(fileItemUrl(this.url, fileId), { method: 'GET', signal: options.signal })
  }

  async uploadFile(
    name: string,
    content: Uint8Array | ArrayBuffer | Blob | string,
    options: StorageUploadOptions = {},
  ): Promise<StorageFile> {
    if (!name || !name.trim()) throw new ConfigError('File name is required', { code: 'CONFIG_MISSING' })
    checkAbort(options.signal)
    const idempotencyKey = options.idempotencyKey ?? await newIdempotencyKey()
    const body = await toBytes(content)
    return this.requestJson<StorageFile>(this.url, {
      method: 'POST',
      body: body as unknown as BodyInit,
      signal: options.signal,
      headers: {
        'X-File-Name': encodeURIComponent(name),
        'Idempotency-Key': idempotencyKey,
        'Content-Type': options.contentType || 'application/octet-stream',
      },
    })
  }

  async downloadFile(fileId: string, options: RequestOptions = {}): Promise<Uint8Array> {
    const url = `${fileItemUrl(this.url, fileId)}/download`
    for (let attempt = 0; ; attempt++) {
      checkAbort(options.signal)
      let response: Response
      try {
        response = await this.fetchImpl(url, {
          method: 'GET',
          headers: { Authorization: `Bearer ${this.#token}` },
          signal: options.signal,
          redirect: 'manual',
          credentials: 'omit',
        })
      } catch (error) {
        if (options.signal?.aborted) throw error
        if (!attempt) continue
        throw new APIConnectionError(error instanceof Error ? error.message : String(error), { code: 'CONNECTION_ERROR' })
      }
      if (!attempt && RETRY_STATUS.has(response.status)) continue
      if (response.ok) return new Uint8Array(await response.arrayBuffer())
      let payload: Parameters<typeof unwrap>[1] = null
      try { payload = await response.json() } catch { /* The shared envelope reports invalid JSON. */ }
      return unwrap<never>(response, payload)
    }
  }

  deleteFile(fileId: string, options: RequestOptions = {}): Promise<StorageDeleteResult> {
    return this.requestJson<StorageDeleteResult>(fileItemUrl(this.url, fileId), {
      method: 'DELETE',
      signal: options.signal,
    })
  }

  private async requestJson<T>(
    url: string,
    init: { method: string; body?: BodyInit; headers?: Record<string, string>; signal?: AbortSignal },
  ): Promise<T> {
    const headers = {
      Authorization: `Bearer ${this.#token}`,
      Accept: 'application/json',
      ...(init.headers ?? {}),
    }
    const req: RequestInit = {
      method: init.method,
      body: init.body,
      headers,
      signal: init.signal,
      redirect: 'manual',
      credentials: 'omit',
    }
    for (let attempt = 0; ; attempt++) {
      checkAbort(init.signal)
      let response: Response
      let text: string
      try {
        response = await this.fetchImpl(url, req)
        text = await response.text()
      } catch (error) {
        if (init.signal?.aborted) throw error
        if (!attempt) continue
        throw new APIConnectionError(error instanceof Error ? error.message : String(error), { code: 'CONNECTION_ERROR' })
      }
      if (!attempt && RETRY_STATUS.has(response.status)) continue
      let payload: Parameters<typeof unwrap>[1] = null
      try { payload = JSON.parse(text) } catch { /* The shared envelope reports invalid JSON. */ }
      return unwrap<T>(response, payload)
    }
  }
}
