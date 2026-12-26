import { Navigate, Route, Routes, useLocation } from 'react-router-dom'
import { Layout } from './components/Layout'
import { useAuth } from './context/AuthContext'
import { Login, Signup } from './pages/Auth'
import { Cart } from './pages/Cart'
import { Chat } from './pages/Chat'
import { Discover } from './pages/Discover'
import { Home } from './pages/Home'
import { Menu } from './pages/Menu'
import { OrderDetail, Orders } from './pages/Orders'
import { Profile } from './pages/Profile'

function Protected({ children }: { children: React.ReactNode }) { const { user, loading } = useAuth(); const location = useLocation(); if (loading) return <div className="app-loading">Loading Twiggy Genie…</div>; return user ? <>{children}</> : <Navigate to="/login" replace state={{ from: location.pathname }} /> }
export default function App() { return <Routes><Route path="/login" element={<Login />} /><Route path="/signup" element={<Signup />} /><Route element={<Protected><Layout /></Protected>}><Route path="/" element={<Home />} /><Route path="/discover" element={<Discover />} /><Route path="/restaurants/:id" element={<Menu />} /><Route path="/genie/:conversationId?" element={<Chat />} /><Route path="/cart" element={<Cart />} /><Route path="/orders" element={<Orders />} /><Route path="/orders/:id" element={<OrderDetail />} /><Route path="/profile" element={<Profile />} /></Route><Route path="*" element={<Navigate to="/" replace />} /></Routes> }
