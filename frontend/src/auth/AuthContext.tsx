import React, { createContext, useContext, useState } from 'react'
import { clearSession, currentUser, getToken } from '@/api/client'

interface AuthState {
  token: string
  user: { username: string; role: string } | null
}

interface AuthContextValue extends AuthState {
  isAuthenticated: boolean
  isAdmin: boolean
  logout: () => void
}

const AuthContext = createContext<AuthContextValue>({
  token: '',
  user: null,
  isAuthenticated: false,
  isAdmin: false,
  logout: () => undefined,
})

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [state] = useState<AuthState>(() => ({ token: getToken(), user: currentUser() }))
  const value: AuthContextValue = {
    ...state,
    isAuthenticated: Boolean(state.token),
    isAdmin: state.user?.role === 'admin',
    logout: () => {
      clearSession()
      location.hash = '#/login'
    },
  }
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth(): AuthContextValue {
  return useContext(AuthContext)
}
