import { useLayoutEffect, useRef, useState, type Dispatch, type RefObject, type SetStateAction } from 'react'
import { useTranslation } from 'react-i18next'
import type { RowSelectionState } from '@tanstack/react-table'
import { useConfirmDelete } from '@/components/use-confirm-delete'
import { api, ApiError } from '@/lib/api'
import { datasetReadOnly, datasetUrl, deleteRowName, type CellValue, type Dataset, type DatasetColumn, type DatasetKind, type DatasetRow, type DatasetRowPage, type DatasetRowResult } from '@/lib/datasets'
import { canEditDatasetCell, type GridCellCoord, type GridEdit, type GridSaveError } from './dataset-grid-shared'

export function useDatasetGridEditor({
  dataset,
  url,
  editable,
  editing,
  editId,
  edit,
  setEdit,
  draft,
  setDraft,
  addButton,
  draftRow,
  offset,
  page,
  setPage,
  setAutoPage,
  setSelection,
  relationLabels,
  cellId,
  format,
  reloadDataset,
  reload,
  setActive,
  setNotice,
  changePage,
}: {
  dataset: Dataset
  url: string
  editable: boolean
  editing: boolean
  editId: string
  edit: GridEdit | null
  setEdit: Dispatch<SetStateAction<GridEdit | null>>
  draft: Record<string, CellValue> | null
  setDraft: Dispatch<SetStateAction<Record<string, CellValue> | null>>
  addButton: RefObject<HTMLButtonElement | null>
  draftRow: RefObject<HTMLTableRowElement | null>
  offset: number
  page: DatasetRowPage | null
  setPage: Dispatch<SetStateAction<DatasetRowPage | null>>
  setAutoPage: Dispatch<SetStateAction<DatasetRowPage | null>>
  setSelection: Dispatch<SetStateAction<RowSelectionState>>
  relationLabels: Record<string, Record<string, string | null>>
  cellId: (row: string, column: string) => string
  format: (value: CellValue, kind: DatasetKind) => string
  reloadDataset: () => void
  reload: () => void
  setActive: Dispatch<SetStateAction<GridCellCoord | null>>
  setNotice: Dispatch<SetStateAction<string>>
  changePage: (direction: -1 | 1) => void
}) {
  const { t } = useTranslation()
  const saving = useRef(false)
  const restoreEditorFocus = useRef(false)
  const unlinkFocus = useRef<string | null>(null)
  const confirm = useConfirmDelete(undefined, () => {
    const target = unlinkFocus.current
    unlinkFocus.current = null
    if (target) requestAnimationFrame(() => document.getElementById(target)?.focus())
  })
  const [draftError, setDraftError] = useState('')
  const [draftBusy, setDraftBusy] = useState(false)
  const [saveError, setSaveError] = useState<GridSaveError | null>(null)
  const [stale, setStale] = useState(false)
  const [busy, setBusy] = useState(false)

  useLayoutEffect(() => {
    if (busy || !restoreEditorFocus.current) return
    restoreEditorFocus.current = false
    if (edit) document.getElementById(editId)?.focus()
  }, [busy, edit, editId])

  function closeEditor(restoreFocus = true) {
    setEdit(null)
    setSaveError(null)
    setStale(false)
    if (restoreFocus && edit) window.requestAnimationFrame(() => document.getElementById(cellId(edit.row.id, edit.column.key))?.focus())
  }

  function beginEdit(row: DatasetRow, column: DatasetColumn) {
    const value = row.values[column.key] ?? null
    if (editing || saving.current || !canEditDatasetCell(dataset, column, value, editable)) return
    setActive({ row: row.id, column: column.key })
    setSaveError(null)
    setStale(false)
    setEdit({ row, column, value, schemaRevision: dataset.revision })
  }

  function cancelDraft() {
    setDraft(null)
    setDraftError('')
    window.requestAnimationFrame(() => addButton.current?.focus())
  }

  async function saveDraft() {
    if (!draft || draftBusy) return
    const invalid = Array.from(draftRow.current?.querySelectorAll('input') ?? []).find(input => !input.checkValidity())
    if (invalid) { invalid.focus(); return }
    setDraftBusy(true)
    setDraftError('')
    try {
      const values = Object.fromEntries(dataset.columns.filter(column => !datasetReadOnly(column)).map(column => [
        column.key, Object.hasOwn(draft, column.key) ? draft[column.key] : column.default,
      ]))
      await api<DatasetRowResult>(url, { method: 'POST', json: { values, schema_revision: dataset.revision } })
      cancelDraft()
      setNotice(t('dataset.rowAdded'))
      reload()
    } catch (error) {
      setDraftError(error instanceof Error ? error.message : t('errors.INTERNAL_ERROR'))
      if (error instanceof ApiError && error.code === 'DATASET_SCHEMA_CONFLICT') reloadDataset()
      const first = dataset.columns[0]
      if (first) window.requestAnimationFrame(() => document.getElementById(`${editId}-new-${first.key}`)?.focus())
    } finally {
      setDraftBusy(false)
    }
  }

  async function updateRow(source: DatasetRow, values: Record<string, CellValue>, schemaRevision: number) {
    const { row } = await api<DatasetRowResult>(`${url}/${source.id}`, {
      method: 'PATCH', json: { revision: source.revision, schema_revision: schemaRevision, values },
    })
    setPage(current => current && { ...current, items: current.items.map(item => item.id === row.id ? row : item) })
    reload()
  }

  async function save(value: CellValue, restoreFocus = true) {
    if (!edit || busy || stale || saving.current) return
    if (Object.is(value, edit.row.values[edit.column.key] ?? null)) { closeEditor(restoreFocus); return }
    saving.current = true
    setBusy(true)
    setSaveError(null)
    try {
      await updateRow(edit.row, { [edit.column.key]: value }, dataset.revision)
      closeEditor(restoreFocus)
      setNotice(t('dataset.cellSaved'))
    } catch (error) {
      setActive({ row: edit.row.id, column: edit.column.key })
      setEdit({ ...edit, value })
      setSaveError({
        message: error instanceof Error ? error.message : t('errors.INTERNAL_ERROR'),
        field: error instanceof ApiError && ['DATASET_UNIQUE_CONFLICT', 'DATASET_VALUE_INVALID'].includes(error.code ?? ''),
      })
      setStale(error instanceof ApiError && ['DATASET_ROW_CONFLICT', 'DATASET_SCHEMA_CONFLICT'].includes(error.code ?? ''))
      restoreEditorFocus.current = true
    } finally {
      saving.current = false
      setBusy(false)
    }
  }

  async function writeRelation(source: GridEdit, target: string | null) {
    const path = `${url}/${source.row.id}/relations/${encodeURIComponent(source.column.key)}`
    const revisions = { revision: source.row.revision, schema_revision: source.schemaRevision }
    const result = target === null
      ? await api<{ id: string; revision: number }>(`${path}?revision=${revisions.revision}&schema_revision=${revisions.schema_revision}`, { method: 'DELETE' })
      : await api<{ id: string; revision: number }>(path, { method: 'PUT', json: { ...revisions, target_row_id: target } })
    const update = (current: DatasetRowPage | null) => current && { ...current, items: current.items.map(row =>
      row.id === result.id ? { ...row, revision: result.revision, values: { ...row.values, [source.column.key]: target } } : row) }
    setPage(update)
    setAutoPage(update)
    setNotice(t('dataset.cellSaved'))
    reload()
  }

  async function pickRelation(target: string) {
    if (!edit || busy || stale || saving.current || !editable || !dataset.relation_config_enabled) return
    if (edit.value === target) { closeEditor(); return }
    saving.current = true
    setBusy(true)
    setSaveError(null)
    try {
      await writeRelation(edit, target)
      closeEditor()
    } catch (error) {
      setSaveError({ message: error instanceof Error ? error.message : t('errors.INTERNAL_ERROR') })
      setStale(error instanceof ApiError && ['DATASET_ROW_CONFLICT', 'DATASET_SCHEMA_CONFLICT'].includes(error.code ?? ''))
    } finally {
      saving.current = false
      setBusy(false)
    }
  }

  function askUnlink() {
    if (!edit || !editable || busy || typeof edit.value !== 'string') return
    const source = edit
    const label = relationLabels[edit.column.key]?.[edit.value]
    unlinkFocus.current = cellId(edit.row.id, edit.column.key)
    closeEditor(false)
    confirm.ask({ name: label ?? source.column.label, title: t('dataset.relation.unlink'),
      description: t('dataset.relation.unlinkHelp'), confirmLabel: t('dataset.relation.unlink'),
      onConfirm: () => writeRelation(source, null),
    })
  }

  async function refreshEdit() {
    if (!edit || busy) return
    setBusy(true)
    try {
      const row = await api<DatasetRow>(`${url}/${edit.row.id}`)
      const schema = await api<Dataset>(datasetUrl(dataset.id))
      if (!schema.columns.some(column => column.key === edit.column.key)) {
        reloadDataset()
        setSaveError({ message: t('errors.DATASET_COLUMN_NOT_FOUND') })
        return
      }
      if (schema.revision !== dataset.revision) reloadDataset()
      setEdit({ ...edit, row })
      setStale(false)
      setSaveError({ message: t('dataset.editRefreshed', { value: format(row.values[edit.column.key] ?? null, edit.column.kind) }), notice: true })
      reload()
      restoreEditorFocus.current = true
    } catch (error) {
      setSaveError({ message: error instanceof Error ? error.message : t('errors.INTERNAL_ERROR') })
    } finally {
      setBusy(false)
    }
  }

  function askDelete(row: DatasetRow) {
    const named = deleteRowName(dataset, row)
    confirm.ask({ name: named?.value ?? row.id, requireTyping: false, title: t('dataset.deleteRow'),
      description: named ? t('dataset.deleteRowNamed', { field: named.label, value: named.value }) : t('dataset.deleteRowById', { id: row.id }),
      onConfirm: async () => {
        await api(`${url}/${row.id}?revision=${row.revision}`, { method: 'DELETE' })
        setSelection(current => { const next = { ...current }; delete next[row.id]; return next })
        if (page?.items.length === 1 && offset) changePage(-1)
        reload()
      },
    })
  }

  return {
    saving,
    confirmDialog: confirm.dialog,
    draftError,
    draftBusy,
    saveError,
    setSaveError,
    stale,
    busy,
    closeEditor,
    beginEdit,
    cancelDraft,
    saveDraft,
    updateRow,
    save,
    pickRelation,
    askUnlink,
    refreshEdit,
    askDelete,
  }
}
