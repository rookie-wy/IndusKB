import { useCallback, useEffect, useState } from 'react'
import {
  Button,
  Card,
  Form,
  Input,
  Modal,
  Table,
  Typography,
  message,
} from 'antd'
import { PlusOutlined, ReloadOutlined } from '@ant-design/icons'
import dayjs from 'dayjs'
import { http, unwrap } from '@/api/client'
import type { Device } from '@/api/types'

export default function Devices() {
  const [items, setItems] = useState<Device[]>([])
  const [loading, setLoading] = useState(false)
  const [drawerOpen, setDrawerOpen] = useState(false)
  const [submitting, setSubmitting] = useState(false)
  const [form] = Form.useForm()

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const data = await unwrap<{ items: Device[] }>(http.get('/devices'))
      setItems(data.items ?? [])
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
      await unwrap(http.post('/devices', values))
      message.success('设备已登记')
      setDrawerOpen(false)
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
              onClick={() => setDrawerOpen(true)}
              style={{ marginRight: 8 }}
            >
              登记设备
            </Button>
            <Button icon={<ReloadOutlined />} onClick={() => void load()} loading={loading}>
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
          pagination={{ pageSize: 10 }}
          columns={[
            { title: '型号', dataIndex: 'model' },
            { title: '序列号', dataIndex: 'serial_number' },
            { title: '子系统', dataIndex: 'subsystem' },
            { title: '位置', dataIndex: 'location' },
            {
              title: '登记时间',
              dataIndex: 'created_at',
              width: 180,
              render: (v: string) => dayjs(v).format('YYYY-MM-DD HH:mm'),
            },
          ]}
        />
      </Card>

      <Modal
        title="登记设备"
        open={drawerOpen}
        onCancel={() => setDrawerOpen(false)}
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
