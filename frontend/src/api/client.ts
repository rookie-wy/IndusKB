import axios, { AxiosError, type AxiosInstance } from 'axios'
import { message } from 'antd'
import type { ApiEnvelope } from './types'

const BASE_URL: string = import.meta.env.VITE_API_BASE ?? '/api/v1'

const TOKEN_KEY = 'induskb_token'
const USER_KEY = 'induskb_user'

/** 会话失效广播：AuthContext 订阅后同步清理内存状态（仅清 localStorage 不会触发重渲染）。 */
export const SESSION_EXPIRED_EVENT = 'induskb:session-expired'
export const SESSION_CHANGED_EVENT = 'induskb:session-changed'

function emit(event: string): void {
  window.dispatchEvent(new Event(event))
}

export function getToken(): string {
  return localStorage.getItem(TOKEN_KEY) ?? ''
}

export function setSession(token: string, user: unknown): void {
  localStorage.setItem(TOKEN_KEY, token)
  localStorage.setItem(USER_KEY, JSON.stringify(user))
  emit(SESSION_CHANGED_EVENT)
}

export function clearSession(): void {
  localStorage.removeItem(TOKEN_KEY)
  localStorage.removeItem(USER_KEY)
  emit(SESSION_CHANGED_EVENT)
}

export function currentUser<T = { username: string; role: string }>(): T | null {
  const raw = localStorage.getItem(USER_KEY)
  if (!raw) return null
  try {
    return JSON.parse(raw) as T
  } catch {
    return null
  }
}

export const http: AxiosInstance = axios.create({ baseURL: BASE_URL, timeout: 180_000 })

http.interceptors.request.use((config) => {
  const token = getToken()
  if (token) config.headers.Authorization = `Bearer ${token}`
  return config
})

http.interceptors.response.use(
  (resp) => resp,
  (error: AxiosError<ApiEnvelope>) => {
    const status = error.response?.status
    const detail = error.response?.data?.message
    if (status === 401) {
      // 会话失效：清 localStorage 并广播，AuthContext 负责同步状态与跳转登录页
      clearSession()
      message.error('登录已失效，请重新登录')
      emit(SESSION_EXPIRED_EVENT)
    } else if (error.code === 'ECONNABORTED') {
      message.error('请求超时，诊断耗时较长请稍后重试')
    } else {
      message.error(detail || error.message || '请求失败')
    }
    return Promise.reject(error)
  },
)

/** 解包信封：失败时抛出含 message 的错误。 */
export async function unwrap<T>(promise: Promise<{ data: ApiEnvelope<T> }>): Promise<T> {
  const resp = await promise
  if (resp.data.code !== 200) {
    throw new Error(resp.data.message || `业务错误 ${resp.data.code}`)
  }
  return resp.data.data
}
