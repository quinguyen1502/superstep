import type { CellSelectionDirection, ColumnOrderState, ColumnSizingState, ColumnVisibilityState } from '@tanstack/react-table'
import { api } from '@/lib/api'
import { datasetReadOnly, type CellValue, type Dataset, type DatasetColumn, type DatasetColumnSummaries, type DatasetKind, type DatasetRow, type DatasetRowPage } from '@/lib/datasets'
import type { Shortcut } from '@/lib/shortcuts'
import type { GridRowHeight } from './dataset-grid-toolbar'

export type GridEdit = { row: DatasetRow; column: DatasetColumn; value: CellValue; schemaRevision: number }
export type GridCellCoord = { row: string; column: string }
export type GridSaveError = { message: string; field?: boolean; notice?: boolean }

export type GridStoredLayout = {
  order?: ColumnOrderState
  sizes?: ColumnSizingState
  visibility?: ColumnVisibilityState
  summaries?: DatasetColumnSummaries
  showSummaries?: boolean
  groupBy?: string
  pinned?: string[]
  rowHeight?: GridRowHeight
}

export type GridComputedLayout = {
  fields: DatasetColumn[]
  orderedFields: DatasetColumn[]
  showRowId: boolean
  width: number
  visibility: ColumnVisibilityState
  columns: {
    id: string
    accessorFn: (row: DatasetRow) => CellValue
    footer: string
    size: number
  }[]
}

export const NO_ROWS: DatasetRow[] = []
export const DIRECTIONS: Record<string, CellSelectionDirection> = { ArrowUp: 'up', ArrowDown: 'down', ArrowLeft: 'left', ArrowRight: 'right' }
export const MOVEMENT: Record<string, [number, number]> = { ArrowUp: [-1, 0], ArrowDown: [1, 0], ArrowLeft: [0, -1], ArrowRight: [0, 1] }
export const DIVIDER = 'border-e border-border'
export const CELL_BUTTON = 'w-full justify-start rounded-none hover:bg-transparent dark:hover:bg-transparent'
export const CELL_RANGE_BACKGROUND = 'bg-[color-mix(in_oklch,var(--foreground)_8%,var(--background))]'
export const ROW_INDEX = 'sticky start-0 z-20 border-e border-border bg-background'
export const ROW_ACTIONS = 'sticky end-0 z-20 border-s border-border bg-background'

export const MIN_COLUMN_WIDTH = 100
export const MAX_COLUMN_WIDTH = 4096
export const ROW_NUMBER_WIDTH = 56
export const ROW_ID_WIDTH = 112
export const ROW_ACTIONS_WIDTH = 80
export const HEIGHTS: Record<GridRowHeight, number> = { short: 32, medium: 40, tall: 56 }
export const DEFAULT_WIDTH: Record<DatasetKind, number> = {
  text: 200, number: 120, boolean: 104, date: 152, datetime: 216, email: 232, select: 160,
  long_text: 320, url: 250, created_time: 216, updated_time: 216, multi_select: 240, auto_number: 140, relation: 200,
}
export const PAGE_SIZES = [25, 50, 100]
export const GROUP_PAGE_SIZE = 50
export const SNAPSHOT_RETRY = 5_000

export const SHORTCUT_HELP: Shortcut[] = [{ id: 'cheatsheet', keys: ['?', 'mod+/'], group: 'general' }]
export const DATASET_VIEW_SHORTCUTS: Shortcut[] = [
  ...SHORTCUT_HELP,
  { id: 'datasetMove', keys: ['arrows'], group: 'general' },
  { id: 'datasetSelectRange', keys: ['shift+arrows'], group: 'general' },
  { id: 'copyCells', keys: ['mod+c'], group: 'clipboard', labelKey: 'dataset.clipboardCopy' },
]
export const DATASET_EDIT_SHORTCUTS: Shortcut[] = [
  ...DATASET_VIEW_SHORTCUTS,
  { id: 'datasetEdit', keys: ['enter', 'f2'], group: 'general' },
  { id: 'datasetSaveEdit', keys: ['enter'], group: 'general' },
  { id: 'datasetSaveText', keys: ['mod+enter'], group: 'general' },
  { id: 'datasetDiscardEdit', keys: ['escape'], group: 'general' },
  { id: 'pasteCells', keys: ['mod+v'], group: 'clipboard', labelKey: 'dataset.clipboardPaste' },
  { id: 'fillDown', keys: ['mod+d'], group: 'clipboard', labelKey: 'dataset.clipboardFillDown' },
  { id: 'fillRight', keys: ['mod+r'], group: 'clipboard', labelKey: 'dataset.clipboardFillRight' },
  { id: 'undoBatch', keys: ['mod+z'], group: 'clipboard', labelKey: 'dataset.clipboardUndo' },
]

