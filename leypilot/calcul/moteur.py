"""Moteur de calcul déterministe du lot 3 (P3). Le LLM n'intervient jamais ici."""

from __future__ import annotations

import hashlib
import json
from datetime import date, timedelta
from decimal import Decimal

from leypilot.calcul.interface import EtapeTrace, MesureChiffrable, ResultatSimulation
from leypilot.calcul.parametres import (
    charger,
    empreinte_regles,
    valeur_a_date,
    valeurs_avec_mesure,
    valeurs_sans_mesure,
)

VERSION_MOTEUR = "0.4.0"
DISPOSITIFS_GERES = ["CII", "CIR", "JEI"]
CHAMPS_OBLIGATOIRES = {
    "CII": ["depenses_innovation", "effectif", "chiffre_affaires"],
    "CIR": ["depenses_recherche"],
    "JEI": ["aide_declaree", "date_creation", "effectif", "chiffre_affaires"],
}
SOURCE_PROFIL = "profil client"
CENTIME = Decimal("0.01")


def euros(montant) -> Decimal:
    """Convertit en Decimal arrondi au centime (jamais de float pour de l'argent)."""
    return Decimal(str(montant)).quantize(CENTIME)


def est_pme(entrees: dict, p: dict) -> bool:
    """PME au sens de l'annexe I du règlement UE 651/2014 : moins de 250 personnes,
    et chiffre d'affaires sous le seuil OU total du bilan sous le seuil.
    Hypothèse à faire confirmer par Leyton : les liens avec d'autres sociétés sont ignorés."""
    if Decimal(str(entrees["effectif"])) >= p["seuil_effectif_pme"]:
        return False
    if Decimal(str(entrees["chiffre_affaires"])) < p["seuil_ca_pme"]:
        return True
    bilan = entrees.get("total_bilan")
    return bilan is not None and Decimal(str(bilan)) < p["seuil_bilan_pme"]


def calculer_cii(entrees: dict, p: dict, sources: dict) -> tuple[Decimal, list[EtapeTrace]]:
    """CII = min(dépenses, plafond) x taux. L'entreprise doit être une PME
    (vérifié avant l'appel, dans simuler_mesure)."""
    depenses = euros(entrees["depenses_innovation"])
    plafond = euros(p["plafond_depenses"])
    assiette = min(depenses, plafond)
    montant = euros(assiette * p["taux"])
    trace = [
        EtapeTrace(
            libelle="Dépenses d'innovation déclarées", valeur=depenses, source=SOURCE_PROFIL
        ),
        EtapeTrace(
            libelle="Plafond des dépenses", valeur=plafond, source=sources["plafond_depenses"]
        ),
        EtapeTrace(libelle="Assiette retenue", valeur=assiette, source=sources["plafond_depenses"]),
        EtapeTrace(libelle="Taux appliqué", valeur=p["taux"], source=sources["taux"]),
        EtapeTrace(libelle="Crédit d'impôt innovation", valeur=montant, source=sources["taux"]),
    ]
    return montant, trace


def calculer_cir(entrees: dict, p: dict, sources: dict) -> tuple[Decimal, list[EtapeTrace]]:
    """CIR = taux x min(dépenses, seuil) + taux au-delà du seuil x le reste
    (CGI, art. 244 quater B, I, premier alinéa). Hypothèse à faire confirmer par Leyton :
    les taux majorés des départements d'outre-mer ne sont pas appliqués."""
    depenses = euros(entrees["depenses_recherche"])
    seuil = euros(p["seuil_depenses"])
    sous_le_seuil = min(depenses, seuil)
    au_dela = max(depenses - seuil, Decimal(0))
    montant = euros(sous_le_seuil * p["taux"] + au_dela * p["taux_au_dela_seuil"])
    trace = [
        EtapeTrace(
            libelle="Dépenses de recherche déclarées", valeur=depenses, source=SOURCE_PROFIL
        ),
        EtapeTrace(libelle="Seuil du taux réduit", valeur=seuil, source=sources["seuil_depenses"]),
        EtapeTrace(libelle="Taux jusqu'au seuil", valeur=p["taux"], source=sources["taux"]),
    ]
    if au_dela:
        trace.append(
            EtapeTrace(
                libelle="Taux au-delà du seuil",
                valeur=p["taux_au_dela_seuil"],
                source=sources["taux_au_dela_seuil"],
            )
        )
    trace.append(
        EtapeTrace(libelle="Crédit d'impôt recherche", valeur=montant, source=sources["taux"])
    )
    return montant, trace


def age_en_annees(creation: date, jour: date) -> int:
    """Années révolues entre la création et le jour donné."""
    return jour.year - creation.year - ((jour.month, jour.day) < (creation.month, creation.day))


