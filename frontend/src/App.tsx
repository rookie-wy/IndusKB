import { HashRouter, Navigate, Route, Routes } from 'react-router-dom'
import { ConfigProvider } from 'antd'
import zhCN from 'antd/locale/zh_CN'
import { AuthProvider, useAuth } from '@/auth/AuthContext'
import AppLayout from '@/components/AppLayout'
import Login from '@/pages/Login'
import Dashboard from '@/pages/Dashboard'
import Diagnose from '@/pages/Diagnose'
import Documents from '@/pages/Documents'
import Cases from '@/pages/Cases'
import Devices from '@/pages/Devices'
import FaultRecords from '@/pages/FaultRecords'
import Audit from '@/pages/Audit'

function RequireAuth({ children }: { children: React.ReactNode }) {
  const { isAuthenticated } = useAuth()
  if (!isAuthenticated) return <Navigate to="/login" replace />
  return <>{children}</>
}

/** 管理员专属路由守卫：菜单已隐藏，此处防止直接改 hash 绕过。 */
function RequireAdmin({ children }: { children: React.ReactNode }) {
  const { isAuthenticated, isAdmin } = useAuth()
  if (!isAuthenticated) return <Navigate to="/login" replace />
  if (!isAdmin) return <Navigate to="/dashboard" replace />
  return <>{children}</>
}

export default function App() {
  return (
    <ConfigProvider locale={zhCN}>
      <AuthProvider>
        <HashRouter>
          <Routes>
            <Route path="/login" element={<Login />} />
            <Route
              path="/"
              element={
                <RequireAuth>
                  <AppLayout />
                </RequireAuth>
              }
            >
              <Route index element={<Navigate to="/dashboard" replace />} />
              <Route path="dashboard" element={<Dashboard />} />
              <Route path="diagnose" element={<Diagnose />} />
              <Route path="documents" element={<Documents />} />
              <Route path="cases" element={<Cases />} />
              <Route path="devices" element={<Devices />} />
              <Route path="fault-records" element={<FaultRecords />} />
              <Route
                path="audit"
                element={
                  <RequireAdmin>
                    <Audit />
                  </RequireAdmin>
                }
              />
            </Route>
            <Route path="*" element={<Navigate to="/dashboard" replace />} />
          </Routes>
        </HashRouter>
      </AuthProvider>
    </ConfigProvider>
  )
}
