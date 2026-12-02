import type { RefObject } from 'react'
import { useTranslation } from 'react-i18next'
import { Clipboard, Keyboard, Pin, PinOff, Plus, Rows2, Rows3, Rows4, Search, Settings2, Sigma, Ungroup } from 'lucide-react'
import { ShortcutCheatsheet } from '@/components/shortcut-cheatsheet'
import { Button } from '@/components/ui/button'
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from '@/components/ui/dropdown-menu'
import { InputGroup, InputGroupAddon, InputGroupInput } from '@/components/ui/input-group'
import { Label } from '@/components/ui/label'
import { Popover, PopoverContent, PopoverTrigger } from '@/components/ui/popover'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { Separator } from '@/components/ui/separator'
import { datasetGroupable, datasetTextKind, type Dataset, type DatasetColumn, type DatasetFilters } from '@/lib/datasets'
import type { Shortcut } from '@/lib/shortcuts'
import { cn } from '@/lib/utils'
import type { SortingState } from '@tanstack/react-table'
import { DatasetColumnControls } from './dataset-column-controls'
import { DatasetFieldIcon } from './dataset-field-icon'
import { DatasetQueryControls } from './dataset-query-controls'

export type GridRowHeight = 'short' | 'medium' | 'tall'
const ROW_HEIGHT_OPTIONS: { size: GridRowHeight; icon: typeof Rows3 }[] = [
  { size: 'short', icon: Rows4 },
  { size: 'medium', icon: Rows3 },
  { size: 'tall', icon: Rows2 },
]

