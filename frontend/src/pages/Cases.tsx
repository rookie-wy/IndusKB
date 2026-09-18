import { useCallback, useEffect, useState } from 'react'
import {
  Alert,
  Button,
  Card,
  Descriptions,
  Drawer,
  Form,
  Input,
  Modal,
  Select,
  Table,
  Tag,
  Typography,
  message,
} from 'antd'
import { PlusOutlined, ReloadOutlined } from '@ant-design/icons'
import dayjs from 'dayjs'
import { http, unwrap } from '@/api/client'
import { usePagedList } from '@/api/usePagedList'
import type { CaseDetail, DocumentItem, FaultRecord, PageResult } from '@/api/types'

export default function Cases() {
  const [records, setRecords] = useState<FaultRecord[]>([])
  const [modalOpen, setModalOpen] = useState(false)
  const [submitting, setSubmitting] = useState(false)
  const [detail, setDetail] = useState<CaseDetail | null>(null)
  const [detailLoading, setDetailLoading] = useState(false)
  const [form] = Form.useForm()
  const { items, total, page, pageSize, loading, reload, onPageChange } =
    usePagedList<DocumentItem>('/cases')

  // 维修记录用于下拉选择，取一页足够量（后端上限 100）
  const loadRecords = useCallback(async () => {
    try {
      const data = await unwrap<PageResult<FaultRecord>>(
        http.get('/fault-records', { params: { limit: 100, offset: 0 } }),
      )
      setRecords(data.items ?? [])
    } catch {
      // 错误提示由 axios 拦截器统一处理
    }
  }, [])

  useEffect(() => {
    void loadRecords()
  }, [loadRecords])

  // 打开案例详情：临时案例会被计入浏览（24h 内达 5 次进入审核流程，A13）。
  const openDetail = async (row: DocumentItem) => {
    setDetail(row)
    setDetailLoading(true)
    try {
      const data = await unwrap<CaseDetail>(http.get(`/cases/${row.id}`))
      setDetail(data)
      if (data.notify_review) {
        message.info('该临时案例浏览量已达阈值，已通知知识工程师审核')
      }
    } catch {
      // 错误提示由 axios 拦截器统一处理
    } finally {
      setDetailLoading(false)
    }
  }

  const submit = async () => {
    const values = await form.validateFields()
    setSubmitting(true)
    try {
      await unwrap(http.post('/cases/quick-share', {
        fault_record_id: values.fault_record_id,
        summary: values.summary,
      }))
      message.success('案例已发布（临时案例带「待审核」水印，24h 内被查看 5 次将自动进入审核）')
      setModalOpen(false)
      form.resetFields()
      reload()
      void loadRecords()
    } catch {
      // 错误提示由 axios 拦截器统一处理
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
      <Typography.Title level={4} style={{ marginTop: 0 }}>
        案例中心
      </Typography.Title>

      <Card
        size="small"
        title="案例列表"
        extra={
          <>
            <Button
              type="primary"
              icon={<PlusOutlined />}
              onClick={() => setModalOpen(true)}
              style={{ marginRight: 8 }}
            >
              快速分享案例
            </Button>
            <Button icon={<ReloadOutlined />} onClick={reload} loading={loading}>
              刷新
            </Button>
          </>
        }
      >
        <Table<DocumentItem>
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
          columns={[
            {
              title: '标题',
              dataIndex: 'title',
              render: (t: string, row) => (
                <>
                  {t} {row.doc_type === 'tmp_case' && <Tag color="warning">待审核</Tag>}
                </>
              ),
            },
            { title: '类型', dataIndex: 'doc_type', width: 100, render: (t) => <Tag>{t}</Tag> },
            { title: '知识块数', dataIndex: 'chunks_count', width: 100 },
            {
              title: '发布时间',
              dataIndex: 'created_at',
              width: 180,
              render: (v: string) => dayjs(v).format('YYYY-MM-DD HH:mm'),
            },
            {
              title: '操作',
              width: 90,
              render: (_, row) => (
                <Button type="link" size="small" onClick={() => void openDetail(row)}>
                  详情
                </Button>
              ),
            },
          ]}
        />
      </Card>

      <Modal
        open={modalOpen}
        title="快速分享维修案例（临时知识秒级入库）"
        okText="发布"
        cancelText="取消"
        onCancel={() => setModalOpen(false)}
        onOk={submit}
        confirmLoading={submitting}
      >
        <Form form={form} layout="vertical">
          <Form.Item name="fault_record_id" label="关联维修记录" rules={[{ required: true, message: '请选择维修记录' }]}>
            <Select
              placeholder="选择维修记录"
              showSearch
              optionFilterProp="label"
              options={records.map((r) => ({
                value: r.id,
                // symptoms 在库中为 NOT NULL，但仍做空值兜底，避免脏数据导致渲染崩溃
                label: `${r.fault_code || '无代码'} · ${(r.symptoms ?? '').slice(0, 30)}${r.is_quick_shared ? '（已分享）' : ''}`,
              }))}
            />
          </Form.Item>
          <Form.Item
            name="summary"
            label="案例总结"
            rules={[{ required: true, message: '请填写本次诊断总结' }]}
          >
            <Input.TextArea
              rows={4}
              placeholder="例如：油泵磨损导致压力不稳，更换油泵总成后恢复正常。"
            />
          </Form.Item>
        </Form>
      </Modal>

      <Drawer
        title="案例详情"
        width={480}
        open={Boolean(detail)}
        onClose={() => setDetail(null)}
        loading={detailLoading}
      >
        {detail && (
          <>
            {detail.doc_type === 'tmp_case' && (
              <Alert
                type="warning"
                showIcon
                style={{ marginBottom: 16 }}
                message="临时案例（待审核）"
                description={
                  detail.notify_review
                    ? `已浏览 ${detail.views ?? 0} 次，达到审核阈值，已通知知识工程师复核转正。`
                    : `24h 内被查看 5 次将自动进入审核流程；当前浏览 ${detail.views ?? 0} 次。`
                }
              />
            )}
            <Descriptions column={1} size="small" bordered>
              <Descriptions.Item label="标题">{detail.title}</Descriptions.Item>
              <Descriptions.Item label="案例 ID">
                <Typography.Text code copyable>
                  {detail.id}
                </Typography.Text>
              </Descriptions.Item>
              <Descriptions.Item label="类型">
                <Tag>{detail.doc_type}</Tag>
              </Descriptions.Item>
              <Descriptions.Item label="知识块数">{detail.chunks_count}</Descriptions.Item>
              <Descriptions.Item label="版本">{detail.version}</Descriptions.Item>
              <Descriptions.Item label="发布时间">
                {dayjs(detail.created_at).format('YYYY-MM-DD HH:mm:ss')}
              </Descriptions.Item>
            </Descriptions>
          </>
        )}
      </Drawer>
    </div>
  )
}
