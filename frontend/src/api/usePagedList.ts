import { useCallback, useEffect, useRef, useState } from 'react'
import { http, unwrap } from '@/api/client'
import type { PageResult } from '@/api/types'

export interface PagedListState<T> {
  items: T[]
  total: number
  page: number
  pageSize: number
  loading: boolean
  reload: () => void
  onPageChange: (page: number, pageSize: number) => void
}

/**
 * 服务端分页列表。
 *
 * 修复：各列表页原先固定请求默认 limit（20）后用 antd Table 做**客户端**分页，
 * 表格显示出多页效果，但超出前 20 条的记录在界面上永远不可见（静默截断）。
 * 现在由页码驱动 offset 向后端取数，并用后端返回的 total 计算总页数。
 */
export function usePagedList<T>(path: string, pageSize = 10): PagedListState<T> {
  const [items, setItems] = useState<T[]>([])
  const [total, setTotal] = useState(0)
  const [page, setPage] = useState(1)
  const [size, setSize] = useState(pageSize)
  const [loading, setLoading] = useState(false)
  // 防止竞态：仅接受最后一次请求的结果
  const requestSeq = useRef(0)

  const load = useCallback(
    async (targetPage: number, targetSize: number) => {
      const seq = ++requestSeq.current
      setLoading(true)
      try {
        const offset = (targetPage - 1) * targetSize
        const data = await unwrap<PageResult<T>>(
          http.get(path, { params: { limit: targetSize, offset } }),
        )
        if (seq !== requestSeq.current) return
        setItems(data.items ?? [])
        setTotal(data.total ?? data.items?.length ?? 0)
      } catch {
        // 错误提示由 axios 拦截器统一处理
        if (seq === requestSeq.current) {
          setItems([])
          setTotal(0)
        }
      } finally {
        if (seq === requestSeq.current) setLoading(false)
      }
    },
    [path],
  )

  useEffect(() => {
    void load(page, size)
  }, [load, page, size])

  const reload = useCallback(() => {
    void load(page, size)
  }, [load, page, size])

  const onPageChange = useCallback((nextPage: number, nextSize: number) => {
    setSize(nextSize)
    setPage(nextPage)
  }, [])

  return { items, total, page, pageSize: size, loading, reload, onPageChange }
}
