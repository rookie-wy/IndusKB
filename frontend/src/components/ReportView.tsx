import { Card, Descriptions, Steps, Table, Tag, Typography } from 'antd'
import type { DiagnosisReport } from '@/api/types'

const probabilityColor = (p: string): string => {
  switch (p) {
    case '高':
      return 'red'
    case '低':
      return 'green'
    default:
      return 'orange'
  }
}

/** 结构化诊断报告渲染（可能原因/排查步骤/备件/出处）。 */
export default function ReportView({ report }: { report: DiagnosisReport }) {
  if (!report) return null

  if (report.method === 'simple_qa' && report.answer) {
    return <Typography.Paragraph style={{ marginBottom: 0 }}>{report.answer}</Typography.Paragraph>
  }

  const causes = report.possible_causes ?? []

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
      {report.summary && <Typography.Paragraph strong>{report.summary}</Typography.Paragraph>}

      {causes.length > 0 && (
        <Card size="small" title="可能原因（按概率排序）">
          {causes.map((cause, i) => (
            <div key={i} style={{ marginBottom: causes.length - 1 === i ? 0 : 12 }}>
              <Typography.Text strong>
                {i + 1}. {cause.cause}
              </Typography.Text>{' '}
              <Tag color={probabilityColor(cause.probability)}>概率：{cause.probability}</Tag>
              {cause.steps?.length > 0 && (
                <Steps
                  size="small"
                  direction="vertical"
                  style={{ marginTop: 8 }}
                  current={-1}
                  items={cause.steps.map((s) => ({ title: s }))}
                />
              )}
            </div>
          ))}
        </Card>
      )}

      {(report.steps?.length ?? 0) > 0 && causes.length === 0 && (
        <Card size="small" title="排查步骤">
          <Steps
            size="small"
            direction="vertical"
            current={-1}
            items={report.steps!.map((s) => ({ title: s }))}
          />
        </Card>
      )}

      {(report.spare_parts?.length ?? 0) > 0 && (
        <Card size="small" title="所需备件">
          <ul style={{ margin: 0, paddingLeft: 20 }}>
            {report.spare_parts!.map((p, i) => (
              <li key={i}>{p}</li>
            ))}
          </ul>
        </Card>
      )}

      {(report.references?.length ?? 0) > 0 && (
        <Card size="small" title="出处（溯源）">
          <ul style={{ margin: 0, paddingLeft: 20 }}>
            {report.references!.map((r, i) => (
              <li key={i}>{r}</li>
            ))}
          </ul>
        </Card>
      )}

      {typeof report.top_score === 'number' && (
        <Descriptions size="small" column={1}>
          <Descriptions.Item label="检索置信度">
            {(report.top_score * 100).toFixed(1)}%
          </Descriptions.Item>
        </Descriptions>
      )}
    </div>
  )
}

export function RiskTag({ keywords }: { keywords: string[] }) {
  return (
    <Table
      size="small"
      showHeader={false}
      pagination={false}
      dataSource={keywords.map((k) => ({ k }))}
      columns={[{ dataIndex: 'k', render: (k: string) => <Tag color="red">{k}</Tag> }]}
      rowKey="k"
    />
  )
}
