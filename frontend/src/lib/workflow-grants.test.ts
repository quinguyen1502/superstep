import { describe, expect, test } from 'vitest'
import { mergeDatasetGrant } from './datasets'
import { mergeStoragePermission } from './storage'

describe('mergeDatasetGrant', () => {
  test('grants missing base permission cumulatively without downgrading existing access', () => {
    expect(mergeDatasetGrant(null, false, 'read')).toEqual({ permission: 'read', allow_delete: false })
    expect(mergeDatasetGrant(null, false, 'write')).toEqual({ permission: 'write', allow_delete: false })
    expect(mergeDatasetGrant(undefined, false, 'read_write')).toEqual({ permission: 'read_write', allow_delete: false })

    // Existing read + new write -> read_write; existing write + new read -> read_write
    expect(mergeDatasetGrant('read', false, 'write')).toEqual({ permission: 'read_write', allow_delete: false })
    expect(mergeDatasetGrant('write', false, 'read')).toEqual({ permission: 'read_write', allow_delete: false })

    // Preserves allow_delete when upgrading read/write permissions
    expect(mergeDatasetGrant('read', true, 'write')).toEqual({ permission: 'read_write', allow_delete: true })
    expect(mergeDatasetGrant('write', true, 'read_write')).toEqual({ permission: 'read_write', allow_delete: true })

    // Delete adds allow_delete while keeping existing permission (or defaults to write if none)
    expect(mergeDatasetGrant(null, false, 'delete')).toEqual({ permission: 'write', allow_delete: true })
    expect(mergeDatasetGrant('read', false, 'delete')).toEqual({ permission: 'read', allow_delete: true })
    expect(mergeDatasetGrant('read_write', false, 'delete')).toEqual({ permission: 'read_write', allow_delete: true })
  })
})

describe('mergeStoragePermission', () => {
  test('upgrades storage permissions cumulatively without downgrading', () => {
    expect(mergeStoragePermission(null, 'read')).toBe('read')
    expect(mergeStoragePermission(undefined, 'write')).toBe('write')
    expect(mergeStoragePermission('read', 'read')).toBe('read')
    expect(mergeStoragePermission('write', 'write')).toBe('write')
    expect(mergeStoragePermission('read', 'write')).toBe('read_write')
    expect(mergeStoragePermission('write', 'read')).toBe('read_write')
    expect(mergeStoragePermission('read_write', 'read')).toBe('read_write')
    expect(mergeStoragePermission('read_write', 'write')).toBe('read_write')
  })
})
