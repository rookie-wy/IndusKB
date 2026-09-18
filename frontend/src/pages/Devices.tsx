import { useState } from 'react'
import {
  Button,
  Card,
  Form,
  Input,
  Modal,
  Popconfirm,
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
import type { Device } from '@/api/types'

interface DeviceFormValues {
  model: string
  serial_number?: string
  subsystem?: string
  location?: string
}

export default function Devices() {
  const [modalOpen, setModalOpen] = useState(false)
  const [editing, setEditing] = useState<Device | null>(null)
  const [submitting, setSubmitting] = useState(false)
  const [form] = Form.useForm<DeviceFormValues>()
  const { items, total, page, pageSize, loading, reload, onPageChange } =
    usePagedList<Device>('/devices')

  const openCreate = () => {
    setEditing(null)
    form.resetFields()
    setModalOpen(true)
  }

  const openEdit = (device: Device) => {
    setEditing(device)
    form.setFieldsValue({
      model: device.model,
      serial_number: device.serial_number,
      subsystem: device.subsystem,
      location: device.location,
    })
    setModalOpen(true)
  }

  const submit = async () => {
    const values = await form.validateFields()
    setSubmitting(true)
    try {
      if (editing) {
        await unwrap(http.put(`/devices/${editing.id}`, values))
        message.success('设备资料已更新')
      } else {
        await unwrap(http.post('/devices', values))
        message.success('设备已登记')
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

  const remove = async (device: Device) => {
    try {
      await unwrap(http.delete(`/devices/${device.id}`))
      message.success('设备已删除（历史维修记录保留）')
      reload()
    } catch {
      // 错误提示由 axios 拦截器统一处理
    }
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
      <Typography.Title level={4} style={{ marginTop: 0 }}>
        设备台账
      </Typography.Title>

      <Card
        size="small"
        title="设备列表"
        extra={
          <>
            <Button
              type="primary"
              icon={<PlusOutlined />}
              onClick={openCreate}
              style={{ marginRight: 8 }}
            >
              登记设备
            </Button>
            <Button icon={<ReloadOutlined />} onClick={reload} loading={loading}>
              刷新
            </Button>
          </>
        }
      >
        <Table<Device>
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
            { title: '型号', dataIndex: 'model' },
            {
              title: '序列号',
              dataIndex: 'serial_number',
              render: (v: string) => v || <Tag>未填写</Tag>,
            },
            {
              title: '子系统',
              dataIndex: 'subsystem',
              render: (v: string) => v || <Tag>未填写</Tag>,
            },
            { title: '位置', dataIndex: 'location' },
            {
              title: '登记时间',
              dataIndex: 'created_at',
              width: 180,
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
                    title="删除该设备？"
                    description="历史维修记录会保留（设备关联置空），此操作不可撤销。"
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
        title={editing ? '编辑设备' : '登记设备'}
        open={modalOpen}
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
          <Form.Item name="model" label="设备型号" rules={[{ required: true, message: '请输入型号' }]}>
            <Input placeholder="AH-850" />
          </Form.Item>
          <Form.Item name="serial_number" label="序列号">
            <Input placeholder="SN2026-001" />
          </Form.Item>
          <Form.Item name="subsystem" label="子系统">
            <Input placeholder="液压 / 电气 / 控制" />
          </Form.Item>
          <Form.Item name="location" label="安装位置">
            <Input placeholder="一号车间 3 号线" />
          </Form.Item>
        </Form>
      </Modal>
    </div>
  )
}
