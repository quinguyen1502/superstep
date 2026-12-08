import type { CSSProperties, MouseEventHandler, TouchEventHandler } from 'react'
import { useTranslation } from 'react-i18next'
import { ArrowDown, ArrowUp, ArrowUpDown, ChevronDown, ChevronRight } from 'lucide-react'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Checkbox } from '@/components/ui/checkbox'
import { TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { displayColumnValue, type CellValue, type DatasetColumn, type DatasetColumnSummaries, type DatasetKind, type DatasetRowGroup, type DatasetSummaryFunction, type DatasetSummaryResult } from '@/lib/datasets'
import { cn } from '@/lib/utils'
import { DatasetUniqueBadge } from './dataset-column-controls'
import { DatasetColumnSummary } from './dataset-column-summary'
import { DatasetFieldIcon } from './dataset-field-icon'
import { CELL_BUTTON, DIVIDER, MAX_COLUMN_WIDTH, MIN_COLUMN_WIDTH, ROW_ACTIONS, ROW_INDEX } from './dataset-grid-shared'

export type DatasetGridHeaderItem = {
  id: string
  column: DatasetColumn
  direction: false | 'asc' | 'desc'
  priority: number
  isPinned: boolean
  pinnedStyle?: CSSProperties
  size: number
  isResizing: boolean
  deltaOffset?: number | null
  onToggleSorting?: MouseEventHandler<HTMLButtonElement>
  onResizeStart?: MouseEventHandler<HTMLDivElement> & TouchEventHandler<HTMLDivElement>
  onResetSize: () => void
  onStepResize: (delta: number) => void
}

export type DatasetGridSummaryColumnItem = {
  id: string
  column?: DatasetColumn
  isPinned: boolean
  pinnedStyle?: CSSProperties
}

export function DatasetGridHeader({
  headers,
  summaryItems,
  showRowId,
  span,
  hasRows,
  allRowsSelected,
  someRowsSelected,
  onToggleAllRowsSelected,
  sortingCount,
  sortBlocked,
  editing,
  showSummaries,
  summaryColumns,
  currentSummary,
  currentSummaryError,
  onSummaryOperationChange,
}: {
  headers: DatasetGridHeaderItem[]
  summaryItems: DatasetGridSummaryColumnItem[]
  showRowId: boolean
  span: number
  hasRows: boolean
  allRowsSelected: boolean
  someRowsSelected: boolean
  onToggleAllRowsSelected: (checked: boolean) => void
  sortingCount: number
  sortBlocked: boolean
  editing: boolean
  showSummaries: boolean
  summaryColumns: DatasetColumnSummaries
  currentSummary: DatasetSummaryResult | null
  currentSummaryError: string | null
  onSummaryOperationChange: (columnKey: string, operation: DatasetSummaryFunction | undefined) => void
}) {
  const { t } = useTranslation()

  return <TableHeader className="bg-muted/50"><TableRow className="hover:bg-transparent">
    <TableHead scope="col" className={cn(ROW_INDEX, 'bg-muted p-0')}><div className="grid place-items-center"><Checkbox aria-label={t('dataset.selectVisibleRows')}
      disabled={!hasRows} checked={allRowsSelected || (someRowsSelected ? 'indeterminate' : false)}
      onCheckedChange={checked => onToggleAllRowsSelected(checked === true)} /></div></TableHead>
    {showRowId && <TableHead scope="col" className={DIVIDER}>{t('dataset.rowId')}</TableHead>}
    {headers.map(header => {
      const { column, direction, priority } = header
      const Icon = direction === 'asc' ? ArrowUp : direction === 'desc' ? ArrowDown : ArrowUpDown
      return <TableHead key={header.id} scope="col" style={header.pinnedStyle}
        className={cn(DIVIDER, 'relative p-0 hover:bg-muted', header.isPinned && '!sticky z-10 bg-muted')}
        aria-sort={priority === 0 && direction ? (direction === 'asc' ? 'ascending' : 'descending') : undefined}>
        <Button variant="ghost" size="sm" className={cn(CELL_BUTTON, 'absolute inset-y-0 left-0 right-2 h-full gap-1 px-2')}
          onClick={header.onToggleSorting} disabled={sortBlocked}>
          <DatasetFieldIcon kind={column.formula ? 'formula' : column.kind} />
          <span className="relative top-px min-w-0 truncate leading-none" title={column.label}>{column.label}</span>
          {column.unique && <DatasetUniqueBadge />}
          <Icon aria-hidden="true" className="ml-auto" />
          {priority >= 0 && sortingCount > 1 && <span aria-label={t('dataset.sortPriority', { number: priority + 1 })}
            className="text-xs tabular-nums text-muted-foreground">{priority + 1}</span>}
        </Button>
        {!editing && <div role="separator" aria-orientation="vertical" tabIndex={0} aria-label={t('dataset.resizeColumn', { name: column.label })}
          aria-valuemin={MIN_COLUMN_WIDTH} aria-valuemax={MAX_COLUMN_WIDTH} aria-valuenow={Math.round(header.size)}
          className="absolute inset-y-0 right-0 z-10 w-2 cursor-col-resize touch-none select-none after:absolute after:inset-y-0 after:right-0 after:w-px hover:after:bg-foreground focus-visible:after:bg-foreground"
          onMouseDown={header.onResizeStart} onTouchStart={header.onResizeStart}
          onDoubleClick={header.onResetSize} onKeyDown={event => {
            if (event.key !== 'ArrowLeft' && event.key !== 'ArrowRight') return
            event.preventDefault()
            header.onStepResize(event.key === 'ArrowRight' ? 16 : -16)
          }}>
          {header.isResizing && <span className="pointer-events-none absolute inset-y-0 right-0 w-px bg-foreground"
            style={{ transform: `translateX(${header.deltaOffset ?? 0}px)` }} />}
        </div>}
      </TableHead>
    })}
    <TableHead scope="col" className={cn(ROW_ACTIONS, 'bg-muted')}><span className="sr-only">{t('dataset.actions')}</span></TableHead>
  </TableRow>
    {showSummaries && <TableRow className="bg-muted/50 hover:bg-muted/50">
      <TableCell aria-label={t('dataset.summary')} className={cn(ROW_INDEX, 'bg-muted')} />
      {showRowId && <TableCell className={DIVIDER} />}
      {summaryItems.map(item => {
        const column = item.column
        return <TableCell key={item.id} style={item.pinnedStyle}
          className={cn(DIVIDER, item.isPinned && '!sticky z-10 bg-muted')}>
          {column && <DatasetColumnSummary column={column}
            operation={summaryColumns[column.key]} value={currentSummary?.values[column.key]} disabled={editing}
            loading={!currentSummary} failed={!!currentSummaryError}
            onChange={operation => onSummaryOperationChange(column.key, operation)} />}
        </TableCell>
      })}
      <TableCell className={cn(ROW_ACTIONS, 'bg-muted')} />
    </TableRow>}
    {showSummaries && currentSummaryError && <TableRow><TableCell colSpan={span}>
      <Alert variant="warning"><AlertDescription>{currentSummaryError}</AlertDescription></Alert>
    </TableCell></TableRow>}
  </TableHeader>
}

export function DatasetGridGroupRow({
  group,
  columnKind,
  open,
  span,
  editing,
  showSummaries,
  fields,
  summaryColumns,
  format,
  onToggle,
}: {
  group: DatasetRowGroup
  columnKind: DatasetKind
  open: boolean
  span: number
  editing: boolean
  showSummaries: boolean
  fields: DatasetColumn[]
  summaryColumns: DatasetColumnSummaries
  format: (value: CellValue, kind: DatasetKind) => string
  onToggle: () => void
}) {
  const { t } = useTranslation()

  return <TableRow className="bg-muted/50">
    <TableCell colSpan={span}>
      <div className="flex flex-wrap items-center gap-2">
        <Button variant="ghost" size="sm" aria-expanded={open} disabled={editing} onClick={onToggle}>
          {open ? <ChevronDown /> : <ChevronRight />}
          <span className="inline-flex items-baseline gap-1 leading-normal">
            <span>{group.group === null ? t('dataset.groupEmpty') : format(group.group, columnKind)}</span>
            <span className="tabular-nums text-muted-foreground">{t('dataset.groupRows', { count: group.total })}</span>
          </span>
        </Button>
        {showSummaries && fields.map(column => {
          const operation = summaryColumns[column.key]
          const value = group.values[column.key]
          return operation && value != null && <span key={column.key} className="text-xs text-muted-foreground">
            {t('dataset.groupSummary', { column: column.label, metric: t(`dataset.summaryFunctions.${operation}`), value: displayColumnValue(value, column, t('dataset.valueTrue'), t('dataset.valueFalse')) })}
          </span>
        })}
      </div>
    </TableCell>
  </TableRow>
}
