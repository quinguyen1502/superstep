import { useEffect, useRef, useState, type CSSProperties, type KeyboardEvent, type MouseEventHandler, type RefObject } from 'react'
import { useTranslation } from 'react-i18next'
import { ChevronDown, CircleAlert, ExternalLink } from 'lucide-react'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Popover, PopoverAnchor, PopoverContent } from '@/components/ui/popover'
import { TableCell } from '@/components/ui/table'
import { datasetFormulaError, displayColumnValue, type CellValue, type DatasetColumn, type DatasetRow } from '@/lib/datasets'
import { cn } from '@/lib/utils'
import { DatasetValueField } from './dataset-fields'
import { CELL_BUTTON, CELL_RANGE_BACKGROUND, DIVIDER, inCellPreview, inDatasetCell, inEditorPopup, type GridCellCoord, type GridEdit, type GridSaveError } from './dataset-grid-shared'
import { DatasetRelationPicker } from './dataset-relation-picker'

function DatasetCellPreview({ anchor, content, value, className, onClose }: {
  anchor: RefObject<HTMLTableCellElement | null>
  content: RefObject<HTMLDivElement | null>
  value: string
  className: string
  onClose: () => void
}) {
  const [truncated, setTruncated] = useState(false)
  useEffect(() => {
    const label = anchor.current?.querySelector('[data-dataset-cell-label]')
    if (!label) return
    const observer = new ResizeObserver(() => setTruncated(label.scrollWidth > label.clientWidth))
    observer.observe(label)
    return () => observer.disconnect()
  }, [anchor, value])

  if (!truncated && !value.includes('\n')) return null
  return <Popover open onOpenChange={open => { if (!open) onClose() }}>
    <PopoverAnchor virtualRef={anchor} />
    <PopoverContent ref={content} data-dataset-cell-preview="" aria-hidden="true"
      // Overlap the focus outline at the join, including its 2px keyboard state.
      side="bottom" align="start" sideOffset={-2} collisionPadding={8} hideWhenDetached
      className={cn('max-h-[min(9rem,var(--radix-popover-content-available-height,9rem))] w-(--radix-popover-trigger-width) min-w-0 max-w-(--radix-popover-content-available-width) overflow-y-auto overscroll-contain rounded-none border border-foreground p-2 leading-normal wrap-anywhere whitespace-pre-wrap text-foreground shadow-none ring-0 data-[side=bottom]:border-t-0 data-[side=top]:border-b-0', className)}
      onOpenAutoFocus={event => event.preventDefault()}
      onCloseAutoFocus={event => event.preventDefault()}
      onInteractOutside={event => { if (event.target instanceof Node && anchor.current?.contains(event.target)) event.preventDefault() }}
      onMouseDown={event => event.preventDefault()}>
      {value}
    </PopoverContent>
  </Popover>
}

