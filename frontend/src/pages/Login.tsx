import { useState } from 'react'
import { Button, Card, Form, Input, Typography, message } from 'antd'
import { useNavigate } from 'react-router-dom'
import { http, unwrap } from '@/api/client'
import { useAuth } from '@/auth/AuthContext'
import type { LoginResult } from '@/api/types'

export default function Login() {
  const [loading, setLoading] = useState(false)
  const navigate = useNavigate()
  const { login } = useAuth()

  const onFinish = async (values: { username: string; password: string }) => {
    setLoading(true)
    try {
      const data = await unwrap<LoginResult>(http.post('/auth/login', values))
      // 必须走 AuthContext：仅写 localStorage 不会触发重渲染，会被 RequireAuth 弹回登录页
      login(data.token, data.user)
      message.success(`欢迎，${data.user.username}`)
      navigate('/dashboard', { replace: true })
    } catch {
      // 错误提示由 axios 拦截器统一处理
    } finally {
      setLoading(false)
    }
  }

  return (
    <div
      style={{
        minHeight: '100vh',
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        background: 'linear-gradient(135deg, #0f2540 0%, #16385f 60%, #1d4e89 100%)',
      }}
    >
      <Card style={{ width: 380, boxShadow: '0 8px 32px rgba(0,0,0,0.25)' }}>
        <Typography.Title level={4} style={{ textAlign: 'center', marginBottom: 4 }}>
          IndusKB 智能诊断平台
        </Typography.Title>
        <Typography.Paragraph
          type="secondary"
          style={{ textAlign: 'center', marginBottom: 24 }}
        >
          工业设备售后知识库 Agent
        </Typography.Paragraph>
        <Form layout="vertical" onFinish={onFinish}>
          <Form.Item name="username" label="用户名" rules={[{ required: true, message: '请输入用户名' }]}>
            <Input placeholder="admin" autoFocus />
          </Form.Item>
          <Form.Item name="password" label="密码" rules={[{ required: true, message: '请输入密码' }]}>
            <Input.Password placeholder="••••••••" />
          </Form.Item>
          <Button type="primary" htmlType="submit" block loading={loading}>
            登 录
          </Button>
        </Form>
      </Card>
    </div>
  )
}