export function DatasetGridToolbar({
  dataset, editId, editable, editing, viewOnlyId, addButton, shortcuts, shortcutsOpen, onShortcutsOpenChange,
  rowHeight, onRowHeightChange, pinningCount, orderedVisibleCount, onPinColumnsChange,
  groupColumn, onGroupChange, showSummaries, onToggleSummaries, filters, sorting, onFilters, onSorting,
  orderedFields, visibleColumnKeys, onMoveColumn, onToggleColumnVisibility,
  searchText, onSearchTextChange, selectedCellCount, canPaste, canUndo,
  onCopy, onPaste, onFillDown, onFillRight, onUndo, onAddRow,
}: {
  dataset: Dataset
  editId: string
  editable: boolean
  editing: boolean
  viewOnlyId?: string
  addButton: RefObject<HTMLButtonElement | null>
  shortcuts: Shortcut[]
  shortcutsOpen: boolean
  onShortcutsOpenChange: (open: boolean) => void
  rowHeight: GridRowHeight
  onRowHeightChange: (height: GridRowHeight) => void
  pinningCount: number
  orderedVisibleCount: number
  onPinColumnsChange: (count: number) => void
  groupColumn?: DatasetColumn
  onGroupChange: (field: string) => void
  showSummaries: boolean
  onToggleSummaries: () => void
  filters: DatasetFilters
  sorting: SortingState
  onFilters: (filters: DatasetFilters) => void
  onSorting: (sorting: SortingState) => void
  orderedFields: DatasetColumn[]
  visibleColumnKeys: Set<string>
  onMoveColumn: (from: string, to: string) => void
  onToggleColumnVisibility: (key: string, visible: boolean) => void
  searchText: string
  onSearchTextChange: (value: string) => void
  selectedCellCount: number
  canPaste: boolean
  canUndo: boolean
  onCopy: () => void
  onPaste: () => void
  onFillDown: () => void
  onFillRight: () => void
  onUndo: () => void
  onAddRow: () => void
}) {
  const { t } = useTranslation()
  const layoutActive = rowHeight !== 'medium' || pinningCount > 0
  const groupableColumns = dataset.columns.filter(column => datasetGroupable(column.kind))

  const groupItems = <>
    <SelectItem value="$none"><Ungroup aria-hidden="true" />{t('dataset.noGrouping')}</SelectItem>
    {groupableColumns.map(column =>
      <SelectItem value={column.key} key={column.key}>
        <DatasetFieldIcon kind={column.formula ? 'formula' : column.kind} />
        <span className="truncate">{column.label}</span>
      </SelectItem>)}
  </>

  return <div className="flex flex-wrap items-center justify-between gap-2 px-3 py-2">
    <div className="order-2 flex flex-wrap items-center gap-1.5 sm:order-1 sm:gap-2">
      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <Button variant="toolbar" size="icon" className="max-sm:hidden" aria-label={t('dataset.clipboardMenu')} data-dataset-clipboard="" disabled={editing}>
            <Clipboard />
          </Button>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="start" data-dataset-clipboard="">
          <DropdownMenuItem disabled={!selectedCellCount} onSelect={onCopy}>{t('dataset.clipboardCopy')}</DropdownMenuItem>
          <DropdownMenuItem disabled={!canPaste} onSelect={onPaste}>{t('dataset.clipboardPaste')}</DropdownMenuItem>
          <DropdownMenuItem disabled={!editable || selectedCellCount < 2} onSelect={onFillDown}>{t('dataset.clipboardFillDown')}</DropdownMenuItem>
          <DropdownMenuItem disabled={!editable || selectedCellCount < 2} onSelect={onFillRight}>{t('dataset.clipboardFillRight')}</DropdownMenuItem>
          <DropdownMenuItem disabled={!editable || !canUndo} onSelect={onUndo}>{t('dataset.clipboardUndo')}</DropdownMenuItem>
        </DropdownMenuContent>
      </DropdownMenu>
      <span className="sr-only" role="status">{t('dataset.clipboardSelection', { count: selectedCellCount })}</span>
      <ShortcutCheatsheet open={shortcutsOpen} onOpenChange={onShortcutsOpenChange}
        list={shortcuts} intro={t('dataset.shortcutIntro')}
        trigger={<Button variant="toolbar" size="icon" className="max-sm:hidden" disabled={editing} aria-label={t('shortcuts.title')}><Keyboard /></Button>} />
      <Popover>
        <PopoverTrigger asChild>
          <Button variant="toolbar" size="icon" className="max-sm:order-last" data-active={layoutActive} disabled={editing} aria-label={t('dataset.gridLayout')}>
            <Settings2 />
          </Button>
        </PopoverTrigger>
        <PopoverContent align="start" aria-label={t('dataset.gridLayout')} className="grid w-72 max-w-[calc(100vw-1.5rem)] gap-3 sm:w-auto sm:gap-2">
          <div className="grid gap-1.5">
            <Label htmlFor={`${editId}-row-height`}>{t('dataset.rowHeight')}</Label>
            <Select value={rowHeight} disabled={editing} onValueChange={value => onRowHeightChange(value as GridRowHeight)}>
              <SelectTrigger id={`${editId}-row-height`} className="w-full"><SelectValue /></SelectTrigger>
              <SelectContent>{ROW_HEIGHT_OPTIONS.map(({ size, icon: Icon }) =>
                <SelectItem value={size} key={size}><Icon aria-hidden="true" />{t(`dataset.rowHeights.${size}`)}</SelectItem>)}</SelectContent>
            </Select>
          </div>
          <div className="grid gap-1.5">
            <Label htmlFor={`${editId}-freeze-columns`}>{t('dataset.freezeColumns')}</Label>
            <Select value={String(pinningCount)} disabled={editing} onValueChange={value => onPinColumnsChange(Number(value))}>
              <SelectTrigger id={`${editId}-freeze-columns`} className="w-full"><SelectValue /></SelectTrigger>
              <SelectContent>{[0, 1, 2, 3].map(count =>
                <SelectItem value={String(count)} key={count} disabled={count > orderedVisibleCount}>
                  {count ? <Pin aria-hidden="true" /> : <PinOff aria-hidden="true" />}{t('dataset.frozenCount', { count })}
                </SelectItem>)}</SelectContent>
            </Select>
          </div>
          <div className="grid gap-3 sm:hidden">
            <Separator />
            <div className="grid gap-1.5">
              <Label htmlFor={`${editId}-mobile-group-by`}>{t('dataset.groupBy')}</Label>
              <Select value={groupColumn?.key ?? '$none'} disabled={editing} onValueChange={onGroupChange}>
                <SelectTrigger id={`${editId}-mobile-group-by`} className="w-full"><SelectValue /></SelectTrigger>
                <SelectContent>{groupItems}</SelectContent>
              </Select>
            </div>
            <Button variant="toolbar" className="w-full justify-start" aria-pressed={showSummaries} disabled={editing}
              onClick={onToggleSummaries}><Sigma />{t('dataset.summary')}</Button>
            <Separator />
            <div className="grid gap-1.5">
              <span className="text-xs font-medium text-muted-foreground">{t('dataset.clipboardMenu')}</span>
              <div className="flex flex-wrap gap-1.5">
                <Button type="button" variant="outline" size="sm" disabled={editing || !selectedCellCount} onClick={onCopy}>{t('dataset.clipboardCopy')}</Button>
                <Button type="button" variant="outline" size="sm" disabled={editing || !canPaste} onClick={onPaste}>{t('dataset.clipboardPaste')}</Button>
                <Button type="button" variant="outline" size="sm" disabled={editing || !editable || selectedCellCount < 2} onClick={onFillDown}>{t('dataset.clipboardFillDown')}</Button>
                <Button type="button" variant="outline" size="sm" disabled={editing || !editable || selectedCellCount < 2} onClick={onFillRight}>{t('dataset.clipboardFillRight')}</Button>
                <Button type="button" variant="outline" size="sm" disabled={editing || !editable || !canUndo} onClick={onUndo}>{t('dataset.clipboardUndo')}</Button>
              </div>
            </div>
          </div>
        </PopoverContent>
      </Popover>
      <Select value={groupColumn?.key ?? '$none'} disabled={editing} onValueChange={onGroupChange}>
        <SelectTrigger variant="toolbar" className="max-sm:hidden" data-active={!!groupColumn} aria-label={t('dataset.groupBy')}><SelectValue /></SelectTrigger>
        <SelectContent>{groupItems}</SelectContent>
      </Select>
      <Button variant="toolbar" className="max-sm:hidden" aria-pressed={showSummaries} disabled={editing}
        onClick={onToggleSummaries}><Sigma />{t('dataset.summary')}</Button>
      <DatasetQueryControls dataset={dataset} disabled={editing} filters={filters} sorting={sorting}
        onFilters={onFilters} onSorting={onSorting} />
      <DatasetColumnControls columns={orderedFields} visibleKeys={visibleColumnKeys}
        disabled={editing} onMove={onMoveColumn} onVisibility={onToggleColumnVisibility} />
    </div>
    <div className="order-1 flex w-full items-center gap-1.5 sm:order-2 sm:ml-auto sm:w-auto sm:gap-2">
      <InputGroup className="min-w-0 flex-1 sm:w-44 sm:flex-none">
        <InputGroupAddon><Search aria-hidden="true" /></InputGroupAddon>
        <InputGroupInput type="search" aria-label={t('dataset.searchRows')} placeholder={t('dataset.searchRows')}
          value={searchText} maxLength={120} disabled={editing || !dataset.columns.some(column => datasetTextKind(column.kind))}
          onChange={event => onSearchTextChange(event.target.value)} />
      </InputGroup>
      <Button ref={addButton} className="shrink-0" disabled={editing || !editable} aria-describedby={editable ? undefined : viewOnlyId}
        onClick={onAddRow}>
        <Plus /><span className={cn(!editable && 'max-sm:sr-only')}>{t('dataset.addRow')}</span>
      </Button>
    </div>
  </div>
}
