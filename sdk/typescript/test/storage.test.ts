import { describe, expect, it } from 'vitest'
import { ConfigError, NotFoundError, PermissionDeniedError, StorageClient } from '../src/index.js'

const base = {
  baseUrl: 'https://example.com/studio/',
  collectionId: 'col_123',
  token: 'sttok_secret',
}

describe('StorageClient', () => {
  it('uploads with auto idempotency key and retries transient 503 cleanly', async () => {
    const calls: Array<{ url: string; method: string; auth: string | null; key: string | null; name: string | null }> = []
    const client = new StorageClient({
      ...base,
      fetch: async (input, init) => {
        const headers = new Headers(init?.headers)
        calls.push({
          url: String(input),
          method: init?.method ?? 'GET',
          auth: headers.get('Authorization'),
          key: headers.get('Idempotency-Key'),
          name: headers.get('X-File-Name'),
        })
        if (calls.length === 1) return new Response('upstream down', { status: 503 })
        return Response.json({
          success: true,
          data: { id: 'f1', name: 'Báo cáo.txt', content_type: 'text/plain', size: 5, created: 10 },
        }, { status: 201 })
      },
    })

    const file = await client.uploadFile('Báo cáo.txt', 'hello', { contentType: 'text/plain' })
    expect(file.id).toBe('f1')
    expect(calls).toHaveLength(2)
    expect(calls[0].key).toBeTruthy()
    expect(calls[0].key).toBe(calls[1].key)
    expect(calls[0].auth).toBe('Bearer sttok_secret')
    expect(calls[0].name).toBe('B%C3%A1o%20c%C3%A1o.txt')
  })

  it('lists, gets, downloads bytes, deletes, and unwraps error envelopes', async () => {
    const client = new StorageClient({
      ...base,
      fetch: async (input, init) => {
        const url = new URL(String(input))
        if (init?.method === 'GET' && url.pathname.endsWith('/files')) {
          expect(url.searchParams.get('q')).toBe('notes')
          return Response.json({ success: true, data: { items: [], next_offset: null } })
        }
        if (init?.method === 'GET' && url.pathname.endsWith('/files/f1')) {
          return Response.json({ success: true, data: { id: 'f1', name: 'notes.txt', content_type: 'text/plain', size: 3, created: 1 } })
        }
        if (init?.method === 'GET' && url.pathname.endsWith('/files/f1/download')) {
          return new Response(new Uint8Array([1, 2, 3]), { status: 200 })
        }
        if (init?.method === 'GET' && url.pathname.endsWith('/files/missing/download')) {
          return Response.json({ success: false, error: { code: 'STORAGE_FILE_NOT_FOUND', message: 'Missing' } }, { status: 404 })
        }
        if (init?.method === 'DELETE' && url.pathname.endsWith('/files/f1')) {
          return Response.json({ success: false, error: { code: 'STORAGE_TOKEN_SCOPE', message: 'Denied' } }, { status: 403 })
        }
        return new Response('unexpected', { status: 500 })
      },
    })

    expect(await client.listFiles({ q: 'notes', limit: 25 })).toEqual({ items: [], next_offset: null })
    expect((await client.getFile('f1')).name).toBe('notes.txt')
    expect(Array.from(await client.downloadFile('f1'))).toEqual([1, 2, 3])
    await expect(client.downloadFile('missing')).rejects.toBeInstanceOf(NotFoundError)
    await expect(client.deleteFile('f1')).rejects.toBeInstanceOf(PermissionDeniedError)
  })

  it('rejects invalid options', () => {
    expect(() => new StorageClient({ ...base, token: '' })).toThrow(ConfigError)
    expect(() => new StorageClient({ ...base, baseUrl: 'ftp://example.com' })).toThrow(ConfigError)
    expect(() => new StorageClient({ ...base, collectionId: '../oops' })).toThrow(ConfigError)
  })
})
