import { useCallback, useEffect, useState } from 'react'
import {
  Button,
  Card,
  Form,
  Input,
  Modal,
  Popconfirm,
  Select,
  Space,
  Table,
  Tag,
  Typography,
  message,
} from 'antd'
import { DeleteOutlined, EditOutlined, PlusOutlined, ReloadOutlined } from '@ant-design/icons'
import dayjs from 'dayjs'
import { http, unwrap } from '@/api/client'
import { usePagedList } from '@/api/usePagedList'
import type { Device, FaultRecord, PageResult } from '@/api/types'

interface PartsRow {
  code?: string
  name?: string
}

interface RecordFormValues {
  device_id?: string
  fault_code?: string
  symptoms: string
  diagnosis?: string
  solution?: string
  status?: string
  parts_used?: PartsRow[]
}

const statusTag = (s: string) => {
  switch (s) {
    case 'open':
      return <Tag color="processing">处理中</Tag>
    case 'closed':
      return <Tag color="success">已闭环</Tag>
    default:
      return <Tag>{s}</Tag>
  }
}

/** 备件以「编码|名称」每行一条录入，提交时转为结构化数组（与后端 JSON 列一致）。 */
function partsToText(parts: FaultRecord['parts_used']): string {
  if (!Array.isArray(parts)) return ''
  return parts.map((p) => [p.code, p.name].filter(Boolean).join('|')).join('\n')
}

function textToParts(text?: string): PartsRow[] {
  if (!text?.trim()) return []
  return text
    .split('\n')
    .map((line) => line.trim())
    .filter(Boolean)
    .map((line) => {
      const [code, name] = line.split('|')
      return { code: (code ?? '').trim(), name: (name ?? '').trim() }
    })
}

