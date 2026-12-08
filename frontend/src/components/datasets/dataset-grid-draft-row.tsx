import type { RefObject } from 'react'
import { useTranslation } from 'react-i18next'
import { Check, Plus, X } from 'lucide-react'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { TableCell, TableRow } from '@/components/ui/table'
import type { CellValue, DatasetColumn } from '@/lib/datasets'
import { cn } from '@/lib/utils'
import { DatasetValueField } from './dataset-fields'
import { DIVIDER, inDatasetCalendar, ROW_ACTIONS, ROW_INDEX } from './dataset-grid-shared'

export function DatasetGridDraftRow({
  draftRow,
  editId,
  fields,
  showRowId,
  span,
  draft,
  draftBusy,
  draftError,
  onChangeDraftValue,
  onSaveDraft,
  onCancelDraft,
}: {
  draftRow: RefObject<HTMLTableRowElement | null>
  editId: string
  fields: DatasetColumn[]
  showRowId: boolean
  span: number
  draft: Record<string, CellValue>
  draftBusy: boolean
  draftError: string
  onChangeDraftValue: (columnKey: string, value: CellValue) => void
  onSaveDraft: () => Promise<void>
  onCancelDraft: () => void
}) {
  const { t } = useTranslation()

  return <>
    <TableRow ref={draftRow} data-testid="dataset-row-draft" className="bg-muted/40" onKeyDown={event => {
      if (inDatasetCalendar(event.target)) return
      if (event.key === 'Escape' && !event.defaultPrevented && !draftBusy) onCancelDraft()
      if (event.key === 'Enter' && event.target instanceof HTMLInputElement && !event.nativeEvent.isComposing) {
        event.preventDefault()
        void onSaveDraft()
      }
    }}>
      <TableCell className={cn(ROW_INDEX, 'bg-muted p-0')}><div className="grid min-h-10 place-items-center">
        <Plus aria-hidden="true" className="size-4 text-muted-foreground" />
      </div></TableCell>
      {showRowId && <TableCell className={DIVIDER}>—</TableCell>}
      {fields.map((column, index) => <TableCell key={column.key} data-dataset-cell="" className={cn(DIVIDER, 'p-0 whitespace-normal focus-within:bg-muted focus-within:outline-1 focus-within:-outline-offset-1 focus-within:outline-foreground')}>
        <DatasetValueField id={`${editId}-new-${column.key}`} label={column.label} column={column} inline
          value={Object.hasOwn(draft, column.key) ? draft[column.key] : column.default} focus={index === 0} disabled={draftBusy}
          onChange={value => onChangeDraftValue(column.key, value)} />
      </TableCell>)}
      <TableCell className={cn(ROW_ACTIONS, 'px-1')}>
        <div className="flex items-center">
          <Button variant="ghost" size="icon" aria-label={t('common.save')} disabled={draftBusy} onClick={() => void onSaveDraft()}><Check /></Button>
          <Button variant="ghost" size="icon" aria-label={t('common.cancel')} disabled={draftBusy} onClick={onCancelDraft}><X /></Button>
        </div>
      </TableCell>
    </TableRow>
    {draftError && <TableRow><TableCell colSpan={span}><Alert variant="destructive"><AlertDescription>{draftError}</AlertDescription></Alert></TableCell></TableRow>}
  </>
}
