import { createContext, useContext, useEffect, useState, type ReactNode } from 'react'
import { authApi, profileApi } from '../api'
import { ApiError } from '../api/client'
import type { User } from '../types'

interface AuthContextValue { user: User | null; loading: boolean; login: (email: string, password: string) => Promise<void>; signup: (data: Parameters<typeof authApi.signup>[0]) => Promise<void>; logout: () => void; refreshUser: () => Promise<void> }
const AuthContext = createContext<AuthContextValue | null>(null)

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(() => { try { const raw = sessionStorage.getItem('twiggy_user'); return raw ? JSON.parse(raw) : null } catch { return null } })
  const [loading, setLoading] = useState(true)
  useEffect(() => { if (!sessionStorage.getItem('twiggy_token')) setLoading(false); else profileApi.get().then(next => { setUser(next); sessionStorage.setItem('twiggy_user', JSON.stringify(next)) }).catch(() => { sessionStorage.clear(); setUser(null) }).finally(() => setLoading(false)) }, [])
  useEffect(() => { const expire = () => setUser(null); window.addEventListener('twiggy:auth-expired', expire); return () => window.removeEventListener('twiggy:auth-expired', expire) }, [])
  const establish = (nextUser: User | undefined, token: string) => { sessionStorage.setItem('twiggy_token', token); if (nextUser) { sessionStorage.setItem('twiggy_user', JSON.stringify(nextUser)); setUser(nextUser) } }
  const login = async (email: string, password: string) => { const result = await authApi.login({ email, password }); establish(result.user, result.token) }
  const signup = async (data: Parameters<typeof authApi.signup>[0]) => { const result = await authApi.signup(data); establish(result.user, result.token) }
  const logout = () => { sessionStorage.clear(); setUser(null) }
  const refreshUser = async () => { const next = await profileApi.get(); setUser(next); sessionStorage.setItem('twiggy_user', JSON.stringify(next)) }
  return <AuthContext.Provider value={{ user, loading, login, signup, logout, refreshUser }}>{children}</AuthContext.Provider>
}
export function useAuth() { const value = useContext(AuthContext); if (!value) throw new Error('useAuth must be used inside AuthProvider'); return value }
export function isAuthError(error: unknown) { return error instanceof ApiError && (error.status === 401 || error.status === 403) }