export default function FaultRecords() {
  const [devices, setDevices] = useState<Device[]>([])
  const [modalOpen, setModalOpen] = useState(false)
  const [editing, setEditing] = useState<FaultRecord | null>(null)
  const [submitting, setSubmitting] = useState(false)
  const [form] = Form.useForm<RecordFormValues>()
  const { items, total, page, pageSize, loading, reload, onPageChange } =
    usePagedList<FaultRecord>('/fault-records')

  const loadDevices = useCallback(async () => {
    try {
      const data = await unwrap<PageResult<Device>>(
        http.get('/devices', { params: { limit: 100, offset: 0 } }),
      )
      setDevices(data.items ?? [])
    } catch {
      // 错误提示由 axios 拦截器统一处理
    }
  }, [])

  useEffect(() => {
    void loadDevices()
  }, [loadDevices])

  const openCreate = () => {
    setEditing(null)
    form.resetFields()
    form.setFieldsValue({ status: 'open' })
    setModalOpen(true)
  }

  const openEdit = (record: FaultRecord) => {
    setEditing(record)
    form.setFieldsValue({
      device_id: record.device_id ?? undefined,
      fault_code: record.fault_code,
      symptoms: record.symptoms,
      diagnosis: record.diagnosis,
      solution: record.solution,
      status: record.status,
      parts_used: Array.isArray(record.parts_used) ? record.parts_used : [],
    })
    setModalOpen(true)
  }

  const submit = async () => {
    const values = await form.validateFields()
    const payload = {
      device_id: values.device_id ?? '',
      fault_code: values.fault_code ?? '',
      symptoms: values.symptoms,
      diagnosis: values.diagnosis ?? '',
      solution: values.solution ?? '',
      status: values.status ?? 'open',
      parts_used: values.parts_used?.filter((p) => p?.code || p?.name) ?? [],
    }
    setSubmitting(true)
    try {
      if (editing) {
        await unwrap(http.put(`/fault-records/${editing.id}`, payload))
        message.success('维修记录已更新')
      } else {
        await unwrap(http.post('/fault-records', payload))
        message.success('维修记录已登记')
      }
      setModalOpen(false)
      setEditing(null)
      form.resetFields()
      reload()
    } catch {
      // 错误提示由 axios 拦截器统一处理
    } finally {
      setSubmitting(false)
    }
  }

  const remove = async (record: FaultRecord) => {
    try {
      await unwrap(http.delete(`/fault-records/${record.id}`))
      message.success('维修记录已删除')
      reload()
    } catch {
      // 错误提示由 axios 拦截器统一处理
    }
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
      <Typography.Title level={4} style={{ marginTop: 0 }}>
        维修记录
      </Typography.Title>
      <Typography.Text type="secondary">
        维修记录是「案例中心 → 快速分享」的数据来源，在此登记后即可沉淀为临时案例。
      </Typography.Text>

      <Card
        size="small"
        title="记录列表"
        extra={
          <>
            <Button
              type="primary"
              icon={<PlusOutlined />}
              onClick={openCreate}
              style={{ marginRight: 8 }}
            >
              登记记录
            </Button>
            <Button icon={<ReloadOutlined />} onClick={reload} loading={loading}>
              刷新
            </Button>
          </>
        }
      >
        <Table<FaultRecord>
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
            { title: '故障代码', dataIndex: 'fault_code', width: 110, render: (v: string) => v || '-' },
            { title: '症状', dataIndex: 'symptoms', ellipsis: true },
            { title: '诊断', dataIndex: 'diagnosis', ellipsis: true, render: (v: string) => v || '-' },
            {
              title: '状态',
              dataIndex: 'status',
              width: 100,
              render: statusTag,
            },
            {
              title: '已分享',
              dataIndex: 'is_quick_shared',
              width: 90,
              render: (v: boolean) => (v ? <Tag color="blue">是</Tag> : <Tag>否</Tag>),
            },
            {
              title: '创建时间',
              dataIndex: 'created_at',
              width: 170,
              render: (v: string) => dayjs(v).format('YYYY-MM-DD HH:mm'),
            },
            {
              title: '操作',
              width: 150,
              render: (_, row) => (
                <Space size="small">
                  <Button type="link" size="small" icon={<EditOutlined />} onClick={() => openEdit(row)}>
                    编辑
                  </Button>
                  <Popconfirm
                    title="删除该维修记录？"
                    description="已生成的临时案例不会一并删除，需在案例中心单独处理。"
                    okText="删除"
                    okButtonProps={{ danger: true }}
                    cancelText="取消"
                    onConfirm={() => remove(row)}
                  >
                    <Button type="link" size="small" danger icon={<DeleteOutlined />}>
                      删除
                    </Button>
                  </Popconfirm>
                </Space>
              ),
            },
          ]}
        />
      </Card>

      <Modal
        title={editing ? '编辑维修记录' : '登记维修记录'}
        open={modalOpen}
        width={640}
        onCancel={() => {
          setModalOpen(false)
          setEditing(null)
        }}
        onOk={submit}
        confirmLoading={submitting}
        okText="保存"
        cancelText="取消"
      >
        <Form form={form} layout="vertical">
          <Form.Item name="device_id" label="关联设备">
            <Select
              allowClear
              placeholder="选择设备（可选）"
              showSearch
              optionFilterProp="label"
              options={devices.map((d) => ({
                value: d.id,
                label: `${d.model}${d.serial_number ? ` · ${d.serial_number}` : ''}`,
              }))}
            />
          </Form.Item>
          <Form.Item name="fault_code" label="故障代码">
            <Input placeholder="E-107" />
          </Form.Item>
          <Form.Item
            name="symptoms"
            label="故障症状"
            rules={[{ required: true, message: '请填写故障症状' }]}
          >
            <Input.TextArea rows={2} placeholder="注塑机 AH-850 冷却水流量不足报警" />
          </Form.Item>
          <Form.Item name="diagnosis" label="诊断结论">
            <Input.TextArea rows={2} placeholder="冷却水泵叶轮磨损" />
          </Form.Item>
          <Form.Item name="solution" label="解决方案">
            <Input.TextArea rows={2} placeholder="更换水泵总成" />
          </Form.Item>
          <Form.Item name="status" label="状态">
            <Select
              options={[
                { value: 'open', label: '处理中' },
                { value: 'closed', label: '已闭环' },
              ]}
            />
          </Form.Item>
          <Form.Item
            name="parts_used"
            label="使用备件"
            getValueFromEvent={(e: { target: { value: string } }) => textToParts(e?.target?.value)}
            getValueProps={(value: PartsRow[]) => ({ value: partsToText(value) })}
            extra="每行一条，格式「备件编码|备件名称」"
          >
            <Input.TextArea rows={2} placeholder={'AH850-CW02|冷却水泵'} />
          </Form.Item>
        </Form>
      </Modal>
    </div>
  )
}
