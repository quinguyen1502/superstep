import type { RefObject } from 'react'
import { useTranslation } from 'react-i18next'
import { Check, ChevronLeft, ChevronRight, WifiOff } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import type { DatasetBatchRow } from '@/lib/dataset-clipboard'
import type { CellValue, DatasetRowPage } from '@/lib/datasets'
import { PAGE_SIZES } from './dataset-grid-shared'

export function DatasetGridFooter({
  gridFooter,
  page,
  displayPage,
  rowsLength,
  offset,
  selectedCount,
  isEditingCell,
  editable,
  editing,
  grouped,
  groupOffset,
  groupsNextOffset,
  onPreviousGroups,
  onNextGroups,
  delayed,
  notice,
  pageSize,
  pageIndex,
  onPageSizeChange,
  onChangePage,
}: {
  gridFooter: RefObject<HTMLDivElement | null>
  page: DatasetRowPage | null
  displayPage: DatasetRowPage | null
  rowsLength: number
  offset: number
  selectedCount: number
  isEditingCell: boolean
  editable: boolean
  editing: boolean
  grouped: boolean
  groupOffset: number
  groupsNextOffset: number | null | undefined
  onPreviousGroups: () => void
  onNextGroups: () => void
  delayed: boolean
  notice: string
  pageSize: number
  pageIndex: number
  onPageSizeChange: (size: number) => void
  onChangePage: (direction: -1 | 1) => void
}) {
  const { t } = useTranslation()

  return <div ref={gridFooter} data-testid="dataset-grid-footer" className="sticky bottom-0 z-30 flex flex-wrap items-center justify-between gap-2 border-t bg-background px-3 py-1 text-sm">
    <div className="flex flex-wrap items-center gap-3 text-xs text-muted-foreground" aria-live="polite">
      {page && <span>{t(page.total_capped ? 'dataset.visibleRangeCapped' : 'dataset.visibleRange', {
        start: rowsLength ? offset + 1 : 0, end: rowsLength ? offset + rowsLength : 0, total: page.total,
      })}</span>}
      {!!selectedCount && <span>{t('dataset.rowsSelected', { count: selectedCount })}</span>}
      {isEditingCell ? <span>{t('dataset.discardEditKeys')}</span>
        : editable && <span className="hidden lg:inline">{t('dataset.gridKeys')}</span>}
    </div>
    {grouped && <div className="flex items-center gap-2">
      <Button variant="outline" size="sm" disabled={groupOffset === 0 || editing} onClick={onPreviousGroups}>{t('dataset.previousGroups')}</Button>
      <Button variant="outline" size="sm" disabled={groupsNextOffset == null || editing} onClick={onNextGroups}>{t('dataset.nextGroups')}</Button>
    </div>}
    <div className="flex items-center gap-2">
      <span role="status" className="flex items-center gap-1 text-xs text-muted-foreground">
        {delayed && <><WifiOff aria-hidden="true" className="size-4 text-warning" />{t('dataset.liveDelayed')}</>}
        {!delayed && notice && <><Check aria-hidden="true" className="size-3" />{notice}</>}
      </span>
      <Select value={String(pageSize)} disabled={editing} onValueChange={value => onPageSizeChange(Number(value))}>
        <SelectTrigger size="sm" aria-label={t('dataset.pageSize')}><SelectValue /></SelectTrigger>
        <SelectContent>{PAGE_SIZES.map(size => <SelectItem key={size} value={String(size)}>{size}</SelectItem>)}</SelectContent>
      </Select>
      <span className="text-xs text-muted-foreground">{t('dataset.page', { page: pageIndex + 1 })}</span>
      <Button variant="outline" size="icon-sm" aria-label={t('dataset.previousPage')} disabled={pageIndex === 0 || editing}
        onClick={() => onChangePage(-1)}><ChevronLeft /></Button>
      <Button variant="outline" size="icon-sm" aria-label={t('dataset.nextPage')} disabled={displayPage?.next_offset == null || editing}
        onClick={() => onChangePage(1)}><ChevronRight /></Button>
    </div>
  </div>
}

export function DatasetPastePreviewDialog({
  preview,
  onClose,
  onConfirm,
}: {
  preview: { updates: DatasetBatchRow[]; append: Record<string, CellValue>[] }
  onClose: () => void
  onConfirm: () => void
}) {
  const { t } = useTranslation()

  return <Dialog open onOpenChange={open => { if (!open) onClose() }}>
    <DialogContent>
      <DialogHeader>
        <DialogTitle>{t('dataset.clipboardPreview')}</DialogTitle>
        <DialogDescription>{t('dataset.clipboardAppend', { count: preview.append.length })}</DialogDescription>
      </DialogHeader>
      <DialogFooter>
        <Button variant="outline" onClick={onClose}>{t('common.cancel')}</Button>
        <Button onClick={onConfirm}>{t('dataset.clipboardPaste')}</Button>
      </DialogFooter>
    </DialogContent>
  </Dialog>
}
