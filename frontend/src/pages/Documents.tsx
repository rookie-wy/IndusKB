import { useState } from 'react'
import {
  Button,
  Card,
  Descriptions,
  Drawer,
  Space,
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
import { usePagedList } from '@/api/usePagedList'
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
  const [uploading, setUploading] = useState(false)
  const [detail, setDetail] = useState<DocumentItem | null>(null)
  const [detailLoading, setDetailLoading] = useState(false)
  const { items, total, page, pageSize, loading, reload, onPageChange } =
    usePagedList<DocumentItem>('/documents')

  // F3 要求「上传/列表/详情/状态」，详情走 GET /documents/:id 读取台账权威数据
  const openDetail = async (row: DocumentItem) => {
    setDetail(row) // 先用列表数据占位，避免抽屉空白
    setDetailLoading(true)
    try {
      const data = await unwrap<DocumentItem>(http.get(`/documents/${row.id}`))
      setDetail(data)
    } catch {
      // 错误提示由 axios 拦截器统一处理
    } finally {
      setDetailLoading(false)
    }
  }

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
      reload()
    } catch {
      // 错误提示由 axios 拦截器统一处理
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
          <Button icon={<ReloadOutlined />} onClick={reload} loading={loading}>
            刷新
          </Button>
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

      <Drawer
        title="文档详情"
        width={480}
        open={Boolean(detail)}
        onClose={() => setDetail(null)}
        loading={detailLoading}
      >
        {detail && (
          <Descriptions column={1} size="small" bordered>
            <Descriptions.Item label="标题">{detail.title}</Descriptions.Item>
            <Descriptions.Item label="文档 ID">
              <Typography.Text code copyable>
                {detail.id}
              </Typography.Text>
            </Descriptions.Item>
            <Descriptions.Item label="类型">
              <Tag>{detail.doc_type}</Tag>
            </Descriptions.Item>
            <Descriptions.Item label="状态">{statusTag(detail.status)}</Descriptions.Item>
            <Descriptions.Item label="知识块数">{detail.chunks_count}</Descriptions.Item>
            <Descriptions.Item label="版本">{detail.version}</Descriptions.Item>
            <Descriptions.Item label="上传时间">
              {dayjs(detail.created_at).format('YYYY-MM-DD HH:mm:ss')}
            </Descriptions.Item>
            {detail.status === 'failed' && (
              <Descriptions.Item label="提示">
                <Space direction="vertical" size={0}>
                  <Typography.Text type="danger">解析或向量化失败</Typography.Text>
                  <Typography.Text type="secondary">
                    同一文件可直接重新上传，系统会复用该记录重新解析。
                  </Typography.Text>
                </Space>
              </Descriptions.Item>
            )}
          </Descriptions>
        )}
      </Drawer>
    </div>
  )
}
