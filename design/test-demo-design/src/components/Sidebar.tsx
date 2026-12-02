import { NavLink } from 'react-router-dom'
import { useState } from 'react'
import Icon from './Icon'
import { Avatar } from './ui'
import { alerts, consultant } from '../data'

const NAV = [
  { to: '/', label: 'Tableau de bord', icon: 'dashboard', end: true },
  { to: '/veille', label: 'Veille réglementaire', icon: 'activity' },
  { to: '/mesures', label: 'Mesures', icon: 'file' },
  { to: '/clients', label: 'Clients', icon: 'users' },
  { to: '/alertes', label: 'Alertes et actions', icon: 'bell', badge: alerts.filter((a) => a.status === 'urgentes').length },
  { to: '/historique', label: 'Historique', icon: 'clock' },
]

export default function Sidebar() {
  const [open, setOpen] = useState(false)
  return (
    <aside className={`sidebar ${open ? 'is-open' : ''}`}>
      <div className="brand-row">
        <NavLink to="/" className="brand" aria-label="Leypilot, tableau de bord">
          <svg width="26" height="26" viewBox="0 0 32 32" aria-hidden="true">
            <circle cx="14" cy="18" r="11" fill="var(--orange)" />
            <ellipse cx="23.5" cy="7" rx="6" ry="3.6" fill="var(--amber)" transform="rotate(-24 23.5 7)" />
          </svg>
          Leypilot
        </NavLink>
        <button type="button" className="menu-btn" aria-expanded={open} aria-label="Menu" onClick={() => setOpen(!open)}>
          <Icon name="menu" />
        </button>
      </div>

      <div className="side-body">
        <label className="search side-search">
          <Icon name="search" size={16} />
          <span className="sr-only">Rechercher</span>
          <input type="search" placeholder="Rechercher" />
        </label>

        <nav aria-label="Navigation principale">
          <ul className="nav">
            {NAV.map((n) => (
              <li key={n.to}>
                <NavLink to={n.to} end={n.end} onClick={() => setOpen(false)}>
                  <Icon name={n.icon} size={18} />
                  <span>{n.label}</span>
                  {n.badge ? <span className="nav-badge">{n.badge}</span> : null}
                </NavLink>
              </li>
            ))}
          </ul>
        </nav>

        <div className="side-foot">
          <div className="me">
            <Avatar initials={consultant.initials} tone="navy" size={40} />
            <div>
              <strong>{consultant.name}</strong>
              <span className="role">{consultant.role}</span>
            </div>
          </div>
          <ul className="nav">
            <li>
              <NavLink to="/parametres" onClick={() => setOpen(false)}>
                <Icon name="sliders" size={18} />
                <span>Paramètres</span>
              </NavLink>
            </li>
            <li>
              <button type="button" className="logout">
                <Icon name="logout" size={18} />
                <span>Se déconnecter</span>
              </button>
            </li>
          </ul>
        </div>
      </div>
    </aside>
  )
}
