import { useState, type FormEvent } from 'react'
import { ErreurApi } from '../api'
import { useSession } from '../useSession'

export default function Connexion() {
  const { seConnecter, voirLaDemo } = useSession()
  const [email, setEmail] = useState('')
  const [motDePasse, setMotDePasse] = useState('')
  const [erreur, setErreur] = useState<string | null>(null)
  const [envoi, setEnvoi] = useState(false)

  async function envoyer(e: FormEvent) {
    e.preventDefault()
    setEnvoi(true)
    setErreur(null)
    try {
      await seConnecter(email, motDePasse)
    } catch (err) {
      setErreur(err instanceof ErreurApi ? err.message : 'Connexion impossible.')
    } finally {
      setEnvoi(false)
    }
  }

  return (
    <div className="frame">
      <main className="login">
        <div className="login-card card">
          <p className="brand">
            <img className="brand-logo" src="/logo-leypilot.svg" alt="Leypilot" width="151" height="28" />
          </p>
          <h1>Connexion consultant</h1>
          <p className="muted">Votre copilote de veille sur le CIR, le CII et la JEI.</p>
          <form onSubmit={envoyer} className="form">
            <label className="field">
              <span>E-mail</span>
              <input type="email" autoComplete="username" required value={email} onChange={(e) => setEmail(e.target.value)} />
            </label>
            <label className="field">
              <span>Mot de passe</span>
              <input type="password" autoComplete="current-password" required value={motDePasse} onChange={(e) => setMotDePasse(e.target.value)} />
            </label>
            {erreur && (
              <p className="form-error" role="alert">
                {erreur}
              </p>
            )}
            <button type="submit" className="btn btn-primary" disabled={envoi}>
              {envoi ? 'Connexion…' : 'Se connecter'}
            </button>
          </form>
          <div className="login-demo">
            <span className="muted small">Pas de compte, ou serveur arrêté ?</span>
            <button type="button" className="btn btn-ghost btn-sm" onClick={voirLaDemo}>
              Voir la démo (données fictives)
            </button>
          </div>
        </div>
      </main>
    </div>
  )
}
