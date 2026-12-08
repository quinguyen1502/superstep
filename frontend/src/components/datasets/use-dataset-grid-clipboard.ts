import { useRef, useState, type ClipboardEvent, type Dispatch, type SetStateAction } from 'react'
import { useTranslation } from 'react-i18next'
import { api, ApiError } from '@/lib/api'
import { datasetClipboardRows, datasetClipboardText, datasetClipboardValue, type DatasetBatchResult, type DatasetBatchRow } from '@/lib/dataset-clipboard'
import { datasetReadOnly, type CellValue, type DatasetColumn, type DatasetRow } from '@/lib/datasets'
import { errorText, type ApiErrorBody } from '@/lib/i18n'

type GridRowLike = { id: string; original: DatasetRow }
type SelectionBounds = { minRowIndex: number; maxRowIndex: number; minColumnIndex: number; maxColumnIndex: number }

export function useDatasetGridClipboard({
  url,
  schemaRevision,
  editable,
  editing,
  blocked,
  setBatchBusy,
  setPastePreview,
  rows,
  orderedVisible,
  offset,
  hasNextOffset,
  hasActiveQuery,
  heading,
  reload,
  setNotice,
  getSelectedCellRangesData,
  getFocusedCell,
  getCellSelectionBounds,
}: {
  url: string
  schemaRevision: number
  editable: boolean
  editing: boolean
  blocked: boolean
  setBatchBusy: Dispatch<SetStateAction<boolean>>
  setPastePreview: Dispatch<SetStateAction<{ updates: DatasetBatchRow[]; append: Record<string, CellValue>[] } | null>>
  rows: GridRowLike[]
  orderedVisible: { id: string }[]
  offset: number
  hasNextOffset: boolean
  hasActiveQuery: boolean
  heading: (key: string) => DatasetColumn | undefined
  reload: () => void
  setNotice: (message: string) => void
  getSelectedCellRangesData: () => unknown[][][]
  getFocusedCell: () => { row: { id: string }; column: { id: string } } | null | undefined
  getCellSelectionBounds: () => SelectionBounds[]
}) {
  const { t } = useTranslation()
  const batchLock = useRef(false)
  const [batchError, setBatchError] = useState('')
  const [undo, setUndo] = useState<{ revision: number; rows: DatasetBatchRow[]; remove: Record<string, number> } | null>(null)

  async function applyBatch(updates: DatasetBatchRow[], previous = false, append: Record<string, CellValue>[] = []) {
    if (!editable || blocked || batchLock.current || (!updates.length && !append.length && !previous)) return
    if (updates.length + append.length > 100 || [...updates.map(row => row.values), ...append].reduce((count, values) => count + Object.keys(values).length, 0) > 500) {
      setBatchError(t('dataset.clipboardLimit'))
      return
    }
    batchLock.current = true
    setBatchBusy(true)
    setBatchError('')
    try {
      const result = await api<DatasetBatchResult>(`${url}/batch`, {
        method: 'PATCH', json: {
          schema_revision: previous ? undo?.revision : schemaRevision, rows: updates, append,
          ...(previous ? { remove: undo?.remove } : {}),
        },
      })
      if (result.rows.length || result.added?.length || previous) {
        setUndo(previous ? null : {
          revision: result.schema_revision,
          rows: result.rows.map(row => ({ id: row.id, revision: row.revision, values: row.previous })),
          remove: Object.fromEntries((result.added ?? []).map(row => [row.id, row.revision])),
        })
      }
      setNotice(t(previous ? 'dataset.clipboardUndone' : 'dataset.clipboardSaved'))
      reload()
    } catch (error) {
      if (error instanceof ApiError) {
        const issues = error.details?.issues as { id?: string; index?: number; field: string; error: ApiErrorBody }[] | undefined
        const issue = issues?.[0]
        const number = issue?.index ? rows.length + issue.index - 1 : issue ? rows.findIndex(row => row.id === issue.id) : -1
        setBatchError(issue && number >= 0 ? t('dataset.clipboardCellError', {
          row: offset + number + 1, column: heading(issue.field)?.label ?? issue.field, error: errorText(issue.error),
        }) : error.message)
      } else setBatchError(t('errors.INTERNAL_ERROR'))
    } finally {
      batchLock.current = false
      setBatchBusy(false)
    }
  }

  function copyRanges(event?: ClipboardEvent) {
    const selected = getSelectedCellRangesData()
    if (!selected.length) return
    const text = datasetClipboardText(selected)
    if (event) {
      event.preventDefault()
      event.clipboardData.setData('text/plain', text)
    } else void navigator.clipboard.writeText(text).catch(() => setBatchError(t('dataset.clipboardPermission')))
  }

  function pasteText(text: string) {
    if (!editable || editing || !text) return
    const anchor = getFocusedCell()
    if (!anchor) return
    const rowAt = rows.findIndex(row => row.id === anchor.row.id)
    const columnAt = orderedVisible.findIndex(column => column.id === anchor.column.id)
    if (rowAt < 0 || columnAt < 0) return
    try {
      const matrix = datasetClipboardRows(text)
      const updates: DatasetBatchRow[] = []
      const append: Record<string, CellValue>[] = []
      matrix.forEach((cells, index) => {
        const row = rows[rowAt + index]?.original
        const values = Object.fromEntries(cells.map((value, position) => {
          const column = heading(orderedVisible[columnAt + position]?.id ?? '')
          if (!column || datasetReadOnly(column)) throw new Error('dataset.clipboardReadOnly')
          return [column.key, datasetClipboardValue(value, column)]
        }))
        if (row) updates.push({ id: row.id, revision: row.revision, values })
        else append.push(values)
      })
      if (append.length) {
        if (hasNextOffset) throw new Error('dataset.clipboardNeedsRows')
        if (hasActiveQuery) throw new Error('dataset.clipboardClearQuery')
        setPastePreview({ updates, append })
      } else void applyBatch(updates)
    } catch (error) {
      setBatchError(t(error instanceof Error ? error.message : 'dataset.clipboardParse'))
    }
  }

  function fill(direction: 'down' | 'right') {
    if (!editable || editing) return
    const bounds = getCellSelectionBounds()
    const updates = new Map<string, DatasetBatchRow>()
    for (const range of bounds) {
      for (let i = range.minRowIndex; i <= range.maxRowIndex; i++) {
        const row = rows[i]
        if (!row) continue
        const update = updates.get(row.id) ?? { id: row.id, revision: row.original.revision, values: {} }
        for (let j = range.minColumnIndex; j <= range.maxColumnIndex; j++) {
          const column = orderedVisible[j]
          const field = column && heading(column.id)
          if (!field || datasetReadOnly(field) || (direction === 'down' ? i === range.minRowIndex : j === range.minColumnIndex)) continue
          const source = direction === 'down' ? rows[range.minRowIndex] : row
          const sourceField = direction === 'right' ? orderedVisible[range.minColumnIndex] : column
          if (source && sourceField) update.values[field.key] = source.original.values[sourceField.id] ?? null
        }
        if (Object.keys(update.values).length) updates.set(row.id, update)
      }
    }
    void applyBatch([...updates.values()])
  }

  function undoBatch() {
    if (undo) void applyBatch(undo.rows, true)
  }

  function reportPermissionError() {
    setBatchError(t('dataset.clipboardPermission'))
  }

  return {
    batchError,
    canUndo: !!undo,
    applyBatch,
    copyRanges,
    pasteText,
    fill,
    undoBatch,
    reportPermissionError,
  }
}
