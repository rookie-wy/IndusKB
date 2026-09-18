import { Button, Card, Table, Typography } from 'antd'
import { ReloadOutlined } from '@ant-design/icons'
import dayjs from 'dayjs'
import { usePagedList } from '@/api/usePagedList'
import type { AuditItem } from '@/api/types'

export default function Audit() {
  const { items, total, page, pageSize, loading, reload, onPageChange } =
    usePagedList<AuditItem>('/high-risk/audit')

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
      <Typography.Title level={4} style={{ marginTop: 0 }}>
        高风险操作审计日志
      </Typography.Title>
      <Card
        size="small"
        title="确认记录（只追加，支持导出对接第三方审计）"
        extra={
          <Button icon={<ReloadOutlined />} onClick={reload} loading={loading}>
            刷新
          </Button>
        }
      >
        <Table<AuditItem>
          rowKey="id"
          size="small"
          loading={loading}
          dataSource={items}
          pagination={{
            current: page,
            pageSize,
            total,
            showSizeChanger: true,
            showTotal: (t) => `共 ${t} 条`,
            onChange: onPageChange,
          }}
          expandable={{
            expandedRowRender: (record) => (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
                <Typography.Text type="secondary">原始建议：</Typography.Text>
                <Typography.Paragraph style={{ marginBottom: 0 }} code>
                  {record.original_suggestion}
                </Typography.Paragraph>
                <Typography.Text type="secondary">确认备注：{record.user_comment}</Typography.Text>
              </div>
            ),
          }}
          columns={[
            { title: '操作员', dataIndex: 'user_id', width: 120 },
            {
              title: '风险描述',
              dataIndex: 'risk_description',
              ellipsis: true,
            },
            { title: '会话', dataIndex: 'session_id', width: 140, ellipsis: true },
            { title: 'Trace', dataIndex: 'trace_id', width: 140, ellipsis: true },
            {
              title: '确认时间',
              dataIndex: 'created_at',
              width: 180,
              render: (v: string) => dayjs(v).format('YYYY-MM-DD HH:mm:ss'),
            },
          ]}
        />
      </Card>
    </div>
  )
}