def calculer_jei(entrees: dict, p: dict, sources: dict) -> tuple[Decimal, list[EtapeTrace]]:
    """JEI : le client garde l'aide qu'il déclare tant qu'il remplit les conditions de
    l'article 44 sexies-0 A du CGI, il la perd sinon.

    Le moteur ne recalcule pas les exonérations (il faudrait la paie détaillée) : il
    vérifie les conditions qu'une mesure peut changer (âge, taille, part des dépenses de
    recherche) avec les données du profil. Hypothèse à faire confirmer par Leyton : une
    condition sans donnée dans le profil (part des dépenses de recherche) est supposée
    remplie, puisque le client bénéficie aujourd'hui du statut ; si la mesure porte sur
    cette condition, la donnée devient obligatoire (voir ``champs_obligatoires``)."""
    aide = euros(entrees["aide_declaree"])
    fin = entrees["fin_exercice"]
    creation = entrees["date_creation"]
    if isinstance(creation, str):
        creation = date.fromisoformat(creation)
    age = Decimal(age_en_annees(creation, fin))
    trace = [
        EtapeTrace(libelle="Aide JEI déclarée", valeur=aide, source=SOURCE_PROFIL),
        EtapeTrace(libelle="Âge à la clôture (années)", valeur=age, source=SOURCE_PROFIL),
        EtapeTrace(
            libelle="Âge maximum (années)", valeur=p["age_maximum"], source=sources["age_maximum"]
        ),
    ]
    conditions = [age < p["age_maximum"], est_pme(entrees, p)]
    trace.append(
        EtapeTrace(
            libelle="PME (1 si oui)",
            valeur=Decimal(int(conditions[-1])),
            source=sources["seuil_effectif_pme"],
        )
    )
    part = entrees.get("part_depenses_recherche")
    if part is not None:
        conditions.append(Decimal(str(part)) >= p["part_depenses_recherche"])
        trace += [
            EtapeTrace(
                libelle="Part des dépenses de recherche",
                valeur=Decimal(str(part)),
                source=SOURCE_PROFIL,
            ),
            EtapeTrace(
                libelle="Part minimale exigée",
                valeur=p["part_depenses_recherche"],
                source=sources["part_depenses_recherche"],
            ),
        ]
    montant = aide if all(conditions) else euros(0)
    trace.append(
        EtapeTrace(libelle="Aide JEI conservée", valeur=montant, source=sources["age_maximum"])
    )
    return montant, trace


FORMULES = {"CII": calculer_cii, "CIR": calculer_cir, "JEI": calculer_jei}
ELIGIBILITE = {"CII": est_pme}  # le CIR et la JEI n'exigent pas d'être une PME en amont


def champs_obligatoires(dispositif: str, parametre: str) -> list[str]:
    """Champs du profil sans lesquels on ne chiffre pas ; la part des dépenses de
    recherche n'est exigée pour la JEI que si la mesure porte sur elle."""
    champs = list(CHAMPS_OBLIGATOIRES[dispositif])
    if dispositif == "JEI" and parametre == "part_depenses_recherche":
        champs.append("part_depenses_recherche")
    return champs


def empreinte(
    client_id: int, entrees: dict, mesure: MesureChiffrable, exercice: int, regles: str
) -> str:
    """Même client + mêmes entrées + même mesure + mêmes règles + même moteur = même empreinte."""
    contenu = json.dumps(
        [client_id, entrees, mesure.model_dump(mode="json"), exercice, regles, VERSION_MOTEUR],
        sort_keys=True,
        ensure_ascii=False,
        default=str,
    )
    return hashlib.sha256(contenu.encode("utf-8")).hexdigest()


def reconnaitre_parametre(parametres: dict, mesure: MesureChiffrable) -> str | None:
    """Le paramètre du YAML que vise la mesure.

    Le lot 1 nomme le paramètre d'après le texte (« le taux », « le montant »), pas
    d'après le YAML. Vu le 6 décembre sur le PLF 2027 : « le montant : 100 millions
    d'euros → 50 millions d'euros » vise ``seuil_depenses`` du CIR. On garde le nom de la
    mesure s'il existe et que son ancienne valeur est celle de la loi ; sinon on cherche
    le seul paramètre dont la valeur, la veille de la date d'effet, est l'ancienne valeur.
    Plusieurs candidats, ou aucun : on ne devine pas (``None``, ou le nom d'origine, qui
    donnera « à vérifier »)."""

    def avant(nom: str) -> Decimal | None:
        try:
            return valeur_avant_mesure(parametres, mesure.model_copy(update={"parametre": nom}))
        except (KeyError, ValueError):
            return None

    if mesure.parametre in parametres and avant(mesure.parametre) == mesure.ancienne_valeur:
        return mesure.parametre
    candidats = [nom for nom in parametres if avant(nom) == mesure.ancienne_valeur]
    if len(candidats) == 1:
        return candidats[0]
    return mesure.parametre if mesure.parametre in parametres else None


def parametres_scenario(parametres: dict, mesure: MesureChiffrable, jour: date, avec_mesure: bool):
    """Valeur de chaque paramètre au jour donné, avec ou sans la mesure."""
    valeurs = {}
    for nom, parametre in parametres.items():
        serie = parametre["valeurs"]
        if nom == mesure.parametre:
            if avec_mesure:
                serie = valeurs_avec_mesure(serie, mesure.date_effet, mesure.nouvelle_valeur)
            else:
                serie = valeurs_sans_mesure(serie, mesure.date_effet)
        valeurs[nom] = valeur_a_date(serie, jour)
    return valeurs


