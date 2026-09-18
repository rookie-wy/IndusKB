/** 与 Go 后端契约对应的类型定义。 */

export interface ApiEnvelope<T = unknown> {
  code: number
  message: string
  data: T
  trace_id: string
}

export interface LoginResult {
  token: string
  expires_in: number
  user: { id: string; tenant_id: string; username: string; role: 'admin' | 'expert' | 'engineer' }
}

export interface PossibleCause {
  cause: string
  probability: string
  steps: string[]
}

export interface DiagnosisReport {
  summary?: string
  answer?: string
  method?: string
  top_score?: number
  possible_causes?: PossibleCause[]
  steps?: string[]
  spare_parts?: string[]
  references?: string[]
  entity?: Record<string, unknown>
  risk?: { is_high_risk?: boolean; keywords?: string[]; description?: string }
  [key: string]: unknown
}

export interface DiagnoseResult {
  session_id: string
  status: 'completed' | 'need_clarification' | 'need_risk_confirm' | 'error'
  question?: string
  result: DiagnosisReport
  trace_id: string
}

/** 分页列表响应（Go 侧统一形状：items + limit + offset + total）。 */
export interface PageResult<T> {
  items: T[]
  limit: number
  offset: number
  total: number
}

export interface DocumentItem {
  id: string
  title: string
  doc_type: string
  status: string
  chunks_count: number
  version: number
  created_at: string
}

/** 临时案例详情额外返回浏览计数与审核提示（A13：24h 内被查看 ≥5 次进入审核）。 */
export interface CaseDetail extends DocumentItem {
  views?: number
  notify_review?: boolean
}

export interface Device {
  id: string
  model: string
  serial_number: string
  subsystem: string
  location: string
  created_at: string
}

export interface FaultRecord {
  id: string
  device_id: string | null
  fault_code: string
  symptoms: string
  diagnosis: string
  solution: string
  /** 后端还原为 JSON 数组（修复前为 {"raw": "<json>"} 包装）。 */
  parts_used: Array<{ code?: string; name?: string }> | string
  engineer_id: string
  status: string
  is_quick_shared: boolean
  created_at: string
}

export interface AuditItem {
  id: string
  user_id: string
  session_id: string
  risk_description: string
  original_suggestion: string
  user_comment: string
  trace_id: string
  created_at: string
}

export type Stats = Record<string, number>
