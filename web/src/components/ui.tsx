import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'
import Icon from './Icon'
import { STAGES, type Priority, type Stage } from '../data'

export function Card({ title, action, children, className = '', as: Tag = 'section' }: { title?: ReactNode; action?: ReactNode; children: ReactNode; className?: string; as?: 'section' | 'article' | 'div' }) {
  return (
    <Tag className={`card ${className}`}>
      {(title || action) && (
        <header className="card-head">
          {title && <h2 className="card-title">{title}</h2>}
          {action}
        </header>
      )}
      {children}
    </Tag>
  )
}

export function MoreLink({ to, children }: { to: string; children: ReactNode }) {
  return (
    <Link className="more-link" to={to}>
      {children}
      <Icon name="arrow" size={14} />
    </Link>
  )
}

export function Kpi({ title, value, caption, link, trend, tone, small }: { title: string; value: ReactNode; caption: ReactNode; link?: { to: string; label: string }; trend?: 'up' | 'down'; tone?: 'loss' | 'urgent'; small?: boolean }) {
  return (
    <Card className="kpi">
      <h2 className="card-title">{title}</h2>
      <p className={`kpi-value ${tone ? 'tone-' + tone : ''} ${small ? 'is-sm' : ''}`}>
        {value}
        {trend && (
          <span className={`kpi-trend ${trend}`}>
            <Icon name={trend === 'up' ? 'arrowUpRight' : 'arrowDownRight'} size={22} stroke={2} />
          </span>
        )}
      </p>
      <p className="kpi-caption">{caption}</p>
      {link && <MoreLink to={link.to}>{link.label}</MoreLink>}
    </Card>
  )
}

export function Gauge({ value, label }: { value: number; label?: string }) {
  // demi-cercle, comme la jauge « Quarter goal » de la maquette de référence
  const r = 80
  const c = Math.PI * r
  const shown = Math.max(0, Math.min(100, value))
  return (
    <div className="gauge" role="img" aria-label={`${label ?? ''} ${shown} %`}>
      <svg viewBox="0 0 200 110" width="100%">
        <path d="M20 100 A80 80 0 0 1 180 100" className="gauge-track" />
        <path d="M20 100 A80 80 0 0 1 180 100" className="gauge-fill" strokeDasharray={`${(c * shown) / 100} ${c}`} />
      </svg>
      <span className="gauge-value">{shown} %</span>
    </div>
  )
}

export function GaugeCard({ title, value, caption, link }: { title: string; value: number; caption: string; link?: { to: string; label: string } }) {
  return (
    <Card className="gauge-card">
      <h2 className="card-title">{title}</h2>
      <Gauge value={value} label={title} />
      <p className="kpi-caption">{caption}</p>
      {link && <MoreLink to={link.to}>{link.label}</MoreLink>}
    </Card>
  )
}

const PRIORITY: Record<Priority, { label: string; cls: string }> = {
  urgent: { label: 'Urgent', cls: 'pill-urgent' },
  suivre: { label: 'À suivre', cls: 'pill-follow' },
  'sous-seuil': { label: 'Sous le seuil', cls: 'pill-quiet' },
}

export function PriorityPill({ p }: { p: Priority }) {
  return <span className={`pill ${PRIORITY[p].cls}`}>{PRIORITY[p].label}</span>
}

export function Pill({ children, tone = 'quiet', icon }: { children: ReactNode; tone?: 'quiet' | 'amber' | 'ok' | 'urgent' | 'follow' | 'navy'; icon?: string }) {
  return (
    <span className={`pill pill-${tone}`}>
      {icon && <Icon name={icon} size={13} stroke={2} />}
      {children}
    </span>
  )
}