def valeur_avant_mesure(parametres: dict, mesure: MesureChiffrable) -> Decimal:
    """Valeur du paramètre dans le YAML la veille de la date d'effet de la mesure."""
    serie = valeurs_sans_mesure(parametres[mesure.parametre]["valeurs"], mesure.date_effet)
    return valeur_a_date(serie, mesure.date_effet - timedelta(days=1))


def simuler_mesure(
    client_id: int,
    entrees: dict,
    mesure: MesureChiffrable,
    exercice: int,
    parametres: dict | None = None,
) -> ResultatSimulation:
    """Compare « loi sans la mesure » et « loi avec la mesure » pour un client.

    `parametres` sert au rejeu : on peut donner les règles d'une ancienne version.
    Hypothèse à faire confirmer par Leyton : l'exercice est l'année civile.
    """
    vide = {
        "client_id": client_id,
        "mesure_id": mesure.mesure_id,
        "dispositif": mesure.dispositif,
        "aide_loi_actuelle": None,
        "aide_reforme": None,
        "ecart": None,
        "provisoire": not mesure.date_certaine,
    }

    if mesure.dispositif not in DISPOSITIFS_GERES:
        return ResultatSimulation(
            **vide,
            statut="impossible",
            motif=f"Dispositif {mesure.dispositif} pas encore géré par le moteur",
            empreinte=empreinte(client_id, entrees, mesure, exercice, ""),
        )

    if parametres is None:
        parametres = charger(mesure.dispositif)
        regles = empreinte_regles(mesure.dispositif)
    else:
        regles = hashlib.sha256(
            json.dumps(parametres, sort_keys=True, default=str).encode("utf-8")
        ).hexdigest()
    signature = empreinte(client_id, entrees, mesure, exercice, regles)

    reconnu = reconnaitre_parametre(parametres, mesure)
    if reconnu is not None and reconnu != mesure.parametre:
        mesure = mesure.model_copy(update={"parametre": reconnu})

    if mesure.parametre not in parametres:
        return ResultatSimulation(
            **vide,
            statut="impossible",
            motif=f"Paramètre inconnu : {mesure.parametre} (attendus : {', '.join(parametres)})",
            empreinte=signature,
        )

    manquants = [
        c
        for c in champs_obligatoires(mesure.dispositif, mesure.parametre)
        if entrees.get(c) is None
    ]
    if manquants:
        return ResultatSimulation(
            **vide,
            statut="impossible",
            motif="Profil client incomplet",
            champs_manquants=manquants,
            empreinte=signature,
        )

    debut, fin = date(exercice, 1, 1), date(exercice, 12, 31)
    if debut < mesure.date_effet <= fin:
        return ResultatSimulation(
            **vide,
            statut="en_attente",
            motif="Date d'effet en cours d'exercice : règle de prorata à confirmer avec Leyton",
            empreinte=signature,
        )

    sans = parametres_scenario(parametres, mesure, fin, avec_mesure=False)
    eligible = ELIGIBILITE.get(mesure.dispositif)
    if eligible is not None and not eligible(entrees, sans):
        return ResultatSimulation(
            **{**vide, "aide_loi_actuelle": euros(0), "aide_reforme": euros(0), "ecart": euros(0)},
            statut="non_concerne",
            motif=f"Pas une PME : le {mesure.dispositif} ne s'applique pas",
            empreinte=signature,
        )

    sources = {nom: parametre["reference"] for nom, parametre in parametres.items()}
    formule = FORMULES[mesure.dispositif]
    avec = parametres_scenario(parametres, mesure, fin, avec_mesure=True)
    entrees_formule = {**entrees, "fin_exercice": fin}
    aide_actuelle, trace_actuelle = formule(entrees_formule, sans, sources)
    aide_reforme, trace_reforme = formule(entrees_formule, avec, sources)
    chiffres = {
        "aide_loi_actuelle": aide_actuelle,
        "aide_reforme": aide_reforme,
        "ecart": aide_actuelle - aide_reforme,
    }

    # L'ancienne valeur annoncée par la mesure doit être celle du YAML.
    attendue = valeur_avant_mesure(parametres, mesure)
    if attendue != mesure.ancienne_valeur:
        return ResultatSimulation(
            **{**vide, **chiffres},
            statut="a_verifier",
            motif=(
                f"Ancienne valeur de la mesure ({mesure.ancienne_valeur}) différente du YAML "
                f"({attendue}) : erreur d'extraction ou YAML pas à jour"
            ),
            trace_loi_actuelle=trace_actuelle,
            trace_reforme=trace_reforme,
            empreinte=signature,
        )

    return ResultatSimulation(
        **{**vide, **chiffres},
        statut="ok",
        trace_loi_actuelle=trace_actuelle,
        trace_reforme=trace_reforme,
        empreinte=signature,
    )
