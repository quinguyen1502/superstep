import { afterEach, describe, expect, it, vi } from 'vitest'
import {
  canEditDatasetCell, computeDatasetGridLayout, MAX_COLUMN_WIDTH, MIN_COLUMN_WIDTH, readDatasetGridLayout,
} from '@/components/datasets/dataset-grid-shared'
import type { Dataset, DatasetColumn } from '../datasets'

const col = (key: string, kind: DatasetColumn['kind'] = 'text', extra: Partial<DatasetColumn> = {}): DatasetColumn => ({
  key,
  label: key,
  kind,
  required: false,
  unique: false,
  default: null,
  options: [],
  ...extra,
})

const makeDataset = (columns: DatasetColumn[], extra: Partial<Dataset> = {}): Dataset => ({
  id: 'ds-1',
  name: 'Tickets',
  description: null,
  owner_id: 'user-1',
  team_id: null,
  revision: 1,
  columns,
  ...extra,
})

describe('computeDatasetGridLayout', () => {
  it('orders columns, falls back when all hidden, and shows all columns while adding a row', () => {
    const columns = [col('a', 'text'), col('b', 'number'), col('c', 'boolean')]
    const ordered = computeDatasetGridLayout(columns, ['c', 'a'], { a: false }, {}, false, 400)
    expect(ordered.orderedFields.map(field => field.key)).toEqual(['c', 'a', 'b'])
    expect(ordered.fields.map(field => field.key)).toEqual(['c', 'b'])
    expect(ordered.showRowId).toBe(true)

    const allHidden = computeDatasetGridLayout(columns, [], { a: false, b: false, c: false }, {}, false, 400)
    expect(allHidden.fields.map(field => field.key)).toEqual(['a', 'b', 'c'])
    expect(allHidden.visibility).toEqual({})

    const adding = computeDatasetGridLayout(columns, [], { a: false }, {}, true, 400)
    expect(adding.fields.map(field => field.key)).toEqual(['a', 'b', 'c'])
    expect(adding.visibility).toEqual({})
  })

  it('hides Row ID when a unique column exists and expands the unsized trailing column to fill viewport', () => {
    const columns = [col('code', 'text', { unique: true }), col('score', 'number')]
    const filled = computeDatasetGridLayout(columns, [], {}, {}, false, 900)
    expect(filled.showRowId).toBe(false)
    expect(filled.width).toBe(900)
    // fixedWidth = 56 + 80 = 136; minimumWidth = 136 + 200 (unique text) + 120 (number) = 456; remaining = 444
    expect(filled.columns[1].size).toBe(120 + 444)

    const clamped = computeDatasetGridLayout(columns, [], {}, { score: 9000, code: 10 }, false, 500)
    expect(clamped.columns[1].size).toBe(120)
    expect(clamped.width).toBe(136 + MIN_COLUMN_WIDTH + MAX_COLUMN_WIDTH)
  })
})

describe('readDatasetGridLayout', () => {
  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it('parses valid stored layout JSON and tolerates corrupt storage or storage errors', () => {
    vi.stubGlobal('localStorage', {
      getItem: (key: string) => key === 'ok' ? '{"rowHeight":"tall"}' : key === 'bad' ? '{not-json' : null,
    })
    expect(readDatasetGridLayout('ok')).toEqual({ rowHeight: 'tall' })
    expect(readDatasetGridLayout('bad')).toEqual({})
    expect(readDatasetGridLayout('missing')).toEqual({})

    vi.stubGlobal('localStorage', {
      getItem: () => { throw new Error('storage disabled') },
    })
    expect(readDatasetGridLayout('ok')).toEqual({})
  })
})

describe('canEditDatasetCell', () => {
  it('enforces editable, read-only, and relation config rules', () => {
    const textCol = col('title', 'text')
    const formulaCol = col('calc', 'number', { formula: { version: 1, expression: '1 + 1' } })
    const relationCol = col('org', 'relation')
    const disabledRelDataset = makeDataset([textCol, formulaCol, relationCol], { relation_config_enabled: false })
    const enabledRelDataset = makeDataset([textCol, formulaCol, relationCol], { relation_config_enabled: true })

    expect(canEditDatasetCell(disabledRelDataset, textCol, null, false)).toBe(false)
    expect(canEditDatasetCell(disabledRelDataset, textCol, null, true)).toBe(true)
    expect(canEditDatasetCell(disabledRelDataset, formulaCol, 2, true)).toBe(false)
    expect(canEditDatasetCell(disabledRelDataset, relationCol, null, true)).toBe(false)
    expect(canEditDatasetCell(disabledRelDataset, relationCol, 'row-2', true)).toBe(true)
    expect(canEditDatasetCell(enabledRelDataset, relationCol, null, true)).toBe(true)
  })
})
