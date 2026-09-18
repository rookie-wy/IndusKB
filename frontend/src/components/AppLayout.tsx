import { Layout, Menu, Button, theme } from 'antd'
import {
  MessageOutlined,
  FileTextOutlined,
  DatabaseOutlined,
  DesktopOutlined,
  ToolOutlined,
  SafetyCertificateOutlined,
  DashboardOutlined,
  LogoutOutlined,
} from '@ant-design/icons'
import { Link, Outlet, useLocation } from 'react-router-dom'
import { useAuth } from '@/auth/AuthContext'

const { Header, Sider, Content } = Layout

const menuItems = [
  { key: '/dashboard', icon: <DashboardOutlined />, label: <Link to="/dashboard">看板</Link> },
  { key: '/diagnose', icon: <MessageOutlined />, label: <Link to="/diagnose">智能诊断</Link> },
  { key: '/documents', icon: <FileTextOutlined />, label: <Link to="/documents">知识文档</Link> },
  { key: '/cases', icon: <DatabaseOutlined />, label: <Link to="/cases">案例中心</Link> },
  { key: '/devices', icon: <DesktopOutlined />, label: <Link to="/devices">设备台账</Link> },
  { key: '/fault-records', icon: <ToolOutlined />, label: <Link to="/fault-records">维修记录</Link> },
  { key: '/audit', icon: <SafetyCertificateOutlined />, label: <Link to="/audit">高风险审计</Link> },
]

export default function AppLayout() {
  const location = useLocation()
  const { user, isAdmin, logout } = useAuth()
  const { token: themeToken } = theme.useToken()

  const items = isAdmin ? menuItems : menuItems.filter((m) => m.key !== '/audit')

  return (
    <Layout style={{ minHeight: '100vh' }}>
      <Sider collapsible theme="dark">
        <div
          style={{
            color: '#fff',
            padding: 16,
            fontSize: 16,
            fontWeight: 600,
            letterSpacing: 1,
          }}
        >
          IndusKB
        </div>
        <Menu
          theme="dark"
          mode="inline"
          selectedKeys={[location.pathname]}
          items={items}
        />
      </Sider>
      <Layout>
        <Header
          style={{
            background: themeToken.colorBgContainer,
            display: 'flex',
            justifyContent: 'flex-end',
            alignItems: 'center',
            gap: 12,
            paddingInline: 24,
          }}
        >
          <span style={{ color: themeToken.colorTextSecondary }}>
            {user?.username ?? '未登录'}（{user?.role ?? '-'}）
          </span>
          <Button icon={<LogoutOutlined />} type="text" onClick={logout}>
            退出
          </Button>
        </Header>
        <Content style={{ margin: 16 }}>
          <div
            style={{
              background: themeToken.colorBgContainer,
              borderRadius: 8,
              padding: 24,
              minHeight: 'calc(100vh - 48px - 64px)',
            }}
          >
            <Outlet />
          </div>
        </Content>
      </Layout>
    </Layout>
  )
}