export function DatasetGridCell({
  datasetId,
  relationConfigEnabled,
  row,
  column,
  value,
  buttonId,
  editId,
  inlineEditor,
  previewContent,
  pinnedStyle,
  isPinned,
  isEditing,
  isSelected,
  isFocused,
  rangeSelected,
  isTabStop,
  cellEditable,
  hasDraft,
  busy,
  stale,
  edit,
  saveError,
  savingRef,
  linkedLabel,
  showPreview,
  onClearActive,
  onSetActive,
  onSetEdit,
  onClearFieldSaveError,
  onCloseEditor,
  onSave,
  onRefreshEdit,
  onReloadRelation,
  onPickRelation,
  onAskUnlink,
  onBeginEdit,
  onStartSelection,
  onExtendSelection,
  onCellKeyDown,
}: {
  datasetId: string
  relationConfigEnabled: boolean
  row: DatasetRow
  column: DatasetColumn
  value: CellValue
  buttonId: string
  editId: string
  inlineEditor: RefObject<HTMLFormElement | null>
  previewContent: RefObject<HTMLDivElement | null>
  pinnedStyle?: CSSProperties
  isPinned: boolean
  isEditing: boolean
  isSelected: boolean
  isFocused: boolean
  rangeSelected: boolean
  isTabStop: boolean
  cellEditable: boolean
  hasDraft: boolean
  busy: boolean
  stale: boolean
  edit: GridEdit | null
  saveError: GridSaveError | null
  savingRef: RefObject<boolean>
  linkedLabel: string | null | undefined
  showPreview: boolean
  onClearActive: () => void
  onSetActive: (coord: GridCellCoord) => void
  onSetEdit: (next: GridEdit) => void
  onClearFieldSaveError: () => void
  onCloseEditor: (restoreFocus?: boolean) => void
  onSave: (value: CellValue, restoreFocus?: boolean) => Promise<void>
  onRefreshEdit: () => Promise<void>
  onReloadRelation: () => void
  onPickRelation: (target: string) => Promise<void>
  onAskUnlink: () => void
  onBeginEdit: (row: DatasetRow, column: DatasetColumn) => void
  onStartSelection: MouseEventHandler<HTMLButtonElement>
  onExtendSelection: MouseEventHandler<HTMLButtonElement>
  onCellKeyDown: (event: KeyboardEvent<HTMLButtonElement>, row: DatasetRow, column: DatasetColumn) => void
}) {
  const { t } = useTranslation()
  const previewAnchor = useRef<HTMLTableCellElement>(null)
  const relationAnchor = useRef<HTMLTableCellElement>(null)
  const relation = column.kind === 'relation'
  const usesPicker = column.kind === 'boolean' || column.kind === 'select'
  const multiSelect = column.kind === 'multi_select'
  const display = relation && value !== null
    ? linkedLabel ?? t(linkedLabel === null ? 'dataset.relation.unavailable' : 'common.loading')
    : displayColumnValue(value, column, t('dataset.valueTrue'), t('dataset.valueFalse'))
  const reason = row.formula_errors?.[column.key]
  const diagnostic = reason ? datasetFormulaError(reason) : undefined
  const activePreview = showPreview && value !== null && !!display

  return <TableCell ref={relation && isEditing ? relationAnchor : isFocused ? previewAnchor : undefined} data-dataset-cell="" style={pinnedStyle} className={cn(DIVIDER, 'relative p-0 whitespace-normal',
    (isEditing && isSelected) || isFocused ? 'bg-muted outline-1 -outline-offset-1 outline-foreground has-[:focus-visible]:outline-2 has-[:focus-visible]:-outline-offset-2' : !rangeSelected && 'hover:bg-muted',
    rangeSelected && CELL_RANGE_BACKGROUND,
    isPinned && '!sticky z-10',
    isPinned && !isEditing && !isFocused && !rangeSelected && 'bg-background',
  )}>
    {isEditing && !relation && edit ? <form ref={inlineEditor} onFocus={event => {
      if (!isSelected && event.currentTarget.contains(event.target)) onSetActive({ row: row.id, column: column.key })
    }} onSubmit={event => {
      event.preventDefault()
      void onSave(edit.value)
    }} onKeyDown={event => {
      if (inEditorPopup(event.target)) return
      if (event.key === 'Tab' && (!event.currentTarget.checkValidity() || (saveError && !saveError.notice))) {
        const controls = Array.from(event.currentTarget.querySelectorAll<HTMLElement>('input, textarea, button'))
          .filter(control => control.tabIndex >= 0 && !control.matches(':disabled') && control.getClientRects().length)
        const first = controls[0]
        const last = controls.at(-1)
        if (event.target === (event.shiftKey ? first : last)) {
          event.preventDefault()
          const next = event.shiftKey ? last : first
          next?.focus()
        }
      }
      if (event.key === 'Enter' && (event.ctrlKey || event.metaKey) && event.target instanceof HTMLTextAreaElement
        && !event.nativeEvent.isComposing) {
        event.preventDefault()
        void onSave(edit.value)
      }
      if (event.key === 'Escape' && !busy && !event.nativeEvent.isComposing) { event.stopPropagation(); onCloseEditor() }
    }} onBlur={event => {
      const form = event.currentTarget
      if (form.contains(event.relatedTarget) || inEditorPopup(event.target) || inEditorPopup(event.relatedTarget)) return
      if (!form.checkValidity() || (saveError && !saveError.notice)) {
        requestAnimationFrame(() => {
          if (inlineEditor.current !== form || form.contains(document.activeElement)
            || inEditorPopup(document.activeElement)) return
          document.getElementById(editId)?.focus({ preventScroll: true })
        })
      } else if (!usesPicker && !multiSelect && !saveError) {
        void onSave(edit.value, false)
      }
    }}>
      <DatasetValueField id={editId} label={column.label} column={column} value={edit.value} focus inline openPicker disabled={busy}
        error={saveError?.notice ? undefined : saveError?.message}
        onPickerClose={usesPicker || multiSelect ? reason => {
          // A single-value picker can start saving before the menu closes.
          if (savingRef.current) return
          if (reason === 'escape') onCloseEditor()
          else if (!saveError) void onSave(edit.value, reason !== 'outside')
        } : undefined}
        onCalendarPick={column.kind === 'date' && !stale ? nextValue => { void onSave(nextValue) } : undefined}
        onChange={nextValue => {
          if (saveError?.field) onClearFieldSaveError()
          if (usesPicker && !stale) void onSave(nextValue)
          else onSetEdit({ ...edit, value: nextValue })
        }} />
      {saveError && !saveError.field && <div className="space-y-1 px-2 pb-2">
        {saveError.notice && <div role="status" className="text-xs wrap-anywhere text-muted-foreground">{saveError.message}</div>}
        {stale ? <Button type="button" variant="outline" size="sm" onClick={() => { void onRefreshEdit() }} disabled={busy}>{t('dataset.refreshEdit')}</Button>
          : <Button type="submit" variant="outline" size="sm" disabled={busy}>{t('common.save')}</Button>}
      </div>}
    </form> :
      <Button id={buttonId} variant="ghost" tabIndex={isTabStop ? 0 : -1}
        className={cn(CELL_BUTTON, 'absolute inset-0 h-full touch-manipulation px-2 font-normal focus-visible:border-transparent focus-visible:ring-0',
          column.kind === 'url' && value && 'pr-9', relation && cellEditable && isFocused && 'pe-9')}
        aria-label={t(cellEditable ? 'dataset.editCell' : 'dataset.readCell', { field: column.label, value: diagnostic ?? display })}
        title={diagnostic}
        aria-pressed={isFocused || rangeSelected}
        onMouseDown={onStartSelection}
        onMouseEnter={onExtendSelection}
        onFocus={() => { if (!hasDraft && (!saveError || saveError.notice)) onSetActive({ row: row.id, column: column.key }) }}
        onBlur={event => {
          if (!inDatasetCell(event.relatedTarget) && !inCellPreview(event.relatedTarget) && !inEditorPopup(event.relatedTarget)) onClearActive()
        }}
        onClick={() => { if (!hasDraft) onSetActive({ row: row.id, column: column.key }) }}
        onDoubleClick={() => onBeginEdit(row, column)}
        onKeyDown={event => onCellKeyDown(event, row, column)}>
        {diagnostic && <CircleAlert aria-hidden="true" className="text-destructive" />}
        <span data-dataset-cell-label="" className={cn('min-w-0 truncate', diagnostic && 'text-destructive', column.kind === 'select' && value !== null && 'rounded bg-muted px-1.5')}>{diagnostic || display || '—'}</span>
        {isFocused && cellEditable && (usesPicker || multiSelect) && <ChevronDown aria-hidden="true" className="ms-auto text-muted-foreground" />}
      </Button>
    }
    {relation && isFocused && cellEditable && <Button type="button" variant="ghost" size="icon-sm" tabIndex={-1}
      className="absolute inset-y-0 end-0 my-auto" aria-haspopup="dialog" aria-label={t('dataset.relation.chooseRow')}
      onClick={() => onBeginEdit(row, column)}><ChevronDown /></Button>}
    {relation && isEditing && edit && <Popover open onOpenChange={open => { if (!open && !savingRef.current) onCloseEditor(false) }}>
      <PopoverAnchor virtualRef={relationAnchor} />
      <PopoverContent data-dataset-editor-popup="" align="start" aria-label={t('dataset.relation.chooseRow')}
        className="max-h-(--radix-popover-content-available-height) max-w-[calc(100vw-1.5rem)] overflow-hidden"
        onCloseAutoFocus={event => event.preventDefault()}
        onEscapeKeyDown={event => {
          event.preventDefault()
          if (!savingRef.current) onCloseEditor()
        }}
        onInteractOutside={event => { if (savingRef.current) event.preventDefault() }}>
        {saveError && <Alert variant="destructive"><AlertDescription>{saveError.message}</AlertDescription></Alert>}
        {stale ? <Button type="button" variant="outline" onClick={onReloadRelation}>{t('dataset.refreshEdit')}</Button>
          : relationConfigEnabled ? <DatasetRelationPicker dataset={{ id: datasetId, revision: edit.schemaRevision }}
            field={column.key} value={typeof value === 'string' ? value : null} busy={busy} onPick={choice => { void onPickRelation(choice.id) }}>
            {value !== null && <Button type="button" variant="ghost" className="text-destructive" size="sm" disabled={busy}
              onClick={onAskUnlink}>{t('dataset.relation.unlink')}</Button>}
          </DatasetRelationPicker> : <Button type="button" variant="ghost" className="text-destructive" size="sm"
            onClick={onAskUnlink}>{t('dataset.relation.unlink')}</Button>}
      </PopoverContent>
    </Popover>}
    {activePreview && <DatasetCellPreview anchor={previewAnchor} content={previewContent} value={display}
      className={rangeSelected ? CELL_RANGE_BACKGROUND : 'bg-muted'} onClose={onClearActive} />}
    {!isEditing && column.kind === 'url' && typeof value === 'string' && /^https?:\/\//i.test(value) &&
      <Button asChild variant="ghost" size="icon-sm" className="absolute inset-y-0 right-0 my-auto">
        <a href={value} target="_blank" rel="noopener noreferrer" aria-label={t('dataset.openUrl', { column: column.label })}><ExternalLink /></a>
      </Button>}
  </TableCell>
}
