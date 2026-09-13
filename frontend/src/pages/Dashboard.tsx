import { useEffect, useState } from 'react'
import { Card, Col, Row, Spin, Statistic, Typography } from 'antd'
import {
  DatabaseOutlined,
  DesktopOutlined,
  FileTextOutlined,
  SafetyCertificateOutlined,
  ShareAltOutlined,
  ToolOutlined,
} from '@ant-design/icons'
import { http, unwrap } from '@/api/client'
import type { Stats } from '@/api/types'

const cards: { key: string; title: string; icon: React.ReactNode }[] = [
  { key: 'documents', title: '知识文档', icon: <FileTextOutlined /> },
  { key: 'cases', title: '案例总数', icon: <DatabaseOutlined /> },
  { key: 'devices', title: '设备台账', icon: <DesktopOutlined /> },
  { key: 'fault_records', title: '维修记录', icon: <ToolOutlined /> },
  { key: 'quick_shared', title: '已沉淀案例', icon: <ShareAltOutlined /> },
  { key: 'high_risk_audit', title: '高风险确认', icon: <SafetyCertificateOutlined /> },
]

export default function Dashboard() {
  const [stats, setStats] = useState<Stats | null>(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    unwrap<Stats>(http.get('/stats'))
      .then(setStats)
      .catch(() => undefined)
      .finally(() => setLoading(false))
  }, [])

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
      <Typography.Title level={4} style={{ marginTop: 0 }}>
        运营看板
      </Typography.Title>
      {loading ? (
        <div style={{ textAlign: 'center', padding: 48 }}>
          <Spin />
        </div>
      ) : (
        <Row gutter={[16, 16]}>
          {cards.map((c) => (
            <Col xs={12} md={8} lg={4} key={c.key}>
              <Card size="small">
                <Statistic title={c.title} value={stats?.[c.key] ?? 0} prefix={c.icon} />
              </Card>
            </Col>
          ))}
        </Row>
      )}
    </div>
  )
}
