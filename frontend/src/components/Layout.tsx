import { useEffect, useState } from 'react'
import { Link, NavLink, Outlet, useNavigate } from 'react-router-dom'
import { Bot, ChefHat, ClipboardList, Compass, LogOut, Menu, ShoppingBag, UserRound, X } from 'lucide-react'
import { useAuth } from '../context/AuthContext'
import { cartApi } from '../api'
import type { Cart } from '../types'

const nav = [{ to: '/', label: 'Home', icon: Compass }, { to: '/discover', label: 'Discover', icon: ChefHat }, { to: '/genie', label: 'Genie AI', icon: Bot }, { to: '/orders', label: 'Orders', icon: ClipboardList }, { to: '/profile', label: 'Profile', icon: UserRound }]

export function Layout() {
  const { user, logout } = useAuth(); const navigate = useNavigate(); const [open, setOpen] = useState(false); const [cart, setCart] = useState<Cart | null>(null)
  useEffect(() => { cartApi.get().then(setCart).catch(() => undefined) }, [])
  useEffect(() => { const refresh = () => cartApi.get().then(setCart).catch(() => undefined); window.addEventListener('twiggy:cart-refresh', refresh); return () => window.removeEventListener('twiggy:cart-refresh', refresh) }, [])
  const signOut = () => { logout(); navigate('/login') }
  return <div className="app-shell">
    <aside className={`sidebar ${open ? 'sidebar-open' : ''}`}>
      <div className="brand"><span className="brand-mark"><ChefHat size={20} /></span><span>Twiggy <em>Genie</em></span></div>
      <div className="sidebar-user"><div className="avatar">{user?.email?.[0]?.toUpperCase()}</div><div><strong>{user?.email?.split('@')[0]}</strong><small>{user?.city}</small></div></div>
      <nav className="nav-list">{nav.map(({ to, label, icon: Icon }) => <NavLink key={to} to={to} end={to === '/'} onClick={() => setOpen(false)} className={({ isActive }) => `nav-link ${isActive ? 'active' : ''}`}><Icon size={18} />{label}</NavLink>)}</nav>
      <div className="sidebar-bottom"><Link to="/cart" className="cart-link"><ShoppingBag size={18} />Cart <span>{cart?.items.length || 0}</span></Link><button className="nav-link logout" onClick={signOut}><LogOut size={18} />Sign out</button></div>
    </aside>
    {open && <button className="mobile-scrim" onClick={() => setOpen(false)} aria-label="Close menu" />}
    <main className="main-shell"><header className="topbar"><button className="mobile-menu" onClick={() => setOpen(true)}><Menu size={22} /></button><Link to="/" className="mobile-brand">Twiggy <em>Genie</em></Link><Link to="/cart" className="top-cart"><ShoppingBag size={19} /><span>{cart?.items.length || 0}</span></Link></header><Outlet /></main>
  </div>
}

export function refreshCart() { window.dispatchEvent(new Event('twiggy:cart-refresh')) }
