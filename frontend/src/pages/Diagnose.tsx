import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import {
  Alert,
  Button,
  Card,
  Input,
  Modal,
  Select,
  Space,
  Spin,
  Tag,
  Typography,
  message,
} from 'antd'
import { SendOutlined } from '@ant-design/icons'
import { http, unwrap } from '@/api/client'
import type { Device, DiagnoseResult, DiagnosisReport, PageResult } from '@/api/types'
import ReportView from '@/components/ReportView'

type Turn =
  | { role: 'user'; text: string }
  | { role: 'assistant'; report: DiagnosisReport; traceId: string; sessionId: string }
  | { role: 'clarify'; question: string; sessionId: string }
  | { role: 'risk'; sessionId: string; keywords: string[]; warning: string }

/** 诊断会话网关侧状态（GET /sessions/:id）。 */
interface SessionState {
  session_id: string
  status: string
  round: number
  query: string
  device_id?: string
}

interface PersistedState {
  turns: Turn[]
  /** 待续问/待确认的会话 ID；为空表示当前无进行中的会话。 */
  activeSessionId: string | null
  activeKind: 'clarify' | 'risk' | null
}

const STORAGE_KEY = 'induskb_diagnose_state'

function loadPersisted(): PersistedState {
  try {
    const raw = localStorage.getItem(STORAGE_KEY)
    if (!raw) return { turns: [], activeSessionId: null, activeKind: null }
    const parsed = JSON.parse(raw) as PersistedState
    if (!Array.isArray(parsed.turns)) return { turns: [], activeSessionId: null, activeKind: null }
    return {
      turns: parsed.turns,
      activeSessionId: parsed.activeSessionId ?? null,
      activeKind: parsed.activeKind ?? null,
    }
  } catch {
    return { turns: [], activeSessionId: null, activeKind: null }
  }
}

