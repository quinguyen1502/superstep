import { useEffect, useMemo, useState, type RefObject } from 'react'
import type { ColumnOrderState, ColumnPinningState, ColumnSizingState, ColumnVisibilityState, GroupingState } from '@tanstack/react-table'
import { datasetGroupable, type Dataset, type DatasetColumnSummaries } from '@/lib/datasets'
import { computeDatasetGridLayout, HEIGHTS, readDatasetGridLayout } from './dataset-grid-shared'
import type { GridRowHeight } from './dataset-grid-toolbar'

export function useDatasetGridLayout({
  dataset,
  addingRow,
  gridViewport,
  gridFooter,
}: {
  dataset: Dataset
  addingRow: boolean
  gridViewport: RefObject<HTMLDivElement | null>
  gridFooter: RefObject<HTMLDivElement | null>
}) {
  const layoutKey = `studio-dataset-layout:${dataset.id}`
  const [storedLayout] = useState(() => readDatasetGridLayout(layoutKey))
  const [columnVisibility, setColumnVisibility] = useState<ColumnVisibilityState>(storedLayout.visibility ?? {})
  const [columnOrder, setColumnOrder] = useState<ColumnOrderState>(storedLayout.order ?? [])
  const [columnSizing, setColumnSizing] = useState<ColumnSizingState>(storedLayout.sizes ?? {})
  const [pinning, setPinning] = useState<ColumnPinningState>({
    start: Array.isArray(storedLayout.pinned) ? storedLayout.pinned.slice(0, 3) : [],
    end: [],
  })
  const [rowHeight, setRowHeight] = useState<GridRowHeight>(
    storedLayout.rowHeight && Object.hasOwn(HEIGHTS, storedLayout.rowHeight) ? storedLayout.rowHeight : 'medium',
  )
  const [summaryOperations, setSummaryOperations] = useState<DatasetColumnSummaries>(storedLayout.summaries ?? {})
  const [showSummaries, setShowSummaries] = useState(storedLayout.showSummaries ?? false)
  const [grouping, setGrouping] = useState<GroupingState>(storedLayout.groupBy ? [storedLayout.groupBy] : [])
  const groupColumn = dataset.columns.find(column => column.key === grouping[0] && datasetGroupable(column.kind))
  const [viewportWidth, setViewportWidth] = useState(0)
  const [headerHeight, setHeaderHeight] = useState(0)

  useEffect(() => {
    try {
      localStorage.setItem(layoutKey, JSON.stringify({ order: columnOrder, sizes: columnSizing, visibility: columnVisibility, summaries: summaryOperations, showSummaries, groupBy: grouping[0], pinned: pinning.start, rowHeight }))
    } catch {
      // The grid remains usable when browser storage is unavailable.
    }
  }, [columnOrder, columnSizing, columnVisibility, grouping, layoutKey, pinning, rowHeight, showSummaries, summaryOperations])

  useEffect(() => {
    const viewport = gridViewport.current
    const footer = gridFooter.current
    const header = viewport?.querySelector('thead')
    if (!viewport || !footer || !header) return
    let frame = 0
    const scheduleMeasure = () => {
      cancelAnimationFrame(frame)
      frame = requestAnimationFrame(() => {
        const gridTop = viewport.getBoundingClientRect().top + window.scrollY + viewport.clientTop
        viewport.style.setProperty('--dataset-scroll-height', `${window.innerHeight - gridTop - footer.offsetHeight}px`)
        setViewportWidth(viewport.clientWidth)
        setHeaderHeight(header.offsetHeight)
      })
    }
    const observer = new ResizeObserver(scheduleMeasure)
    observer.observe(viewport)
    observer.observe(header)
    observer.observe(footer)
    observer.observe(document.body)
    window.addEventListener('resize', scheduleMeasure)
    return () => {
      observer.disconnect()
      window.removeEventListener('resize', scheduleMeasure)
      cancelAnimationFrame(frame)
    }
  }, [gridFooter, gridViewport])

  const layout = useMemo(
    () => computeDatasetGridLayout(dataset.columns, columnOrder, columnVisibility, columnSizing, addingRow, viewportWidth),
    [addingRow, columnOrder, columnSizing, columnVisibility, dataset.columns, viewportWidth],
  )

  function moveColumn(from: string, to: string) {
    if (from === to) return
    const next = layout.orderedFields.map(column => column.key)
    const index = next.indexOf(to)
    next.splice(next.indexOf(from), 1)
    next.splice(index, 0, from)
    setColumnOrder(next)
  }

  return {
    columnVisibility,
    setColumnVisibility,
    columnOrder,
    columnSizing,
    setColumnSizing,
    pinning,
    setPinning,
    rowHeight,
    setRowHeight,
    summaryOperations,
    setSummaryOperations,
    showSummaries,
    setShowSummaries,
    grouping,
    setGrouping,
    groupColumn,
    headerHeight,
    layout,
    moveColumn,
  }
}
