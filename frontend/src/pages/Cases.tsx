import { useCallback, useEffect, useState } from 'react'
import {
  Button,
  Card,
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
import type { DocumentItem, FaultRecord } from '@/api/types'

export default function Cases() {
  const [items, setItems] = useState<DocumentItem[]>([])
  const [records, setRecords] = useState<FaultRecord[]>([])
  const [loading, setLoading] = useState(false)
  const [modalOpen, setModalOpen] = useState(false)
  const [submitting, setSubmitting] = useState(false)
  const [form] = Form.useForm()

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const [cases, faultRecords] = await Promise.all([
        unwrap<{ items: DocumentItem[] }>(http.get('/cases')),
        unwrap<{ items: FaultRecord[] }>(http.get('/fault-records')),
      ])
      setItems(cases.items ?? [])
      setRecords(faultRecords.items ?? [])
    } catch {
      // 拦截器已提示
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    void load()
  }, [load])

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
      void load()
    } catch {
      // 拦截器已提示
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
            <Button icon={<ReloadOutlined />} onClick={() => void load()} loading={loading}>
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
          pagination={{ pageSize: 10 }}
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
                label: `${r.fault_code || '无代码'} · ${r.symptoms.slice(0, 30)}${r.is_quick_shared ? '（已分享）' : ''}`,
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
    </div>
  )
}
