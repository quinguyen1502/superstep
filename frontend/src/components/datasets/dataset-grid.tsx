import { Fragment, useEffect, useId, useRef, useState, type CSSProperties, type KeyboardEvent } from 'react'
import { useTranslation } from 'react-i18next'
import {
  cellSelectionFeature, columnGroupingFeature, columnOrderingFeature, columnPinningFeature, columnResizingFeature, columnSizingFeature,
  columnVisibilityFeature, rowExpandingFeature, rowPaginationFeature, rowSelectionFeature, rowSortingFeature,
  tableFeatures, useTable, type ExpandedState, type PaginationState, type RowSelectionState, type SortingState, type Updater,
} from '@tanstack/react-table'
import { defaultRangeExtractor, useVirtualizer } from '@tanstack/react-virtual'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Checkbox } from '@/components/ui/checkbox'
import { Table, TableBody, TableCell, TableRow } from '@/components/ui/table'
import { DATASET_QUERY_LIMIT, datasetUrl, displayValue, emptyDatasetFilters, type CellValue, type Dataset, type DatasetFilters, type DatasetKind, type DatasetRow } from '@/lib/datasets'
import type { DatasetBatchRow } from '@/lib/dataset-clipboard'
import { cn } from '@/lib/utils'
import { useShortcuts } from '@/lib/use-shortcuts'
import { DatasetActionsMenu } from './dataset-actions-menu'
import { DatasetRowDialog } from './dataset-dialogs'
import { DatasetGridCell } from './dataset-grid-cell'
import { DatasetGridDraftRow } from './dataset-grid-draft-row'
import { DatasetGridFooter, DatasetPastePreviewDialog } from './dataset-grid-footer'
import { DatasetGridGroupRow, DatasetGridHeader } from './dataset-grid-header'
import {
  canEditDatasetCell, DATASET_EDIT_SHORTCUTS, DATASET_VIEW_SHORTCUTS, DIRECTIONS, DIVIDER, GROUP_PAGE_SIZE, groupKey, HEIGHTS,
  inCellPreview, inDatasetCell, inEditorPopup, MAX_COLUMN_WIDTH, MIN_COLUMN_WIDTH, MOVEMENT, NO_ROWS, ROW_ACTIONS, ROW_ID_WIDTH,
  ROW_INDEX, ROW_NUMBER_WIDTH, SHORTCUT_HELP, type GridCellCoord, type GridEdit,
} from './dataset-grid-shared'
import { DatasetGridToolbar } from './dataset-grid-toolbar'
import { useDatasetGridClipboard } from './use-dataset-grid-clipboard'
import { useDatasetGridEditor } from './use-dataset-grid-editor'
import { useDatasetGridLayout } from './use-dataset-grid-layout'
import { useDatasetGridSnapshot } from './use-dataset-grid-snapshot'
import { useDatasetRelationLabels } from './use-dataset-relations'

const features = tableFeatures({
  cellSelectionFeature, columnGroupingFeature, columnOrderingFeature, columnPinningFeature, columnSizingFeature, columnResizingFeature,
  columnVisibilityFeature, rowExpandingFeature, rowPaginationFeature, rowSelectionFeature, rowSortingFeature,
})