export default function Diagnose() {
  const initial = useMemo(loadPersisted, [])
  const [turns, setTurns] = useState<Turn[]>(initial.turns)
  const [input, setInput] = useState('')
  const [answer, setAnswer] = useState('')
  const [pendingSession, setPendingSession] = useState<string | null>(
    initial.activeKind === 'clarify' ? initial.activeSessionId : null,
  )
  const [riskSession, setRiskSession] = useState<(Turn & { role: 'risk' }) | null>(null)
  const [confirmComment, setConfirmComment] = useState('')
  const [loading, setLoading] = useState(false)
  const [devices, setDevices] = useState<Device[]>([])
  const [deviceId, setDeviceId] = useState<string | undefined>(undefined)
  const listRef = useRef<HTMLDivElement>(null)

  // 会话持久化：刷新页面后可恢复对话，不会丢失上下文
  useEffect(() => {
    const activeKind = pendingSession ? 'clarify' : riskSession ? 'risk' : null
    const activeSessionId = pendingSession ?? riskSession?.sessionId ?? null
    try {
      localStorage.setItem(
        STORAGE_KEY,
        JSON.stringify({ turns, activeSessionId, activeKind } satisfies PersistedState),
      )
    } catch {
      // 存储不可用（隐私模式/超额）时不影响诊断主流程
    }
  }, [turns, pendingSession, riskSession])

  // 加载设备台账供诊断关联（F2：诊断可指定设备）
  useEffect(() => {
    unwrap<PageResult<Device>>(http.get('/devices', { params: { limit: 100, offset: 0 } }))
      .then((data) => setDevices(data.items ?? []))
      .catch(() => undefined)
  }, [])

  // 恢复：向网关校验会话是否仍然有效（Redis TTL 24h），失效则清理本地残留
  useEffect(() => {
    const sessionId = initial.activeSessionId
    if (!sessionId || !initial.activeKind) return
    unwrap<SessionState>(http.get(`/sessions/${sessionId}`))
      .then((session) => {
        if (session.status === 'need_risk_confirm') {
          const lastRisk = [...initial.turns].reverse().find((t) => t.role === 'risk')
          if (lastRisk?.role === 'risk') setRiskSession(lastRisk)
        } else if (session.status !== 'need_clarification') {
          // 会话已结束（completed/error），无需继续追问
          setPendingSession(null)
        }
      })
      .catch(() => {
        message.info('上次的诊断会话已过期，已开始新的对话')
        setPendingSession(null)
        setRiskSession(null)
        setTurns([])
      })
    // 仅在首次挂载时校验
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  const scrollToBottom = useCallback(() => {
    setTimeout(() => listRef.current?.scrollTo({ top: 1e9, behavior: 'smooth' }), 60)
  }, [])

  const applyDiagnoseResult = (data: DiagnoseResult) => {
    if (data.status === 'completed') {
      setTurns((t) => [
        ...t,
        { role: 'assistant', report: data.result, traceId: data.trace_id, sessionId: data.session_id },
      ])
      setPendingSession(null)
    } else if (data.status === 'need_clarification') {
      setTurns((t) => [
        ...t,
        { role: 'clarify', question: data.question ?? '请补充更多信息', sessionId: data.session_id },
      ])
      setPendingSession(data.session_id)
    } else if (data.status === 'need_risk_confirm') {
      const keywords = (data.result?.risk_keywords as string[]) ?? []
      const riskTurn: Turn & { role: 'risk' } = {
        role: 'risk',
        sessionId: data.session_id,
        keywords,
        warning: data.question ?? '包含高风险操作',
      }
      setTurns((t) => [...t, riskTurn])
      setRiskSession(riskTurn)
    } else {
      message.error('诊断失败，请稍后重试')
    }
    scrollToBottom()
  }

  const startDiagnose = async (query: string) => {
    if (!query.trim()) return
    setTurns((t) => [...t, { role: 'user', text: query }])
    setInput('')
    setLoading(true)
    try {
      const data = await unwrap<DiagnoseResult>(
        http.post('/diagnose/agent', { query, device_id: deviceId ?? '' }),
      )
      applyDiagnoseResult(data)
    } catch {
      // 错误提示由 axios 拦截器统一处理
    } finally {
      setLoading(false)
    }
  }

  const continueDiagnose = async () => {
    if (!answer.trim() || !pendingSession) return
    const current = answer
    setTurns((t) => [...t, { role: 'user', text: current }])
    setAnswer('')
    setLoading(true)
    try {
      const data = await unwrap<DiagnoseResult>(http.post('/diagnose/agent/continue', {
        session_id: pendingSession,
        answer: current,
      }))
      applyDiagnoseResult(data)
    } catch {
      // 错误提示由 axios 拦截器统一处理
    } finally {
      setLoading(false)
    }
  }

  const confirmRisk = async () => {
    if (!riskSession) return
    setLoading(true)
    try {
      const data = await unwrap<DiagnoseResult>(http.post('/high-risk/confirm', {
        session_id: riskSession.sessionId,
        comment: confirmComment || '已了解风险',
      }))
      message.success('已确认并记录审计日志')
      setTurns((t) => t.filter((x) => !(x.role === 'risk' && x.sessionId === riskSession.sessionId)))
      setRiskSession(null)
      setConfirmComment('')
      if (data.status === 'completed') {
        setTurns((t) => [
          ...t,
          { role: 'assistant', report: data.result, traceId: data.trace_id, sessionId: data.session_id },
        ])
      }
    } catch {
      // 错误提示由 axios 拦截器统一处理
    } finally {
      setLoading(false)
    }
  }

  const resetConversation = () => {
    setTurns([])
    setPendingSession(null)
    setRiskSession(null)
    setAnswer('')
    setConfirmComment('')
    try {
      localStorage.removeItem(STORAGE_KEY)
    } catch {
      // 忽略
    }
  }

  const deviceOptions = [
    { value: '', label: '不关联设备' },
    ...devices.map((d) => ({
      value: d.id,
      label: `${d.model}${d.serial_number ? ` · ${d.serial_number}` : ''}${d.location ? ` · ${d.location}` : ''}`,
    })),
  ]

  return (
    <div style={{ display: 'flex', flexDirection: 'column', height: 'calc(100vh - 140px)' }}>
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
        <Typography.Title level={4} style={{ marginTop: 0, marginBottom: 12 }}>
          智能诊断
        </Typography.Title>
        <Space>
          <Select
            style={{ width: 260 }}
            size="small"
            value={deviceId ?? ''}
            options={deviceOptions}
            onChange={(v) => setDeviceId(v || undefined)}
            placeholder="关联设备（可选）"
            showSearch
            optionFilterProp="label"
            disabled={Boolean(pendingSession) || loading}
          />
          <Button size="small" onClick={resetConversation} disabled={loading || turns.length === 0}>
            新对话
          </Button>
        </Space>
      </div>
      <div
        ref={listRef}
        style={{ flex: 1, overflowY: 'auto', display: 'flex', flexDirection: 'column', gap: 12, paddingRight: 4 }}
      >
        {turns.length === 0 && (
          <Card size="small" style={{ background: '#fafafa' }}>
            <Typography.Text type="secondary">
              描述故障现象开始诊断，例如：「注塑机 AH-850 射出单元压力不稳」。系统将自动检索知识库，
              置信度不足时会主动追问，诊断建议包含高风险操作时强制二次确认。对话与追问轮次会保留，刷新页面不丢失。
            </Typography.Text>
          </Card>
        )}
        {turns.map((turn, i) => {
          if (turn.role === 'user') {
            return (
              <div key={i} style={{ alignSelf: 'flex-end', maxWidth: '70%' }}>
                <Card size="small" style={{ background: '#e6f4ff', border: 'none' }}>
                  {turn.text}
                </Card>
              </div>
            )
          }
          if (turn.role === 'assistant') {
            return (
              <div key={i} style={{ alignSelf: 'flex-start', maxWidth: '85%', width: '100%' }}>
                <Card size="small" title="诊断报告" extra={<Tag>{(turn.traceId ?? '').slice(0, 8)}</Tag>}>
                  <ReportView report={turn.report} />
                </Card>
              </div>
            )
          }
          if (turn.role === 'clarify') {
            return (
              <div key={i} style={{ alignSelf: 'flex-start', maxWidth: '85%' }}>
                <Alert type="info" showIcon message="需要补充信息" description={turn.question} />
              </div>
            )
          }
          return (
            <div key={i} style={{ alignSelf: 'flex-start', width: '100%' }}>
              <Alert
                type="error"
                showIcon
                message="检测到高风险操作，需要二次确认"
                description={
                  <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
                    <span>{turn.warning}</span>
                    <Space wrap>
                      {turn.keywords.map((k) => (
                        <Tag key={k} color="red">{k}</Tag>
                      ))}
                    </Space>
                    <Button danger onClick={() => setRiskSession(turn)}>
                      前往确认
                    </Button>
                  </div>
                }
              />
            </div>
          )
        })}
        {loading && (
          <div style={{ alignSelf: 'center', display: 'flex', alignItems: 'center', gap: 8 }}>
            <Spin />
            <Typography.Text type="secondary">正在检索知识库并推理...</Typography.Text>
          </div>
        )}
      </div>

      <div style={{ paddingTop: 12 }}>
        {pendingSession ? (
          <Space.Compact style={{ width: '100%' }}>
            <Input
              placeholder="回答系统的追问以继续诊断..."
              value={answer}
              onChange={(e) => setAnswer(e.target.value)}
              onPressEnter={continueDiagnose}
              disabled={loading}
            />
            <Button type="primary" onClick={continueDiagnose} loading={loading}>
              回答
            </Button>
          </Space.Compact>
        ) : (
          <Space.Compact style={{ width: '100%' }}>
            <Input
              placeholder="描述故障现象（设备型号、故障代码、症状）..."
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onPressEnter={() => startDiagnose(input)}
              disabled={loading}
            />
            <Button
              type="primary"
              icon={<SendOutlined />}
              onClick={() => startDiagnose(input)}
              loading={loading}
            >
              开始诊断
            </Button>
          </Space.Compact>
        )}
      </div>

      <Modal
        open={Boolean(riskSession)}
        title="高风险操作二次确认（将写入不可篡改审计日志）"
        okText="确认，我已了解风险"
        okButtonProps={{ danger: true }}
        cancelText="取消"
        onCancel={() => setRiskSession(null)}
        onOk={confirmRisk}
        confirmLoading={loading}
      >
        <Alert
          type="warning"
          showIcon
          message={riskSession?.warning}
          description="继续执行前请确认现场安全措施已到位（断电、挂牌、防护装备）。确认记录包含工号、时间与备注。"
          style={{ marginBottom: 16 }}
        />
        <Input.TextArea
          rows={3}
          placeholder="确认备注（如：已穿戴绝缘装备，已挂牌上锁）"
          value={confirmComment}
          onChange={(e) => setConfirmComment(e.target.value)}
        />
      </Modal>
    </div>
  )
}
