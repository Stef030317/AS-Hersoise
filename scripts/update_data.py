#!/usr/bin/env python3
"""
Met à jour data.json (calendrier, scores, classement) des équipes U15 - U14 masculines
de l'A.S. Hersoise (équipe 1 et équipe 2).

Source : le site public de la FFF (epreuves.fff.fr), lu comme le ferait un visiteur,
avec un navigateur automatique (Playwright) :
  - page « Résultats / Calendrier » de chaque équipe, mois par mois
    (matchs joués et à venir, scores, compétitions : championnat de district, coupes) ;
  - page « Classement » du championnat en cours de chaque équipe.

Garde-fous : si la FFF est en panne ou si une équipe renvoie trop peu de matchs,
les données de cette équipe ne sont PAS modifiées (la page garde les dernières valides).

Usage local :  python scripts/update_data.py
"""
import json
import re
import sys
import unicodedata
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

# ---------------------------------------------------------------- réglages
ROOT = Path(__file__).resolve().parent.parent
DATA_FILE = ROOT / "data.json"
TZ = ZoneInfo("Europe/Paris")
FFF = "https://epreuves.fff.fr"
CLUB = "/competition/club/537942-hersoise-as"
US = "AS Hersoise"  # nom affiché pour le club

# Équipes suivies : clé -> (nom affiché, identifiant FFF de l'équipe)
EQUIPES = {
    "1": ("U15", "2026_18704_U15_4"),  # U15 District A
    "2": ("U14", "2026_18704_U15_6"),  # U14 Territoire
}
MIN_MATCHS = 2  # en dessous, on considère que la lecture a échoué
MAX_MOIS = 12   # mois parcourus au plus dans chaque sens

MOIS = {
    "janv": 1, "jan": 1, "fevr": 2, "fev": 2, "mars": 3, "mar": 3, "avr": 4, "mai": 5,
    "juin": 6, "juil": 7, "aout": 8, "sept": 9, "sep": 9, "oct": 10, "nov": 11, "dec": 12,
}
RE_DATE = re.compile(r"(\d{1,2})\s+([a-zéèûô]+)\.?\s+(\d{4})(?:\s*-\s*(\d{1,2})h(\d{2}))?", re.I)

# Extraction d'une carte de match dans la page (sélecteurs du site de la FFF)
JS_CARTES = """() => [...document.querySelectorAll('app-match-score')].map(c => ({
  date: (c.querySelector('.schedule-match') || {}).textContent || '',
  comp: ((c.querySelector('app-match-score-competition a') || {}).innerText || ''),
  noms: [...c.querySelectorAll('.equipe-name')].map(e => e.textContent.trim()),
  buts: [...c.querySelectorAll('.digit')].map(e => e.textContent.trim()),
  lien: [...c.querySelectorAll('a')].map(a => a.getAttribute('href') || '').find(h => h.includes('/competition/match/')) || '',
  comp_lien: [...c.querySelectorAll('a')].map(a => a.getAttribute('href') || '').find(h => h.includes('/competition/engagement/')) || ''
}))"""


