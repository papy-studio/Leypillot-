"""Configuration lue depuis les variables d'environnement (fichier .env)."""

from pydantic_settings import BaseSettings, SettingsConfigDict


class Reglages(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://leypilot:leypilot@localhost:5432/leypilot"
    collecte_active: bool = False
    collecte_fuseau_horaire: str = "Europe/Paris"
    collecte_budget_examen: bool = False
    senat_cibles: str = ""

    # source-demo (démonstration) : adresse du site où l'équipe dépose des textes fictifs.
    # Vide = pas de surveillance. Sinon Leypilot relit le flux toutes les
    # SOURCE_DEMO_INTERVALLE secondes et lance la chaîne lots 2 → 4 à chaque nouveauté.
    source_demo_url: str = ""
    source_demo_intervalle: int = 5

    # Couche LLM (P2). Fournisseur vide = pas de LLM : le lot 2 utilise ses gabarits.
    llm_fournisseur: str = ""
    llm_modele: str = ""
    llm_cle_api: str = ""

    # Plateforme (P5). Sans JWT_SECRET, la connexion est refusée.
    jwt_secret: str = ""
    jwt_duree_minutes: int = 60

    # Web Push (P5). Clés générées par ``python -m leypilot.api.push cles``.
    vapid_public_key: str = ""
    vapid_private_key: str = ""
    vapid_contact: str = "mailto:contact@example.org"

    # Interface React compilée, servie par l'API (vide = non servie).
    web_dist: str = "web/dist"


reglages = Reglages()