/** Signature de Leypilot : le parcours d'un texte, de la proposition à l'application. */
export function LawTrack({ stage, compact = false, dates }: { stage: Stage; compact?: boolean; dates?: Partial<Record<Stage, string>> }) {
  const idx = STAGES.findIndex((s) => s.id === stage)
  const current = STAGES[idx].label
  if (compact) {
    return (
      <span className="lawtrack-compact" aria-label={`Étape : ${current}`}>
        <span className="lt-bars" aria-hidden="true">
          {STAGES.map((s, i) => (
            <i key={s.id} className={i < idx ? 'done' : i === idx ? 'now' : ''} />
          ))}
        </span>
        <span className={`lt-label stage-${stage}`}>{current}</span>
      </span>
    )
  }
  return (
    <ol className="lawtrack" aria-label={`Parcours du texte, étape actuelle : ${current}`}>
      {STAGES.map((s, i) => (
        <li key={s.id} className={i < idx ? 'done' : i === idx ? 'now' : 'next'}>
          <span className="lt-dot">{i <= idx ? <Icon name="check" size={13} stroke={2.6} /> : null}</span>
          <span className="lt-name">{s.label}</span>
          {dates?.[s.id] && <span className="lt-date">{dates[s.id]}</span>}
        </li>
      ))}
    </ol>
  )
}

export function Avatar({ initials, tone = 'amber', size = 36 }: { initials: string; tone?: 'amber' | 'navy' | 'cream'; size?: number }) {
  return (
    <span className={`avatar avatar-${tone}`} style={{ width: size, height: size, fontSize: size * 0.36 }} aria-hidden="true">
      {initials}
    </span>
  )
}

export function BarList({ items, unit = '' }: { items: { label: string; value: number; display?: string }[]; unit?: string }) {
  const max = Math.max(1, ...items.map((i) => i.value))
  return (
    <ul className="barlist">
      {items.map((i) => (
        <li key={i.label}>
          <span className="bar" style={{ width: `${Math.max(28, (i.value / max) * 100)}%` }}>
            <strong>{i.label}</strong>
            <span>{i.display ?? i.value + unit}</span>
          </span>
        </li>
      ))}
    </ul>
  )
}

export function Chip({ children, icon = 'plus', active, onClick }: { children: ReactNode; icon?: string; active?: boolean; onClick?: () => void }) {
  return (
    <button type="button" className={`chip ${active ? 'is-active' : ''}`} onClick={onClick} aria-pressed={active}>
      <Icon name={active ? 'checkCircle' : icon} size={16} />
      {children}
    </button>
  )
}

export function PageHeader({ title, intro, back, children }: { title: ReactNode; intro?: ReactNode; back?: { to: string; label: string }; children?: ReactNode }) {
  return (
    <div className="page-head">
      <div>
        {back && (
          <Link to={back.to} className="back-link">
            <Icon name="chevronLeft" size={16} />
            {back.label}
          </Link>
        )}
        <h1>{title}</h1>
        {intro && <p className="page-intro">{intro}</p>}
      </div>
      {children && <div className="page-actions">{children}</div>}
    </div>
  )
}

export function Button({ children, kind = 'primary', icon, onClick, to }: { children: ReactNode; kind?: 'primary' | 'ghost' | 'soft' | 'danger-ghost'; icon?: string; onClick?: () => void; to?: string }) {
  const inner = (
    <>
      {icon && <Icon name={icon} size={16} />}
      {children}
    </>
  )
  if (to)
    return (
      <Link to={to} className={`btn btn-${kind}`}>
        {inner}
      </Link>
    )
  return (
    <button type="button" className={`btn btn-${kind}`} onClick={onClick}>
      {inner}
    </button>
  )
}

export function Toggle({ checked, onChange, label, disabled }: { checked: boolean; onChange: (v: boolean) => void; label: string; disabled?: boolean }) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={checked}
      aria-label={label}
      disabled={disabled}
      className={`toggle ${checked ? 'on' : ''}`}
      onClick={() => onChange(!checked)}
    >
      <span />
    </button>
  )
}

export function SearchField({ placeholder, value, onChange }: { placeholder: string; value?: string; onChange?: (v: string) => void }) {
  return (
    <label className="search">
      <Icon name="search" size={16} />
      <span className="sr-only">{placeholder}</span>
      <input type="search" placeholder={placeholder} value={value} onChange={(e) => onChange?.(e.target.value)} />
    </label>
  )
}

export function Select({ label, options, value, onChange }: { label: string; options: string[]; value: string; onChange: (v: string) => void }) {
  return (
    <label className="select">
      <span className="sr-only">{label}</span>
      <select value={value} onChange={(e) => onChange(e.target.value)}>
        {options.map((o) => (
          <option key={o}>{o}</option>
        ))}
      </select>
      <Icon name="chevronDown" size={14} />
    </label>
  )
}
