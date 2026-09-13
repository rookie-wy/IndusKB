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

export interface DocumentItem {
  id: string
  title: string
  doc_type: string
  status: string
  chunks_count: number
  version: number
  created_at: string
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
  parts_used: { raw?: string } | string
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