# ---------------------------------------------------------------- utilitaires
def sans_accents(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")


def joli_nom(brut: str) -> str:
    nom = re.sub(r"\s+", " ", brut).strip()
    if "HERSOISE" in sans_accents(nom).upper():
        return US
    return nom


def lire_date(texte: str):
    m = RE_DATE.search(texte or "")
    if not m:
        return None, ""
    j, mois_txt, an, h, mn = m.groups()
    mois = MOIS.get(sans_accents(mois_txt).lower().rstrip("."))
    if not mois:
        return None, ""
    heure = f"{int(h):02d}:{mn}" if h else ""
    return f"{int(an):04d}-{mois:02d}-{int(j):02d}", heure


def joli_competition(texte: str) -> str:
    """« U15 DISTRICT A - U15 - U14 Journée 4 » -> « Championnat · J4 » ;
    « Coupe Occitanie U15 EURO-SPORTRING - U15 - U14 1er Tour » -> « Coupe Occitanie · 1er tour »."""
    t = re.sub(r"\s+", " ", texte).strip()
    nom, _, suite = t.partition(" - U15 - U14")
    suite = suite.strip()
    T = sans_accents(nom).upper()
    if "COUPE" in T:
        mots = [m for m in nom.split() if not re.fullmatch(r"U\d+|EURO-SPORTRING|DISTRICTS", m, re.I)]
        coupe = " ".join(mots).title().replace("De ", "de ").replace("Du ", "du ")
        return f"{coupe} · {suite.lower()}" if suite else coupe
    if "AMICA" in T:
        return "Amical"
    j = re.search(r"Journ[ée]e\s+(\d+)", suite, re.I)
    return f"Championnat · J{j.group(1)}" if j else "Championnat"


def charger() -> dict:
    try:
        with open(DATA_FILE, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return {}


def enregistrer(data: dict) -> None:
    data["updated"] = datetime.now(TZ).isoformat(timespec="minutes")
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
        f.write("\n")


def carte_vers_match(c: dict):
    """Transforme une carte lue sur la page en [date, heure, dom, ext, score, compétition]."""
    date, heure = lire_date(c.get("date", ""))
    noms = c.get("noms") or []
    if not date or len(noms) < 2:
        return None, None
    dom, ext = joli_nom(noms[0]), joli_nom(noms[1])
    if US not in (dom, ext):
        return None, None
    buts = [b for b in (c.get("buts") or []) if b.isdigit()]
    score = f"{buts[0]}-{buts[1]}" if len(buts) >= 2 else ""
    ident = (c.get("lien") or "").rstrip("/").split("/")[-1].split("-")[0] or f"{date}-{dom}-{ext}"
    return ident, [date, "" if score else heure, dom, ext, score, joli_competition(c.get("comp", ""))]


def classement_depuis_html(page_html: str) -> list:
    """Lit le classement intégré à la page publique « Classement » d'une compétition."""
    m = re.search(r'<script id="ng-state" type="application/json">(.*?)</script>', page_html, re.S)
    if not m:
        raise RuntimeError("données du classement absentes de la page.")
    etat = json.loads(m.group(1))
    cle = next((k for k in etat if "classement_journees" in k), None)
    if not cle:
        raise RuntimeError("classement introuvable dans la page.")
    corps = etat[cle].get("body", etat[cle].get("b", etat[cle]))
    journees = corps.get("hydra:member") or []
    if not journees:
        raise RuntimeError("classement vide.")
    # on prend la journée la plus récente (identifiant « compétition_phase_groupe_journée »)
    derniere = max(journees, key=lambda j: int(str(j.get("id", "0")).split("_")[-1] or 0))
    lignes = []
    for e in derniere.get("donneesFormatees") or []:
        try:
            lignes.append([
                int(e["placeAffichage"]), joli_nom(e.get("nomEquipe", "")),
                int(e["points"]), int(e["nbMatch"]), int(e["nbMatchGagne"]), int(e["nbMatchNul"]),
                int(e["nbMatchPe"]), int(e["nbButPour"]), int(e["nbButContre"]), int(e["diffBut"]), "",
            ])
        except (KeyError, ValueError, TypeError):
            continue
    lignes.sort(key=lambda l: l[0])
    return lignes


# ---------------------------------------------------------------- lecture d'une équipe sur le site de la FFF
def lire_equipe(page, id_equipe: str) -> dict:
    url = f"{FFF}{CLUB}/equipe/{id_equipe}/resultat-calendrier"
    cartes = {}

    def lire():
        for c in page.evaluate(JS_CARTES):
            ident, match = carte_vers_match(c)
            if ident:
                cartes[ident] = (match, c.get("comp_lien", ""))

    def bouton(nom: str):
        b = page.get_by_role("button", name=nom)
        return b.first if b.count() else None

    def parcourir(nom: str):
        for _ in range(MAX_MOIS):
            b = bouton(nom)
            if not b or b.is_disabled():
                break
            b.click()
            page.wait_for_timeout(2500)
            lire()

    page.goto(url, wait_until="networkidle", timeout=90_000)
    page.wait_for_timeout(3000)
    texte = page.inner_text("body")
    if "indisponible" in texte.lower() and len(texte) < 3000:
        raise RuntimeError("le site de la FFF affiche « application momentanément indisponible ».")
    for libelle in ("Continuer sans accepter", "Refuser", "Tout refuser"):  # bandeau cookies
        try:
            page.get_by_text(libelle, exact=True).first.click(timeout=1500)
            break
        except Exception:
            pass
    lire()
    parcourir("navigation précédente")  # mois passés
    page.goto(url, wait_until="networkidle", timeout=90_000)
    page.wait_for_timeout(2500)
    lire()
    parcourir("navigation suivante")  # mois à venir

    matchs = sorted((m for m, _ in cartes.values()), key=lambda m: (m[0], m[1]))
    if len(matchs) < MIN_MATCHS:
        raise RuntimeError(f"seulement {len(matchs)} match(s) lu(s) : lecture jugée incomplète.")

    # Classement du championnat en cours (compétition du match de championnat le plus récent)
    resultat = {"matches": matchs}
    champ = [(m[0], lien) for m, lien in cartes.values() if m[5].startswith("Championnat") and lien]
    if champ:
        lien = max(champ)[1].split("?")[0].rstrip("/")
        try:
            reponse = page.request.get(f"{FFF}{lien}/classement", timeout=90_000)
            resultat["standings"] = classement_depuis_html(reponse.text())
            resultat["standings_zones"] = {}
            resultat["standings_source"] = "site de la FFF (epreuves.fff.fr), classement du championnat de district"
            rang = next((l[0] for l in resultat["standings"] if l[1] == US), None)
            if rang:
                resultat["rank"] = rang
        except Exception as e:
            print(f"   Classement non lu : {e}")
    return resultat


# ---------------------------------------------------------------- programme
def main() -> int:
    from playwright.sync_api import sync_playwright

    data = charger()
    equipes = data.setdefault("teams", {})
    avant = json.dumps(equipes, ensure_ascii=False, sort_keys=True)
    with sync_playwright() as p:
        nav = p.chromium.launch()
        page = nav.new_page(locale="fr-FR", timezone_id="Europe/Paris")
        for cle, (libelle, id_equipe) in EQUIPES.items():
            print(f"Équipe {cle} ({libelle}) :")
            try:
                lu = lire_equipe(page, id_equipe)
            except Exception as e:
                print(f"   ⚠️  non mise à jour (on garde les anciennes données) : {e}")
                continue
            equipe = equipes.setdefault(cle, {})
            equipe.update(lu)
            equipe["label"] = libelle
            equipe["sources"] = "Site de la FFF (epreuves.fff.fr), mise à jour automatique."
            equipe.setdefault("players", [])
            joues = sum(1 for m in lu["matches"] if m[4])
            print(f"   {len(lu['matches'])} matchs ({joues} joués), "
                  f"classement : {len(lu.get('standings', []))} équipes, rang : {lu.get('rank', '?')}")
        nav.close()
    if json.dumps(equipes, ensure_ascii=False, sort_keys=True) == avant:
        print("Rien de nouveau.")
        return 0
    enregistrer(data)
    print("✅ data.json mis à jour.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
