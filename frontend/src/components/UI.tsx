import { type ReactNode } from 'react'
import { AlertCircle, Check, LoaderCircle, SearchX } from 'lucide-react'

export function Button({ children, variant = 'primary', loading = false, ...props }: React.ButtonHTMLAttributes<HTMLButtonElement> & { variant?: 'primary' | 'secondary' | 'ghost' | 'danger'; loading?: boolean }) { return <button className={`button button-${variant}`} disabled={loading || props.disabled} {...props}>{loading && <LoaderCircle size={16} className="spin" />}{children}</button> }
export function Card({ children, className = '' }: { children: ReactNode; className?: string }) { return <div className={`card ${className}`}>{children}</div> }
export function Badge({ children, tone = 'neutral' }: { children: ReactNode; tone?: 'neutral' | 'green' | 'amber' | 'red' | 'dark' }) { return <span className={`badge badge-${tone}`}>{children}</span> }
export function Field({ label, error, ...props }: React.InputHTMLAttributes<HTMLInputElement> & { label: string; error?: string }) { return <label className="field"><span>{label}</span><input {...props} />{error && <small className="field-error">{error}</small>}</label> }
export function SelectField({ label, children, ...props }: React.SelectHTMLAttributes<HTMLSelectElement> & { label: string }) { return <label className="field"><span>{label}</span><select {...props}>{children}</select></label> }
export function PageHeader({ eyebrow, title, description, action }: { eyebrow?: string; title: string; description?: string; action?: ReactNode }) { return <div className="page-header"><div><p className="eyebrow">{eyebrow}</p><h1>{title}</h1>{description && <p className="muted lead">{description}</p>}</div>{action}</div> }
export function Loading({ label = 'Loading' }: { label?: string }) { return <div className="loading-state"><LoaderCircle className="spin" size={22} /><span>{label}</span></div> }
export function ErrorState({ message, retry }: { message: string; retry?: () => void }) { return <div className="empty-state error-state"><AlertCircle size={30} /><h3>Couldn’t load that</h3><p>{message}</p>{retry && <Button variant="secondary" onClick={retry}>Try again</Button>}</div> }
export function EmptyState({ title, message, action }: { title: string; message: string; action?: ReactNode }) { return <div className="empty-state"><SearchX size={30} /><h3>{title}</h3><p>{message}</p>{action}</div> }
export function Toast({ message, success = false, onClose }: { message: string; success?: boolean; onClose: () => void }) { return <div className={`toast ${success ? 'toast-success' : ''}`}><Check size={17} />{message}<button onClick={onClose}>×</button></div> }
export const money = (value: number | string | null | undefined) => `₹${Number(value || 0).toLocaleString('en-IN', { maximumFractionDigits: 2 })}`
