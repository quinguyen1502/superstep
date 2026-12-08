import { useEffect, useEffectEvent, useLayoutEffect, useMemo, useRef, useState, type Dispatch, type RefObject, type SetStateAction } from 'react'
import type { ExpandedState, PaginationState, SortingState } from '@tanstack/react-table'
import { api } from '@/lib/api'
import { datasetSummaryFunctions, keepDatasetFilterFields, type CellValue, type Dataset, type DatasetColumn, type DatasetColumnSummaries, type DatasetFilters, type DatasetGroupsPage, type DatasetRowPage, type DatasetSummaryResult } from '@/lib/datasets'
import { groupKey, HEIGHTS, queryDatasetRows, SNAPSHOT_RETRY, type GridCellCoord } from './dataset-grid-shared'
import type { GridRowHeight } from './dataset-grid-toolbar'
import { isDatasetAccessError, useDatasetLive } from './use-dataset-live'

const GROUP_PAGE_SIZE = 50

export function useDatasetGridSnapshot({
  dataset,
  url,
  editing,
  layoutFields,
  summaryOperations,
  showSummaries,
  filters,
  search,
  sorting,
  groupColumn,
  selectedGroup,
  groupOffset,
  setGroupOffset,
  setExpanded,
  pagination,
  setPagination,
  offset,
  readDataset,
  reloadDataset,
  onAccessLost,
  active,
  cellId,
  gridViewport,
  rowHeight,
}: {
  dataset: Dataset
  url: string
  editing: boolean
  layoutFields: DatasetColumn[]
  summaryOperations: DatasetColumnSummaries
  showSummaries: boolean
  filters: DatasetFilters
  search: string
  sorting: SortingState
  groupColumn?: DatasetColumn
  selectedGroup?: string
  groupOffset: number
  setGroupOffset: Dispatch<SetStateAction<number>>
  setExpanded: Dispatch<SetStateAction<ExpandedState>>
  pagination: PaginationState
  setPagination: Dispatch<SetStateAction<PaginationState>>
  offset: number
  readDataset: (id: string, signal: AbortSignal) => Promise<Dataset>
  reloadDataset: () => void
  onAccessLost: () => void
  active: GridCellCoord | null
  cellId: (row: string, column: string) => string
  gridViewport: RefObject<HTMLDivElement | null>
  rowHeight: GridRowHeight
}) {
  const restoreCellFocus = useRef<string | null>(null)
  const [autoOffset, setAutoOffset] = useState<number | null>(null)
  const [autoPage, setAutoPage] = useState<DatasetRowPage | null>(null)
  const [page, setPage] = useState<DatasetRowPage | null>(null)
  const [loadError, setLoadError] = useState('')
  const [refresh, setRefresh] = useState(0)
  const [retry, setRetry] = useState(0)
  const [snapshotError, setSnapshotError] = useState(false)
  const [snapshotRunning, setSnapshotRunning] = useState(false)
  const completedSnapshot = useRef('')
  const completedQuery = useRef('')
  const [groupResult, setGroupResult] = useState<{ request: string; data: DatasetGroupsPage } | null>(null)
  const [groupsError, setGroupsError] = useState<{ request: string; message: string } | null>(null)
  const [summary, setSummary] = useState<{ key: string; data: DatasetSummaryResult } | null>(null)
  const [summaryError, setSummaryError] = useState<{ key: string; message: string } | null>(null)

  const live = useDatasetLive(dataset.id, onAccessLost)
  const [snapshotRevision, setSnapshotRevision] = useState(live.revision)
  // Keep only the latest pending marker while reading pages or preserving an editor draft.
  useEffect(() => {
    if (!editing && !snapshotRunning && autoOffset === null && live.revision) setSnapshotRevision(live.revision)
  }, [autoOffset, editing, live.revision, snapshotRunning])
  const canRead = snapshotRevision !== null || live.delayed

  const summaryColumns = useMemo(() => Object.fromEntries(layoutFields.flatMap(column => {
    const operation = summaryOperations[column.key]
    return operation && datasetSummaryFunctions(column.kind).includes(operation) ? [[column.key, operation]] : []
  })), [layoutFields, summaryOperations])

  const summaryRequest = useMemo(() => {
    const tree = keepDatasetFilterFields(filters, new Set(dataset.columns.map(column => column.key)))
    return {
      search: search || null, ...(tree.children.length ? { filter_tree: tree } : {}),
      summaries: summaryColumns,
    }
  }, [dataset.columns, filters, search, summaryColumns])

  const summaryQuery = showSummaries && Object.keys(summaryColumns).length ? JSON.stringify(summaryRequest) : null
  const summaryKey = JSON.stringify([dataset.revision, summaryQuery])
  const currentSummaryError = summaryError?.key === summaryKey ? summaryError.message : null
  const currentSummary = summary?.key === summaryKey ? summary.data : null

  const groupsRequest = groupColumn ? JSON.stringify({
    ...summaryRequest, summaries: showSummaries ? summaryColumns : {},
    group_by: groupColumn.key, offset: groupOffset, limit: GROUP_PAGE_SIZE,
  }) : null
  const groupsRequestKey = JSON.stringify([dataset.revision, groupsRequest])
  const groups = groupResult?.request === groupsRequestKey ? groupResult.data : null
  const groupError = groupsError?.request === groupsRequestKey ? groupsError.message : null

  const rowsQuery = !groupColumn || selectedGroup !== undefined ? JSON.stringify({
    search: summaryRequest.search,
    ...(summaryRequest.filter_tree ? { filter_tree: summaryRequest.filter_tree } : {}),
    sorts: sorting.filter(rule => dataset.columns.some(field => field.key === rule.id))
      .map(rule => ({ field: rule.id, descending: rule.desc })),
    ...(groupColumn && selectedGroup !== undefined ? { group_by: groupColumn.key, group: JSON.parse(selectedGroup) as CellValue } : {}),
    limit: pagination.pageSize,
  }) : null
  const rowQueryUrl = `${url}/${groupColumn ? 'groups/query' : 'query'}`
  const pageIndex = pagination.pageIndex

  const loadedRows = useEffectEvent(() => autoPage?.items.length ?? 0)
  const canCommitSnapshot = useEffectEvent(() => !editing)
  const rememberFocusedCell = useEffectEvent(() => {
    const focused = document.activeElement
    if (active && focused?.id === cellId(active.row, active.column)) restoreCellFocus.current = focused.id
  })

  const queryKey = JSON.stringify([dataset.revision, refresh, rowsQuery, offset, summaryKey, groupsRequestKey])
  const snapshotKey = JSON.stringify([queryKey, snapshotRevision, retry])

  useEffect(() => {
    if (!canRead || editing || completedSnapshot.current === snapshotKey) {
      setSnapshotRunning(false)
      return
    }
    const controller = new AbortController()
    const { signal } = controller
    let retryTimer: number | undefined
    const keepRowCount = loadedRows()
    setSnapshotRunning(true)

    const fetchRows = async (request: string) => {
      const first = await queryDatasetRows(rowQueryUrl, request, offset, signal)
      let joined = first
      while (joined.next_offset !== null && joined.items.length < keepRowCount && joined.schema_revision === dataset.revision) {
        const next = await queryDatasetRows(rowQueryUrl, request, joined.next_offset, signal)
        if (next.schema_revision !== dataset.revision) return { first: next, joined: next }
        joined = { ...next, items: [...joined.items, ...next.items] }
      }
      return { first, joined }
    }
    const retrySnapshot = () => {
      setSnapshotError(true)
      retryTimer = window.setTimeout(() => setRetry(count => count + 1), SNAPSHOT_RETRY)
    }
    const checkAccess = <T,>(request: Promise<T>) => request.catch(error => {
      if (!signal.aborted && isDatasetAccessError(error)) {
        controller.abort()
        onAccessLost()
      }
      throw error
    })

    async function readSnapshot() {
      if (snapshotRevision && snapshotRevision.schema_revision !== dataset.revision) {
        const definition = await readDataset(dataset.id, signal)
        if (signal.aborted || definition.revision !== dataset.revision) return
      }
      const [rowsResult, groupsResult, summaryResult] = await Promise.allSettled([
        rowsQuery ? checkAccess(fetchRows(rowsQuery)) : null,
        groupsRequest ? checkAccess(api<DatasetGroupsPage>(`${url}/groups`, {
          method: 'POST', json: JSON.parse(groupsRequest), signal,
        })) : null,
        summaryQuery ? checkAccess(api<DatasetSummaryResult>(`${url}/summary`, {
          method: 'POST', json: JSON.parse(summaryQuery), signal,
        })) : null,
      ])
      if (signal.aborted || !canCommitSnapshot()) return
      const nextRows = rowsResult.status === 'fulfilled' ? rowsResult.value : null
      const nextGroups = groupsResult.status === 'fulfilled' ? groupsResult.value : null
      const nextSummary = summaryResult.status === 'fulfilled' ? summaryResult.value : null
      if ([nextRows?.first, nextGroups, nextSummary].some(result => result && result.schema_revision !== dataset.revision)) {
        const definition = await readDataset(dataset.id, signal)
        if (!signal.aborted && definition.revision === dataset.revision) retrySnapshot()
        return
      }
      const failed = rowsResult.status === 'rejected' || groupsResult.status === 'rejected' || summaryResult.status === 'rejected'
      if (failed && completedQuery.current === queryKey && snapshotRevision) {
        retrySnapshot()
        return
      }
      if (nextRows) {
        rememberFocusedCell()
        if (!nextRows.first.items.length && pageIndex > 0) {
          setPagination(current => ({ ...current, pageIndex: Math.min(current.pageIndex - 1,
            Math.floor(Math.max(0, nextRows.first.total - 1) / current.pageSize)) }))
        }
        setPage(nextRows.first)
        setAutoPage(nextRows.joined === nextRows.first ? null : nextRows.joined)
        setLoadError('')
      } else if (rowsResult.status === 'rejected') setLoadError(rowsResult.reason.message)
      if (nextGroups) {
        if (!nextGroups.groups.length && groupOffset > 0) {
          setGroupOffset(0)
          setExpanded({})
          setPage(null)
        } else if (selectedGroup !== undefined && !nextGroups.groups.some(group => groupKey(group.group) === selectedGroup)) {
          setExpanded({})
          setPage(null)
        }
        setGroupResult({ request: groupsRequestKey, data: nextGroups })
        setGroupsError(null)
      } else if (groupsResult.status === 'rejected') setGroupsError({ request: groupsRequestKey, message: groupsResult.reason.message })
      if (nextSummary) {
        setSummary({ key: summaryKey, data: nextSummary })
        setSummaryError(null)
      } else if (summaryResult.status === 'rejected') setSummaryError({ key: summaryKey, message: summaryResult.reason.message })
      if (!failed) {
        completedSnapshot.current = snapshotKey
        completedQuery.current = queryKey
        setSnapshotError(false)
      }
    }

    void readSnapshot().catch(error => {
      if (signal.aborted) return
      if (isDatasetAccessError(error)) onAccessLost()
      else retrySnapshot()
    }).finally(() => { if (!signal.aborted) setSnapshotRunning(false) })
    return () => { controller.abort(); clearTimeout(retryTimer) }
  }, [canRead, dataset.id, dataset.revision, editing, groupOffset, groupsRequest, groupsRequestKey,
    offset, onAccessLost, pageIndex, queryKey, readDataset, rowQueryUrl, rowsQuery, selectedGroup,
    setExpanded, setGroupOffset, setPagination, snapshotKey, snapshotRevision, summaryKey, summaryQuery, url])

  useEffect(() => {
    if (autoOffset === null || groupColumn || !rowsQuery) return
    const controller = new AbortController()
    void queryDatasetRows(rowQueryUrl, rowsQuery, autoOffset, controller.signal).then(result => {
      if (controller.signal.aborted) return
      if (result.schema_revision !== dataset.revision) { reloadDataset(); return }
      setAutoPage(current => {
        const previous = current ?? page
        return previous ? { ...result, items: [...previous.items, ...result.items] } : result
      })
    }).catch(error => {
      if (controller.signal.aborted) return
      if (isDatasetAccessError(error)) onAccessLost()
      else setLoadError(error.message)
    }).finally(() => {
      if (!controller.signal.aborted) setAutoOffset(null)
    })
    return () => controller.abort()
  }, [autoOffset, dataset.revision, groupColumn, onAccessLost, page, reloadDataset, rowQueryUrl, rowsQuery])

  const displayPage = autoPage ?? page

  useLayoutEffect(() => {
    const id = restoreCellFocus.current
    restoreCellFocus.current = null
    if (id && document.activeElement === document.body) document.getElementById(id)?.focus({ preventScroll: true })
  }, [autoPage, page])

  function reload() {
    setAutoOffset(null)
    setLoadError('')
    setRefresh(current => current + 1)
  }

  function clearAutoPages() {
    setAutoOffset(null)
    setAutoPage(null)
    const viewport = gridViewport.current?.querySelector<HTMLDivElement>('[data-slot="table-container"]') ?? null
    if (viewport) viewport.scrollTop = 0
  }

  function loadMoreOnScroll(useVirtualRows: boolean) {
    if (!useVirtualRows || editing || loadError || snapshotRunning || autoOffset !== null || displayPage?.next_offset == null) return
    const viewport = gridViewport.current?.querySelector<HTMLDivElement>('[data-slot="table-container"]') ?? null
    if (viewport && viewport.scrollTop > 0 && viewport.scrollHeight - viewport.scrollTop - viewport.clientHeight < HEIGHTS[rowHeight] * 4) {
      setAutoOffset(displayPage.next_offset)
    }
  }

  return {
    live,
    snapshotError,
    snapshotKey,
    refresh,
    page,
    setPage,
    autoPage,
    setAutoPage,
    displayPage,
    loadError,
    summaryColumns,
    currentSummary,
    currentSummaryError,
    groups,
    groupError,
    reload,
    clearAutoPages,
    loadMoreOnScroll,
  }
}
