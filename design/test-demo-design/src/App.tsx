import { Route, Routes, useLocation } from 'react-router-dom'
import { useEffect } from 'react'
import Sidebar from './components/Sidebar'
import Dashboard from './pages/Dashboard'
import Veille from './pages/Veille'
import Mesures from './pages/Mesures'
import MesureDetail from './pages/MesureDetail'
import Clients from './pages/Clients'
import ClientDetail from './pages/ClientDetail'
import Alertes from './pages/Alertes'
import Historique from './pages/Historique'
import Parametres from './pages/Parametres'

export default function App() {
  const { pathname } = useLocation()
  useEffect(() => {
    document.querySelector('.main')?.scrollTo({ top: 0 })
    window.scrollTo({ top: 0 })
  }, [pathname])

  return (
    <div className="frame">
      <div className="shell">
        <Sidebar />
        <main className="main">
          <Routes>
            <Route path="/" element={<Dashboard />} />
            <Route path="/veille" element={<Veille />} />
            <Route path="/mesures" element={<Mesures />} />
            <Route path="/mesures/:id" element={<MesureDetail />} />
            <Route path="/clients" element={<Clients />} />
            <Route path="/clients/:id" element={<ClientDetail />} />
            <Route path="/alertes" element={<Alertes />} />
            <Route path="/historique" element={<Historique />} />
            <Route path="/parametres" element={<Parametres />} />
          </Routes>
        </main>
      </div>
    </div>
  )
}
