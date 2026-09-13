import { useCallback, useEffect, useState } from 'react'
import {
  Button,
  Card,
  Table,
  Tag,
  Typography,
  Upload,
  message,
  type UploadFile,
} from 'antd'
import { InboxOutlined, ReloadOutlined } from '@ant-design/icons'
import dayjs from 'dayjs'
import { http, unwrap } from '@/api/client'
import type { DocumentItem } from '@/api/types'

const statusTag = (s: string) => {
  switch (s) {
    case 'active':
      return <Tag color="success">已生效</Tag>
    case 'processing':
      return <Tag color="processing">处理中</Tag>
    case 'failed':
      return <Tag color="error">失败</Tag>
    default:
      return <Tag>{s}</Tag>
  }
}

export default function Documents() {
  const [items, setItems] = useState<DocumentItem[]>([])
  const [loading, setLoading] = useState(false)
  const [uploading, setUploading] = useState(false)

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const data = await unwrap<{ items: DocumentItem[] }>(http.get('/documents'))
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

  const customUpload = async (file: UploadFile) => {
    setUploading(true)
    try {
      const form = new FormData()
      form.append('file', file as unknown as File)
      const data = await unwrap<{ document_id: string; chunks_count: number; status: string }>(
        http.post('/documents/upload', form, { headers: { 'Content-Type': 'multipart/form-data' } }),
      )
      if (data.status === 'duplicate') {
        message.info('文件内容重复，已返回既有文档')
      } else {
        message.success(`上传成功，已向量化 ${data.chunks_count} 个知识块`)
      }
      void load()
    } catch {
      // 拦截器已提示
    } finally {
      setUploading(false)
    }
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
      <Typography.Title level={4} style={{ marginTop: 0 }}>
        知识文档管理
      </Typography.Title>

      <Card size="small">
        <Upload.Dragger
          multiple
          showUploadList={false}
          customRequest={({ file }) => void customUpload(file as UploadFile)}
          accept=".pdf,.png,.jpg,.jpeg,.docx,.xlsx,.txt,.md"
          disabled={uploading}
        >
          <p className="ant-upload-drag-icon">
            <InboxOutlined />
          </p>
          <p className="ant-upload-text">点击或拖拽上传设备手册 / 故障代码表 / 维修报告</p>
          <p className="ant-upload-hint">
            支持 PDF、图片、docx、xlsx、txt、md；系统自动解析、分块并向量化入库
          </p>
        </Upload.Dragger>
      </Card>

      <Card
        size="small"
        title="文档列表"
        extra={
          <Button icon={<ReloadOutlined />} onClick={() => void load()} loading={loading}>
            刷新
          </Button>
        }
      >
        <Table<DocumentItem>
          rowKey="id"
          size="small"
          loading={loading}
          dataSource={items}
          pagination={{ pageSize: 10 }}
          columns={[
            { title: '标题', dataIndex: 'title' },
            { title: '类型', dataIndex: 'doc_type', width: 100, render: (t) => <Tag>{t}</Tag> },
            { title: '状态', dataIndex: 'status', width: 100, render: statusTag },
            { title: '知识块数', dataIndex: 'chunks_count', width: 100 },
            {
              title: '上传时间',
              dataIndex: 'created_at',
              width: 180,
              render: (v: string) => dayjs(v).format('YYYY-MM-DD HH:mm'),
            },
          ]}
        />
      </Card>
    </div>
  )
}
