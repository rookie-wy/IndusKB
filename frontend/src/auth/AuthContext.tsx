import React, { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'
import {
  SESSION_CHANGED_EVENT,
  SESSION_EXPIRED_EVENT,
  clearSession,
  currentUser,
  getToken,
  setSession,
} from '@/api/client'

interface AuthUser {
  id?: string
  tenant_id?: string
  username: string
  role: string
}

interface AuthContextValue {
  token: string
  user: AuthUser | null
  isAuthenticated: boolean
  isAdmin: boolean
  /** 登录成功后写入会话并刷新上下文（必须调用，否则 isAuthenticated 不会更新）。 */
  login: (token: string, user: AuthUser) => void
  logout: () => void
}

const AuthContext = createContext<AuthContextValue>({
  token: '',
  user: null,
  isAuthenticated: false,
  isAdmin: false,
  login: () => undefined,
  logout: () => undefined,
})

export function AuthProvider({ children }: { children: React.ReactNode }) {
  // 初始值来自 localStorage；登录/登出必须通过 setState 触发重渲染，
  // 否则 RequireAuth 会读到过期的 token 并把用户弹回登录页。
  const [token, setToken] = useState<string>(() => getToken())
  const [user, setUser] = useState<AuthUser | null>(() => currentUser() as AuthUser | null)

  const login = useCallback((nextToken: string, nextUser: AuthUser) => {
    setSession(nextToken, nextUser)
    setToken(nextToken)
    setUser(nextUser)
  }, [])

  const logout = useCallback(() => {
    clearSession()
    setToken('')
    setUser(null)
    if (!location.hash.includes('#/login')) {
      location.hash = '#/login'
    }
  }, [])

  // 与 axios 拦截器联动：401 时同步清理内存状态（否则 RequireAuth 仍认为已登录）
  useEffect(() => {
    const sync = () => {
      setToken(getToken())
      setUser(currentUser() as AuthUser | null)
    }
    const onExpired = () => {
      sync()
      if (!location.hash.includes('#/login')) {
        location.hash = '#/login'
      }
    }
    window.addEventListener(SESSION_CHANGED_EVENT, sync)
    window.addEventListener(SESSION_EXPIRED_EVENT, onExpired)
    return () => {
      window.removeEventListener(SESSION_CHANGED_EVENT, sync)
      window.removeEventListener(SESSION_EXPIRED_EVENT, onExpired)
    }
  }, [])

  const value = useMemo<AuthContextValue>(
    () => ({
      token,
      user,
      isAuthenticated: Boolean(token),
      isAdmin: user?.role === 'admin',
      login,
      logout,
    }),
    [token, user, login, logout],
  )

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth(): AuthContextValue {
  return useContext(AuthContext)
}