export function readDatasetGridLayout(key: string): GridStoredLayout {
  try {
    return JSON.parse(localStorage.getItem(key) ?? '{}') ?? {}
  } catch {
    return {}
  }
}

export function queryDatasetRows(url: string, request: string, offset: number, signal: AbortSignal) {
  const query = JSON.parse(request)
  return api<DatasetRowPage>(url, { method: 'POST', json: { ...query, offset }, signal })
}

export const groupKey = (value: CellValue) => JSON.stringify(value)

export function inDatasetCell(target: EventTarget | null) {
  return target instanceof Element && !!target.closest('[data-dataset-cell]')
}

export function inDatasetCalendar(target: EventTarget | null) {
  return target instanceof Element && !!target.closest('[data-dataset-calendar]')
}

export function inEditorPopup(target: EventTarget | null) {
  return inDatasetCalendar(target) || (target instanceof Element && !!target.closest('[data-dataset-editor-popup]'))
}

export function inCellPreview(target: EventTarget | null) {
  return target instanceof Element && !!target.closest('[data-dataset-cell-preview]')
}

export function canEditDatasetCell(dataset: Dataset, column: DatasetColumn, value: CellValue, editable: boolean) {
  return editable && (column.kind === 'relation' ? !!dataset.relation_config_enabled || value !== null : !datasetReadOnly(column))
}

export function computeDatasetGridLayout(
  columns: DatasetColumn[],
  columnOrder: ColumnOrderState,
  columnVisibility: ColumnVisibilityState,
  columnSizing: ColumnSizingState,
  addingRow: boolean,
  viewportWidth: number,
): GridComputedLayout {
  const remainingFields = new Map(columns.map(column => [column.key, column]))
  const orderedFields: DatasetColumn[] = []
  for (const key of columnOrder) {
    const field = remainingFields.get(key)
    if (field) orderedFields.push(field)
    remainingFields.delete(key)
  }
  orderedFields.push(...remainingFields.values())
  const selectedFields = orderedFields.filter(column => columnVisibility[column.key] !== false)
  const showAll = addingRow || !selectedFields.length
  const fields = showAll ? orderedFields : selectedFields
  const showRowId = !columns.some(column => column.unique)
  const fixedWidth = ROW_NUMBER_WIDTH + (showRowId ? ROW_ID_WIDTH : 0) + ROW_ACTIONS_WIDTH
  const defaultWidth = (column: DatasetColumn) => Math.max(column.unique ? 160 : 0, DEFAULT_WIDTH[column.kind])
  const fieldWidth = (column: DatasetColumn) => Math.min(MAX_COLUMN_WIDTH, Math.max(MIN_COLUMN_WIDTH, columnSizing[column.key] ?? defaultWidth(column)))
  const minimumWidth = fields.reduce((width, column) => width + fieldWidth(column), fixedWidth)
  const remaining = Math.max(0, viewportWidth - minimumWidth)
  const last = fields.at(-1)
  const fill = last && !Object.hasOwn(columnSizing, last.key) ? last : undefined
  const fillWidth = fill ? Math.min(remaining, MAX_COLUMN_WIDTH - defaultWidth(fill)) : 0
  return {
    fields,
    orderedFields,
    showRowId,
    width: Math.max(viewportWidth, minimumWidth),
    visibility: showAll ? {} : columnVisibility,
    columns: columns.map(column => ({
      id: column.key,
      accessorFn: (row: DatasetRow) => row.values[column.key],
      footer: column.key,
      size: defaultWidth(column) + (fill?.key === column.key ? fillWidth : 0),
    })),
  }
}
