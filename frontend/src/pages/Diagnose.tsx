import { useRef, useState } from 'react'
import {
  Alert,
  Button,
  Card,
  Input,
  Modal,
  Space,
  Spin,
  Tag,
  Typography,
  message,
} from 'antd'
import { SendOutlined } from '@ant-design/icons'
import { http, unwrap } from '@/api/client'
import type { DiagnoseResult, DiagnosisReport } from '@/api/types'
import ReportView from '@/components/ReportView'

type Turn =
  | { role: 'user'; text: string }
  | { role: 'assistant'; report: DiagnosisReport; traceId: string; sessionId: string }
  | { role: 'clarify'; question: string; sessionId: string }
  | { role: 'risk'; sessionId: string; keywords: string[]; warning: string }

export default function Diagnose() {
  const [turns, setTurns] = useState<Turn[]>([])
  const [input, setInput] = useState('')
  const [answer, setAnswer] = useState('')
  const [pendingSession, setPendingSession] = useState<string | null>(null)
  const [riskSession, setRiskSession] = useState<Turn & { role: 'risk' } | null>(null)
  const [confirmComment, setConfirmComment] = useState('')
  const [loading, setLoading] = useState(false)
  const listRef = useRef<HTMLDivElement>(null)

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
    setTimeout(() => listRef.current?.scrollTo({ top: 1e9, behavior: 'smooth' }), 60)
  }

  const startDiagnose = async (query: string) => {
    if (!query.trim()) return
    setTurns((t) => [...t, { role: 'user', text: query }])
    setInput('')
    setLoading(true)
    try {
      const data = await unwrap<DiagnoseResult>(http.post('/diagnose/agent', { query }))
      applyDiagnoseResult(data)
    } catch {
      // 拦截器已提示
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
      // 拦截器已提示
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
      // 拦截器已提示
    } finally {
      setLoading(false)
    }
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', height: 'calc(100vh - 140px)' }}>
      <Typography.Title level={4} style={{ marginTop: 0 }}>
        智能诊断
      </Typography.Title>
      <div
        ref={listRef}
        style={{ flex: 1, overflowY: 'auto', display: 'flex', flexDirection: 'column', gap: 12, paddingRight: 4 }}
      >
        {turns.length === 0 && (
          <Card size="small" style={{ background: '#fafafa' }}>
            <Typography.Text type="secondary">
              描述故障现象开始诊断，例如：「注塑机 AH-850 射出单元压力不稳」。系统将自动检索知识库，
              置信度不足时会主动追问，诊断建议包含高风险操作时强制二次确认。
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
                <Card size="small" title="诊断报告" extra={<Tag>{turn.traceId.slice(0, 8)}</Tag>}>
                  <ReportView report={turn.report} />
                </Card>
              </div>
            )
          }
          if (turn.role === 'clarify') {
            return (
              <div key={i} style={{ alignSelf: 'flex-start', maxWidth: '85%' }}>
                <Alert
                  type="info"
                  showIcon
                  message="需要补充信息"
                  description={turn.question}
                />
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
          <div style={{ alignSelf: 'center' }}>
            <Spin tip="正在检索知识库并推理..." />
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