export function DatasetGrid({ dataset, editable, reloadDataset, readDataset, onAccessLost, initialFilters, viewOnlyId }: {
  dataset: Dataset
  editable: boolean
  viewOnlyId?: string
  reloadDataset: () => void
  readDataset: (id: string, signal: AbortSignal) => Promise<Dataset>
  onAccessLost: () => void
  initialFilters?: DatasetFilters
}) {
  const { t } = useTranslation()
  const editId = useId()
  const addButton = useRef<HTMLButtonElement>(null)
  const gridViewport = useRef<HTMLDivElement>(null)
  const gridFooter = useRef<HTMLDivElement>(null)
  const draftRow = useRef<HTMLTableRowElement>(null)
  const inlineEditor = useRef<HTMLFormElement>(null)
  const previewContent = useRef<HTMLDivElement>(null)
  const [selectingCells, setSelectingCells] = useState(false)
  const [batchBusy, setBatchBusy] = useState(false)
  const [pastePreview, setPastePreview] = useState<{ updates: DatasetBatchRow[]; append: Record<string, CellValue>[] } | null>(null)
  const [notice, setNotice] = useState('')
  const [search, setSearch] = useState('')
  const [searchText, setSearchText] = useState('')
  const [filters, setFilters] = useState<DatasetFilters>(initialFilters ?? emptyDatasetFilters())
  const [sorting, setSorting] = useState<SortingState>([])
  const [offsets, setOffsets] = useState([0])
  const [pagination, setPagination] = useState<PaginationState>({ pageIndex: 0, pageSize: 50 })
  const [selection, setSelection] = useState<RowSelectionState>({})
  const [expanded, setExpanded] = useState<ExpandedState>({})
  const selectedGroup = expanded === true ? undefined : Object.keys(expanded).find(key => expanded[key])
  const [groupOffset, setGroupOffset] = useState(0)
  const [active, setActive] = useState<GridCellCoord | null>(null)
  const [draft, setDraft] = useState<Record<string, CellValue> | null>(null)
  const [edit, setEdit] = useState<GridEdit | null>(null)
  const [rowDetails, setRowDetails] = useState<DatasetRow | null>(null)
  const [shortcutsOpen, setShortcutsOpen] = useState(false)
  const editing = !!edit || !!draft || !!rowDetails || !!pastePreview || batchBusy
  useShortcuts({ cheatsheet: () => {
    if (editing) return false
    setShortcutsOpen(true)
  } }, SHORTCUT_HELP)
  const pageIndex = pagination.pageIndex
  const offset = offsets[pageIndex] ?? 0
  const url = `${datasetUrl(dataset.id)}/rows`
  const cellId = (row: string, column: string) => `${editId}-cell-${row}-${column}`
  const rowActionId = (row: string) => `${editId}-actions-${row}`
  const format = (value: CellValue, kind: DatasetKind) => displayValue(value, t('dataset.valueTrue'), t('dataset.valueFalse'), kind)
  const heading = (key: string) => dataset.columns.find(column => column.key === key)

  const gridLayout = useDatasetGridLayout({ dataset, addingRow: !!draft, gridViewport, gridFooter })
  const {
    columnOrder, columnSizing, setColumnSizing, setColumnVisibility, pinning, setPinning, rowHeight, setRowHeight,
    summaryOperations, setSummaryOperations, showSummaries, setShowSummaries, grouping, setGrouping, groupColumn,
    headerHeight, layout, moveColumn,
  } = gridLayout

  const snapshot = useDatasetGridSnapshot({
    dataset, url, editing, layoutFields: layout.fields, summaryOperations, showSummaries, filters, search, sorting,
    groupColumn, selectedGroup, groupOffset, setGroupOffset, setExpanded, pagination, setPagination, offset,
    readDataset, reloadDataset, onAccessLost, active, cellId, gridViewport, rowHeight,
  })
  const {
    live, snapshotError, snapshotKey, refresh, page, setPage, setAutoPage, displayPage, loadError,
    summaryColumns, currentSummary, currentSummaryError, groups, groupError, reload, clearAutoPages, loadMoreOnScroll,
  } = snapshot

  // oxlint-disable-next-line react/incompatible-library -- The table instance stays within this component.
  const table = useTable({
    features, autoResetCellSelection: false,
    data: displayPage?.items ?? NO_ROWS, columns: layout.columns, getRowId: row => row.id,
    manualSorting: true, manualPagination: true, manualGrouping: true, manualExpanding: true, groupedColumnMode: false,
    rowCount: page?.total, maxMultiSortColCount: DATASET_QUERY_LIMIT,
    defaultColumn: { minSize: MIN_COLUMN_WIDTH, maxSize: MAX_COLUMN_WIDTH },
    state: { pagination, sorting, grouping, expanded, rowSelection: selection, columnOrder, columnVisibility: layout.visibility, columnSizing, columnPinning: pinning },
    onPaginationChange: setPagination, onGroupingChange: setGrouping, onExpandedChange: setExpanded,
    onRowSelectionChange: setSelection, onSortingChange: changeSorting,
    onColumnVisibilityChange: updater => setColumnVisibility(typeof updater === 'function' ? updater(layout.visibility) : updater),
    onColumnSizingChange: setColumnSizing, onColumnPinningChange: setPinning,
  })

  const rows = table.getRowModel().rows
  const scrollViewport = () => gridViewport.current?.querySelector<HTMLDivElement>('[data-slot="table-container"]') ?? null
  const useVirtualRows = !groupColumn && rows.length > 25
  const virtualizer = useVirtualizer({
    count: useVirtualRows ? rows.length : 0,
    getScrollElement: scrollViewport,
    estimateSize: () => HEIGHTS[rowHeight],
    scrollMargin: headerHeight,
    overscan: 8,
    getItemKey: index => rows[index]?.id ?? index,
    rangeExtractor: range => {
      const indices = defaultRangeExtractor(range)
      const current = rows.findIndex(row => row.id === (edit?.row.id ?? active?.row))
      return current < 0 || indices.includes(current) ? indices : [...indices, current].sort((a, b) => a - b)
    },
  })
  const virtualRows = virtualizer.getVirtualItems()
  const relationRows = useVirtualRows ? virtualRows.flatMap(item => rows[item.index] ? [rows[item.index].original] : [])
    : displayPage?.items ?? NO_ROWS
  const relationLabels = useDatasetRelationLabels(dataset, layout.fields, relationRows, `${snapshotKey}:${refresh}`)
  const pinnedStyle = (column: (ReturnType<typeof table.getVisibleLeafColumns>)[number]): CSSProperties | undefined =>
    column.getIsPinned() === 'start' ? { insetInlineStart: ROW_NUMBER_WIDTH + column.getStart('start') } : undefined
  const orderedVisible = [...table.getStartVisibleLeafColumns(), ...table.getCenterVisibleLeafColumns(), ...table.getEndVisibleLeafColumns()]
  const selectedCount = rows.filter(row => row.getIsSelected()).length
  const selectedCell = active && rows.some(row => row.id === active.row) && layout.fields.some(column => column.key === active.column) ? active : null
  const showCellPreview = !editing && !selectingCells && selectedCell && table.getSelectedCellCount() <= 1
  const tabStop = selectedCell ?? { row: rows[virtualRows[0]?.index ?? 0]?.id, column: orderedVisible[0]?.id }

  const clipboard = useDatasetGridClipboard({
    url, schemaRevision: dataset.revision, editable, editing, blocked: !!(edit || draft || rowDetails),
    setBatchBusy, setPastePreview, rows, orderedVisible, offset,
    hasNextOffset: displayPage?.next_offset != null,
    hasActiveQuery: !!(search || filters.children.length || groupColumn || sorting.length),
    heading, reload, setNotice,
    getSelectedCellRangesData: () => table.getSelectedCellRangesData(),
    getFocusedCell: () => table.getFocusedCell(),
    getCellSelectionBounds: () => table.getCellSelectionBounds(),
  })

  const editor = useDatasetGridEditor({
    dataset, url, editable, editing, editId, edit, setEdit, draft, setDraft, addButton, draftRow,
    offset, page, setPage, setAutoPage, setSelection, relationLabels, cellId, format,
    reloadDataset, reload, setActive, setNotice, changePage,
  })
  const { saveError, setSaveError, stale, busy, saving } = editor

  useEffect(() => {
    function keepInvalidEditorFocused(event: MouseEvent) {
      const form = inlineEditor.current
      const target = event.target
      if (!form || !(target instanceof Node) || form.contains(target) || inEditorPopup(target)) return false
      const invalid = !form.checkValidity() || (saveError && !saveError.notice)
      if (!invalid) return false
      event.preventDefault()
      event.stopPropagation()
      document.getElementById(editId)?.focus({ preventScroll: true })
      return true
    }

    function clearOutsideCell(event: PointerEvent) {
      if (keepInvalidEditorFocused(event)) return
      const target = event.target
      if (target instanceof Element && (inEditorPopup(target) || inCellPreview(target)
        || target.closest('[data-dataset-clipboard]')
        || (gridViewport.current?.contains(target) && inDatasetCell(target)))) return
      setActive(null)
      if (table.getFocusedCell()) table.resetCellSelection(true)
    }
    const endCellSelection = () => setSelectingCells(false)
    document.addEventListener('pointerdown', clearOutsideCell, true)
    document.addEventListener('click', keepInvalidEditorFocused, true)
    document.addEventListener('mouseup', endCellSelection)
    window.addEventListener('blur', endCellSelection)
    return () => {
      document.removeEventListener('pointerdown', clearOutsideCell, true)
      document.removeEventListener('click', keepInvalidEditorFocused, true)
      document.removeEventListener('mouseup', endCellSelection)
      window.removeEventListener('blur', endCellSelection)
    }
  }, [table, editId, saveError])

  function resetPaging() {
    clearAutoPages()
    setOffsets([0])
    setPagination(current => ({ ...current, pageIndex: 0 }))
  }

  function changePage(direction: -1 | 1) {
    const nextOffset = displayPage?.next_offset
    if (direction === 1 && nextOffset == null) return
    clearAutoPages()
    setSelection({})
    if (direction === 1) setOffsets([...offsets.slice(0, pagination.pageIndex + 1), nextOffset!])
    table.setPageIndex(pagination.pageIndex + direction)
    setPage(null)
  }

  function changeSorting(updater: Updater<SortingState>) {
    if (edit || draft) return
    const next = typeof updater === 'function' ? updater(sorting) : updater
    if (next.length === sorting.length && next.every((rule, index) => rule.id === sorting[index].id && rule.desc === sorting[index].desc)) return
    setSorting(next); setSelection({}); resetPaging(); setPage(null)
  }

  useEffect(() => {
    const next = searchText.trim()
    if (editing || next === search) return
    const timer = window.setTimeout(() => {
      setSearch(next)
      if (groupColumn) { setExpanded({}); setGroupOffset(0); setPage(null) }
      resetPaging()
      setSelection({})
    }, 250)
    return () => window.clearTimeout(timer)
  }, [editing, groupColumn, search, searchText])

  function applyFilters(next: DatasetFilters) {
    if (edit || draft) return
    resetPaging(); setSelection({}); setFilters(next)
    if (groupColumn) { setExpanded({}); setGroupOffset(0); setPage(null) }
    reload()
  }

  function handleCellKey(event: KeyboardEvent<HTMLButtonElement>, row: DatasetRow, column: typeof dataset.columns[number]) {
    const primary = event.ctrlKey || event.metaKey
    if (!primary && !event.shiftKey && !event.altKey && (event.key === 'PageDown' || event.key === 'PageUp')) {
      const preview = previewContent.current
      if (preview && preview.scrollHeight > preview.clientHeight) {
        event.preventDefault()
        preview.scrollBy({ top: event.key === 'PageDown' ? preview.clientHeight : -preview.clientHeight })
        return
      }
    }
    if (primary && !event.shiftKey && ['d', 'r', 'z'].includes(event.key.toLowerCase())) {
      if (!editable) return
      event.preventDefault()
      const key = event.key.toLowerCase()
      if (key === 'z') clipboard.undoBatch()
      else clipboard.fill(key === 'd' ? 'down' : 'right')
      return
    }
    if (event.key === 'Enter' || event.key === 'F2') {
      if (editable) { event.preventDefault(); editor.beginEdit(row, column) }
      return
    }
    const movement = MOVEMENT[event.key]
    if (!movement || edit || draft) return
    event.preventDefault()
    if (event.shiftKey) {
      if (!table.getFocusedCell()) table.selectCellRange({ anchorRowId: row.id, anchorColumnId: column.key, focusRowId: row.id, focusColumnId: column.key })
      table.extendCellSelection(DIRECTIONS[event.key])
      return
    }
    const currentRowIndex = rows.findIndex(item => item.id === row.id)
    const columnIndex = orderedVisible.findIndex(item => item.id === column.key)
    const nextRow = rows[currentRowIndex + movement[0]]
    const nextColumn = orderedVisible[columnIndex + movement[1]]
    if (!nextRow || !nextColumn) return
    table.selectCellRange({ anchorRowId: nextRow.id, anchorColumnId: nextColumn.id, focusRowId: nextRow.id, focusColumnId: nextColumn.id })
    const target = cellId(nextRow.id, nextColumn.id)
    if (document.getElementById(target)) document.getElementById(target)?.focus()
    else if (useVirtualRows) {
      virtualizer.scrollToIndex(currentRowIndex + movement[0])
      requestAnimationFrame(() => requestAnimationFrame(() => document.getElementById(target)?.focus()))
    }
  }

  const span = 1 + layout.fields.length + Number(layout.showRowId) + 1
  const headerItems = [...table.getStartFlatHeaders(), ...table.getCenterFlatHeaders(), ...table.getEndFlatHeaders()].map(header => {
    const column = heading(header.column.id)!
    return {
      id: header.id, column, direction: header.column.getIsSorted(), priority: header.column.getSortIndex(),
      isPinned: !!header.column.getIsPinned(), pinnedStyle: pinnedStyle(header.column), size: header.getSize(),
      isResizing: header.column.getIsResizing(), deltaOffset: table.state.columnResizing.deltaOffset,
      onToggleSorting: header.column.getToggleSortingHandler(), onResizeStart: header.getResizeHandler(),
      onResetSize: () => header.column.resetSize(),
      onStepResize: (delta: number) => {
        const width = Math.min(MAX_COLUMN_WIDTH, Math.max(MIN_COLUMN_WIDTH, header.getSize() + delta))
        table.setColumnSizing(current => ({ ...current, [column.key]: width }))
      },
    }
  })
  const summaryItems = orderedVisible.map(visible => ({
    id: visible.id, column: layout.fields.find(field => field.key === visible.id),
    isPinned: visible.getIsPinned() === 'start', pinnedStyle: pinnedStyle(visible),
  }))

  function renderRow(row: (typeof rows)[number], index: number) {
    // ui-class-ok: The selected row height controls spacing on data cells.
    return <TableRow key={row.id} data-testid="dataset-row" data-state={row.getIsSelected() ? 'selected' : undefined}
      className="group/row [&>td]:py-0" data-index={index} ref={useVirtualRows ? virtualizer.measureElement : undefined}
      style={{ height: HEIGHTS[rowHeight] }}>
      <TableCell className={cn(ROW_INDEX, 'p-0 group-hover/row:bg-muted group-data-[state=selected]/row:bg-muted')}><label className="grid absolute inset-0 cursor-pointer place-items-center">
        <Checkbox aria-label={t('dataset.selectRow', { row: offset + index + 1 })} checked={row.getIsSelected()}
          className="col-start-1 row-start-1 opacity-0 group-hover/row:opacity-100 group-has-[:focus-visible]/row:opacity-100 data-[state=checked]:opacity-100"
          onCheckedChange={checked => row.toggleSelected(checked === true)} />
        <span aria-hidden="true" data-testid="dataset-row-number" className={cn(
          'pointer-events-none col-start-1 row-start-1 text-xs tabular-nums text-muted-foreground group-hover/row:opacity-0 group-has-[:focus-visible]/row:opacity-0',
          row.getIsSelected() && 'opacity-0',
        )}>{offset + index + 1}</span>
      </label></TableCell>
      {layout.showRowId && <TableCell className={cn(DIVIDER, 'truncate font-mono text-xs text-muted-foreground')} title={row.id}>{row.id}</TableCell>}
      {row.getVisibleCells().map(cell => {
        const column = heading(cell.column.id)!
        const value = (cell.getValue() as CellValue | undefined) ?? null
        const isEditing = edit?.row.id === row.id && edit.column.key === column.key
        const isSelected = selectedCell?.row === row.id && selectedCell.column === column.key
        const isFocused = !editing && isSelected
        return <DatasetGridCell key={cell.id} datasetId={dataset.id} relationConfigEnabled={!!dataset.relation_config_enabled}
          row={row.original} column={column} value={value} buttonId={cellId(row.id, column.key)} editId={editId}
          inlineEditor={inlineEditor} previewContent={previewContent} pinnedStyle={pinnedStyle(cell.column)}
          isPinned={!!cell.column.getIsPinned()} isEditing={isEditing} isSelected={isSelected} isFocused={isFocused}
          rangeSelected={!editing && cell.getIsSelected()}
          isTabStop={!editing && tabStop.row === row.id && tabStop.column === column.key}
          cellEditable={canEditDatasetCell(dataset, column, value, editable)}
          hasDraft={!!draft} busy={busy} stale={stale} edit={edit} saveError={saveError} savingRef={saving}
          linkedLabel={column.kind === 'relation' && typeof value === 'string' ? relationLabels[column.key]?.[value] : undefined}
          showPreview={isFocused && !!showCellPreview} onClearActive={() => setActive(null)} onSetActive={setActive}
          onSetEdit={setEdit} onClearFieldSaveError={() => { if (saveError?.field) setSaveError(null) }}
          onCloseEditor={editor.closeEditor} onSave={editor.save} onRefreshEdit={editor.refreshEdit}
          onReloadRelation={() => { editor.closeEditor(); reloadDataset(); reload() }} onPickRelation={editor.pickRelation}
          onAskUnlink={editor.askUnlink} onBeginEdit={editor.beginEdit}
          onStartSelection={event => {
            if (!editing && event.button === 0) { setSelectingCells(true); cell.getSelectionStartHandler()(event) }
          }}
          onExtendSelection={event => { if (!editing) cell.getSelectionExtendHandler()(event) }}
          onCellKeyDown={handleCellKey} />
      })}
      <TableCell className={cn(ROW_ACTIONS, 'group-hover/row:bg-muted group-data-[state=selected]/row:bg-muted')}>
        <DatasetActionsMenu label={t('dataset.rowActions', { row: offset + index + 1 })} triggerId={rowActionId(row.id)}
          disabled={!!edit || !!draft}
          view={{ label: t(editable ? 'dataset.viewEditRow' : 'dataset.viewRow'), onSelect: () => setRowDetails(row.original) }}
          remove={{ label: t('dataset.deleteRow'), onSelect: () => editor.askDelete(row.original), disabled: !editable }} />
      </TableCell>
    </TableRow>
  }

  return <div>
    <DatasetGridToolbar
      dataset={dataset} editId={editId} editable={editable} editing={editing} viewOnlyId={viewOnlyId} addButton={addButton}
      shortcuts={editable ? DATASET_EDIT_SHORTCUTS : DATASET_VIEW_SHORTCUTS} shortcutsOpen={shortcutsOpen} onShortcutsOpenChange={setShortcutsOpen}
      rowHeight={rowHeight} onRowHeightChange={value => { setRowHeight(value); virtualizer.measure() }}
      pinningCount={pinning.start?.length ?? 0} orderedVisibleCount={orderedVisible.length}
      onPinColumnsChange={count => table.setColumnPinning({ start: orderedVisible.slice(0, count).map(column => column.id), end: [] })}
      groupColumn={groupColumn} onGroupChange={field => {
        table.setGrouping(field === '$none' ? [] : [field]); table.setExpanded({}); setGroupOffset(0); setSelection({}); resetPaging(); setPage(null)
      }}
      showSummaries={showSummaries} onToggleSummaries={() => setShowSummaries(value => !value)}
      filters={filters} sorting={sorting} onFilters={applyFilters} onSorting={changeSorting}
      orderedFields={layout.orderedFields} visibleColumnKeys={new Set(layout.fields.map(column => column.key))}
      onMoveColumn={moveColumn} onToggleColumnVisibility={(key, visible) => table.getColumn(key)?.toggleVisibility(visible)}
      searchText={searchText} onSearchTextChange={setSearchText} selectedCellCount={table.getSelectedCellCount()}
      canPaste={editable && !!table.getFocusedCell()} canUndo={clipboard.canUndo}
      onCopy={() => clipboard.copyRanges()} onPaste={() => {
        void navigator.clipboard.readText().then(clipboard.pasteText).catch(clipboard.reportPermissionError)
      }}
      onFillDown={() => clipboard.fill('down')} onFillRight={() => clipboard.fill('right')} onUndo={clipboard.undoBatch}
      onAddRow={() => { setActive(null); setDraft(Object.fromEntries(dataset.columns.map(column => [column.key, column.default]))); setNotice('') }}
    />
    {loadError && <Alert variant="destructive"><AlertDescription>{loadError}<Button variant="outline" onClick={reload}>{t('common.retry')}</Button></AlertDescription></Alert>}
    {clipboard.batchError && <Alert variant="destructive"><AlertDescription>{clipboard.batchError}</AlertDescription></Alert>}
    <div ref={gridViewport} onCopy={event => { if (!editing) clipboard.copyRanges(event) }} onPaste={event => {
      if (editable && !editing && table.getFocusedCell()) {
        event.preventDefault()
        clipboard.pasteText(event.clipboardData.getData('text/plain'))
      }
    }} onScrollCapture={() => loadMoreOnScroll(useVirtualRows)} className="border-t [&>[data-slot=table-container]]:max-h-[max(12rem,var(--dataset-scroll-height,100dvh))] max-md:[&>[data-slot=table-container]]:max-h-[max(60dvh,var(--dataset-scroll-height,100dvh))] [&>[data-slot=table-container]]:overflow-auto">
      <Table aria-label={t('dataset.gridView')} aria-busy={groupColumn ? !groups && !groupError : !page && !loadError}
        className="table-fixed border-separate border-spacing-0 [&_tr:not([aria-hidden=true])>:is(td,th)]:border-b [&_tbody>tr:last-child>:is(td,th)]:border-b-0" style={{ width: layout.width }}>
        <colgroup>
          <col style={{ width: ROW_NUMBER_WIDTH }} />
          {layout.showRowId && <col style={{ width: ROW_ID_WIDTH }} />}
          {orderedVisible.map(column => <col key={column.id} style={{ width: column.getSize() }} />)}
          <col />
        </colgroup>
        <DatasetGridHeader headers={headerItems} summaryItems={summaryItems} showRowId={layout.showRowId} span={span}
          hasRows={!!rows.length} allRowsSelected={table.getIsAllRowsSelected()} someRowsSelected={table.getIsSomeRowsSelected()}
          onToggleAllRowsSelected={checked => table.toggleAllRowsSelected(checked)} sortingCount={sorting.length}
          sortBlocked={!!edit || !!draft} editing={editing} showSummaries={showSummaries} summaryColumns={summaryColumns}
          currentSummary={currentSummary} currentSummaryError={currentSummaryError}
          onSummaryOperationChange={(columnKey, operation) => setSummaryOperations(current => ({ ...current, [columnKey]: operation }))} />
        <TableBody>
          {draft && <DatasetGridDraftRow draftRow={draftRow} editId={editId} fields={layout.fields} showRowId={layout.showRowId}
            span={span} draft={draft} draftBusy={editor.draftBusy} draftError={editor.draftError}
            onChangeDraftValue={(columnKey, value) => setDraft(current => current && ({ ...current, [columnKey]: value }))}
            onSaveDraft={editor.saveDraft} onCancelDraft={editor.cancelDraft} />}
          {groupColumn && (!groups || !groups.groups.length) && <TableRow><TableCell colSpan={span} className="text-muted-foreground">
            {groupError ? <Alert variant="destructive"><AlertDescription>{groupError}
              <Button variant="outline" onClick={reload}>{t('common.retry')}</Button>
            </AlertDescription></Alert> : groups ? t('dataset.noRows') : t('common.loading')}
          </TableCell></TableRow>}
          {!groupColumn && !draft && !page?.items.length && <TableRow><TableCell colSpan={span} className="text-muted-foreground">
            {loadError ? t('dataset.rowsUnavailable') : page ? t('dataset.noRows') : t('common.loading')}
          </TableCell></TableRow>}
          {groupColumn ? groups?.groups.map(group => {
            const key = groupKey(group.group)
            const open = selectedGroup === key
            return <Fragment key={key}>
              <DatasetGridGroupRow group={group} columnKind={groupColumn.kind} open={open} span={span} editing={editing}
                showSummaries={showSummaries} fields={layout.fields} summaryColumns={summaryColumns} format={format}
                onToggle={() => { table.setExpanded(open ? {} : { [key]: true }); resetPaging(); setSelection({}); setPage(null) }} />
              {open && rows.map(renderRow)}
            </Fragment>
          }) : useVirtualRows ? <>
            {virtualRows.map((item, index) => {
              const gap = item.start - (virtualRows[index - 1]?.end ?? headerHeight)
              return <Fragment key={item.key}>
                {gap > 0 && <TableRow aria-hidden="true"><TableCell colSpan={span} style={{ height: gap }} className="border-0 p-0" /></TableRow>}
                {renderRow(rows[item.index], item.index)}
              </Fragment>
            })}
            <TableRow aria-hidden="true"><TableCell colSpan={span}
              style={{ height: Math.max(0, virtualizer.getTotalSize() - ((virtualRows.at(-1)?.end ?? headerHeight) - headerHeight)) }} className="border-0 p-0" /></TableRow>
          </> : rows.map(renderRow)}
        </TableBody>
      </Table>
    </div>
    <DatasetGridFooter gridFooter={gridFooter} page={page} displayPage={displayPage} rowsLength={rows.length} offset={offset}
      selectedCount={selectedCount} isEditingCell={!!edit} editable={editable} editing={editing} grouped={!!groupColumn}
      groupOffset={groupOffset} groupsNextOffset={groups?.next_offset}
      onPreviousGroups={() => { setGroupOffset(current => Math.max(0, current - GROUP_PAGE_SIZE)); table.setExpanded({}); setPage(null); setSelection({}); resetPaging() }}
      onNextGroups={() => { if (groups?.next_offset == null) return; setGroupOffset(groups.next_offset); table.setExpanded({}); setPage(null); setSelection({}); resetPaging() }}
      delayed={live.delayed || snapshotError} notice={notice} pageSize={pagination.pageSize} pageIndex={pagination.pageIndex}
      onPageSizeChange={size => { clearAutoPages(); setOffsets([0]); setSelection({}); setPage(null); table.setPagination({ pageIndex: 0, pageSize: size }) }}
      onChangePage={changePage} />
    {rowDetails && <DatasetRowDialog dataset={dataset} row={rowDetails} editable={editable} triggerId={rowActionId(rowDetails.id)}
      onClose={() => setRowDetails(null)} onReload={() => { reloadDataset(); reload() }}
      onSave={async (row, values, schemaRevision) => {
        await editor.updateRow(row, values, schemaRevision); setRowDetails(null); setNotice(t('dataset.rowSaved'))
      }} />}
    {pastePreview && <DatasetPastePreviewDialog preview={pastePreview} onClose={() => setPastePreview(null)}
      onConfirm={() => { void clipboard.applyBatch(pastePreview.updates, false, pastePreview.append); setPastePreview(null) }} />}
    {editor.confirmDialog}
  </div>
}
