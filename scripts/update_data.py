#!/usr/bin/env python3
"""
Met à jour data.json (calendrier, scores, classement, joueurs) du FC Versailles 78.

Quatre sources, essayées dans cet ordre (on passe à la suivante si une source échoue) :
  1. FFF          : lit la page de l'équipe sur epreuves.fff.fr
                    avec un navigateur automatique (Playwright).
  2. API-Football : seulement si la clé API_FOOTBALL_KEY existe (secret GitHub).
                    Attention : la formule gratuite n'ouvre pas la saison en cours.
  3. Foot Direct  : page publique du club sur foot-direct.com. Complète les scores
                    des matchs terminés, met à jour la date et l'heure des matchs à venir
                    et le classement (sans ajouter ni supprimer de match).
  4. TheSportsDB  : API gratuite (clé publique "123"). Complète uniquement les
                    scores manquants des matchs passés et le classement (top 5).

Les articles de presse (TV78, actualités fff.fr) ne sont pas lus : ce sont des textes
libres, impossibles à lire automatiquement de façon fiable.

Garde-fous : si la source est en panne ou renvoie trop peu de matchs,
le fichier n'est PAS modifié (la page garde les dernières données valides).

Usage local :  python scripts/update_data.py
"""
import json
import os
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

SOURCE = os.environ.get("SOURCE", "fff").strip().lower()
SAISON = int(os.environ.get("SAISON", "2026"))          # 2026 = saison 2026-2027

# Page FFF de l'équipe première (Senior 1). Si la FFF change l'adresse,
# corrigez-la ici (ou via la variable FFF_URL dans le workflow).
FFF_CLUB = "https://epreuves.fff.fr/competition/club/500650-versailles-78-fc"
FFF_URL = os.environ.get("FFF_URL", f"{FFF_CLUB}/equipe/{SAISON}_656_SEM_1")

US = "Versailles"            # nom utilisé par la page pour le club
MIN_MATCHS = 10              # en dessous, on considère que la lecture a échoué

# Noms FFF (en majuscules) -> noms affichés. Ajoutez des lignes si besoin.
NOMS = {
    "VERSAILLES 78 FC": US, "FC VERSAILLES": US, "VERSAILLES 78 F.C.": US,
    "PARIS 13 ATLETICO": "Paris 13 Atletico", "QRM": "Quevilly-Rouen",
    "QUEVILLY ROUEN METROPOLE": "Quevilly-Rouen", "FC ROUEN 1899": "Rouen",
    "LE PUY F. 43 AUVERGN": "Le Puy", "BOURG-PERONNAS": "Bourg-Péronnas",
    "FBBP 01": "Bourg-Péronnas", "VFC LA ROCHE": "La Roche-sur-Yon",
    "LA ROCHE VF": "La Roche-sur-Yon", "US CONCARNEAU": "Concarneau",
    "SC BASTIA": "Bastia", "AMIENS SC": "Amiens", "AS CANNES": "Cannes",
    "US ORLEANS": "Orléans", "SM CAEN": "Caen", "VALENCIENNES FC": "Valenciennes",
    "FC FLEURY 91": "Fleury", "SC AUBAGNE AIR BEL": "Aubagne",
    "US THIONVILLE LUSITANOS": "Thionville", "FC VILLEFRANCHE": "Villefranche",
    "FC NANTES": "FC Nantes", "BOULOGNE S/MER USCO": "Boulogne", "LE MANS FC": "Le Mans",
    "RIVES 82": "Rives 82", "RODEZ AVEYRON": "Rodez",
}

MOIS = {
    "janv": 1, "janvier": 1, "jan": 1, "fevr": 2, "fevrier": 2, "fev": 2,
    "mars": 3, "mar": 3, "avr": 4, "avril": 4, "mai": 5, "juin": 6,
    "juil": 7, "juillet": 7, "jui": 7,  # "jui" ambigu : juillet (début de saison)
    "aout": 8, "aou": 8, "sept": 9, "septembre": 9, "sep": 9, "oct": 10,
    "octobre": 10, "nov": 11, "novembre": 11, "dec": 12, "decembre": 12,
}


# ---------------------------------------------------------------- utilitaires
def sans_accents(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")


def joli_nom(brut: str) -> str:
    cle = re.sub(r"\s+", " ", brut.strip().upper())
    if cle in NOMS:
        return NOMS[cle]
    if "VERSAILLES" in cle:
        return US
    # Mise en forme simple : "LE MANS FC" -> "Le Mans FC"
    mots = []
    for m in cle.title().split():
        mots.append(m.upper() if m.upper() in {"FC", "AS", "US", "SC", "RC", "AC", "SM", "USL", "II", "B"} else m)
    return " ".join(mots)


def joli_competition(brut: str) -> str:
    b = sans_accents(brut).upper()
    if "AMICA" in b:
        return "Amical"
    if "COUPE DE FRANCE" in b:
        tour = re.search(r"(\d+)\s*(?:E|EME)?\s*TOUR", b)
        if "32" in b and "FINALE" in b:
            return "Coupe de France · 32e de finale"
        if "16" in b and "FINALE" in b:
            return "Coupe de France · 16e de finale"
        if "8" in b and "FINALE" in b and "QUART" not in b:
            return "Coupe de France · 8e de finale"
        if "QUART" in b:
            return "Coupe de France · quart de finale"
        if "DEMI" in b:
            return "Coupe de France · demi-finale"
        if "FINALE" in b:
            return "Coupe de France · finale"
        return f"Coupe de France · {tour.group(1)}e tour" if tour else "Coupe de France"
    if "LIGUE 3" in b or "NATIONAL" in b:
        return "Ligue 3"
    return brut.split(" - ")[0].strip().title()


def charger() -> dict:
    with open(DATA_FILE, encoding="utf-8") as f:
        return json.load(f)


def enregistrer(data: dict) -> None:
    data["updated"] = datetime.now(TZ).isoformat(timespec="minutes")
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
        f.write("\n")


# ---------------------------------------------------------------- source FFF
RE_DATE = re.compile(
    r"^(?:lun|mar|mer|jeu|ven|sam|dim)\w*\.?\s+(\d{1,2})\s+([a-zéû]+)\.?\s+(\d{4})\s*-\s*(\d{1,2})h(\d{2})",
    re.I,
)
RE_SCORE = re.compile(r"^(\d{1,2})\s*[- ]\s*(\d{1,2})$")
RE_HEURE = re.compile(r"^\d{1,2}[:h]\d{2}$")


def texte_page(url: str) -> str:
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        nav = p.chromium.launch()
        page = nav.new_page(locale="fr-FR", timezone_id="Europe/Paris")
        page.goto(url, wait_until="networkidle", timeout=90_000)
        page.wait_for_timeout(3000)
        txt = page.inner_text("body")
        nav.close()
    return txt


def lire_matchs_fff(txt: str) -> list:
    lignes = [l.strip() for l in txt.splitlines() if l.strip()]
    debuts = [i for i, l in enumerate(lignes) if RE_DATE.match(l)]
    matchs, vus = [], set()
    for k, i in enumerate(debuts):
        bloc = lignes[i + 1 : debuts[k + 1] if k + 1 < len(debuts) else min(i + 12, len(lignes))]
        if not bloc:
            continue
        j, mois_txt, an, h, mn = RE_DATE.match(lignes[i]).groups()
        mois = MOIS.get(sans_accents(mois_txt).lower().rstrip("."))
        if not mois:
            continue
        competition = joli_competition(bloc[0])
        # Retire les doublons consécutifs (nom de club répété pour le logo)
        jetons = []
        for t in bloc[1:]:
            if t.startswith("#") or t.lower().startswith("classement") or t.lower() in {"prochain match", "dernier match", "saison"}:
                break
            if not jetons or jetons[-1] != t:
                jetons.append(t)
        if any(t.upper() == "EXEMPT" for t in jetons):
            continue
        pos = next((n for n, t in enumerate(jetons) if RE_SCORE.match(t) or RE_HEURE.match(t) or t == "-"), None)
        if pos is None or pos == 0 or pos + 1 >= len(jetons):
            continue
        dom, ext = joli_nom(jetons[pos - 1]), joli_nom(jetons[pos + 1])
        if US not in (dom, ext):
            continue
        sc = RE_SCORE.match(jetons[pos])
        score = f"{sc.group(1)}-{sc.group(2)}" if sc else ""
        date = f"{int(an):04d}-{mois:02d}-{int(j):02d}"
        heure = "" if score else f"{int(h):02d}:{mn}"
        cle = (date, dom, ext)
        if cle in vus:
            continue
        vus.add(cle)
        matchs.append([date, heure, dom, ext, score, competition])
    matchs.sort(key=lambda m: m[0])
    return matchs


def lire_classement_fff(txt: str):
    lignes = [l.strip() for l in txt.splitlines() if l.strip()]
    for i, l in enumerate(lignes):
        if "VERSAILLES" in l.upper():
            for k in range(i - 1, max(-1, i - 4), -1):
                if re.fullmatch(r"\d{1,2}", lignes[k]) and 1 <= int(lignes[k]) <= 20:
                    return int(lignes[k])
            m = re.match(r"^(\d{1,2})\s", l)
            if m:
                return int(m.group(1))
    return None


def maj_fff(data: dict) -> str:
    txt = texte_page(FFF_URL)
    if "indisponible" in txt.lower() and len(txt) < 2000:
        raise RuntimeError("fff.fr affiche « application momentanément indisponible ».")
    matchs = lire_matchs_fff(txt)
    if len(matchs) < MIN_MATCHS:
        raise RuntimeError(f"Seulement {len(matchs)} matchs lus sur fff.fr : lecture jugée incomplète.")
    data["matches"] = matchs
    try:
        rang = lire_classement_fff(texte_page(FFF_URL + "/classement"))
        if rang:
            data["rank"] = rang
    except Exception as e:  # le classement est un bonus : on garde l'ancien
        print(f"Classement non mis à jour : {e}")
    data["sources"] = "fff.fr, page de l'équipe Senior 1 du Versailles 78 FC (mise à jour automatique)."
    return f"{len(matchs)} matchs lus sur fff.fr"


# ---------------------------------------------------------------- source API-Football
API = "https://v3.football.api-sports.io"


def api(chemin: str, **params):
    import requests

    cle = os.environ.get("API_FOOTBALL_KEY", "").strip()
    if not cle:
        raise RuntimeError("Clé API_FOOTBALL_KEY absente (secret GitHub à créer).")
    r = requests.get(f"{API}/{chemin}", params=params, headers={"x-apisports-key": cle}, timeout=30)
    r.raise_for_status()
    js = r.json()
    if js.get("errors"):
        raise RuntimeError(f"API-Football : {js['errors']}")
    return js


def maj_api(data: dict) -> str:
    team_id = os.environ.get("API_TEAM_ID") or data.get("api_team_id")
    if not team_id:
        equipes = [e for e in api("teams", search="Versailles")["response"]
                   if e["team"].get("country") == "France"]
        if not equipes:
            raise RuntimeError("Équipe Versailles introuvable dans API-Football.")
        team_id = equipes[0]["team"]["id"]
        data["api_team_id"] = team_id

    matchs = []
    for f in api("fixtures", team=team_id, season=SAISON)["response"]:
        d = datetime.fromisoformat(f["fixture"]["date"].replace("Z", "+00:00")).astimezone(TZ)
        dom, ext = f["teams"]["home"], f["teams"]["away"]
        fini = f["fixture"]["status"]["short"] in {"FT", "AET", "PEN"}
        score = f"{f['goals']['home']}-{f['goals']['away']}" if fini else ""
        ligue = f["league"]["name"]
        comp = "Amical" if "friend" in ligue.lower() else joli_competition(
            ligue + " " + (f["league"].get("round") or ""))
        nom = lambda t: US if t["id"] == int(team_id) else joli_nom(t["name"])
        matchs.append([d.strftime("%Y-%m-%d"), "" if fini else d.strftime("%H:%M"), nom(dom), nom(ext), score, comp])
    matchs.sort(key=lambda m: m[0])
    if len(matchs) < MIN_MATCHS:
        raise RuntimeError(f"Seulement {len(matchs)} matchs renvoyés par l'API.")
    data["matches"] = matchs

    for bloc in api("standings", team=team_id, season=SAISON)["response"]:
        for groupe in bloc["league"]["standings"]:
            for ligne in groupe:
                if ligne["team"]["id"] == int(team_id):
                    data["rank"] = ligne["rank"]

    joueurs, page = [], 1
    while True:
        js = api("players", team=team_id, season=SAISON, page=page)
        for p in js["response"]:
            st = next((s for s in p["statistics"] if s["team"]["id"] == int(team_id)
                       and "friend" not in s["league"]["name"].lower()), None)
            if not st:
                continue
            g = st["goals"]
            joueurs.append([p["player"]["name"], {"Attacker": "Attaquant", "Midfielder": "Milieu",
                            "Defender": "Défenseur", "Goalkeeper": "Gardien"}.get(st["games"]["position"], ""),
                            st["games"].get("number") or 0, st["games"]["appearences"] or 0,
                            g["total"] or 0, g["assists"] or 0])
        if page >= js["paging"]["total"]:
            break
        page += 1
    if joueurs:
        joueurs.sort(key=lambda j: (-(j[4] + j[5]), -j[4], -j[3]))
        data["players"] = joueurs[:5]
        data["players_note"] = ("Championnat uniquement (source : API-Football, mise à jour automatique). "
                                "Classement par buts + passes décisives ; à égalité, le plus de buts, puis le plus de matchs joués.")
    data["sources"] = "API-Football (mise à jour automatique)."
    return f"{len(matchs)} matchs et {len(joueurs)} joueurs lus sur API-Football"


# ---------------------------------------------------------------- source Foot Direct (foot-direct.com)
FOOTDIRECT_URL = os.environ.get("FOOTDIRECT_URL", "https://www.foot-direct.com/equipe/fc-versailles-78")

def maj_footdirect(data: dict) -> str:
    """Complète les scores des matchs terminés et le classement depuis la page publique du club."""
    import difflib
    import requests
    from datetime import date as Date

    r = requests.get(FOOTDIRECT_URL, timeout=30, headers={
        "User-Agent": "Mozilla/5.0 (mise a jour automatique FC Versailles)",
        "Accept-Language": "fr-FR,fr;q=0.9",
    })
    r.raise_for_status()
    html = r.text

    # Matchs terminés : <div class="match" data-status="played" data-matchid="...">
    termines, vus = [], set()
    for m in re.finditer(r'data-status="played"\s+data-matchid="(\d+)"', html):
        if m.group(1) in vus:
            continue
        bloc = html[m.end(): m.end() + 4000].split('data-status="', 1)[0]  # sans déborder sur le match suivant
        d = re.search(r"match__topDate[^>]*>\s*\w+\s+(\d{1,2})/(\d{1,2})", bloc)
        noms = re.findall(r'match__team--(?:home|away).*?alt="([^"]+)"', bloc, re.S)
        buts = re.findall(r"match__score[^>]*>\s*(?:<strong>)?\s*(\d+)", bloc)
        if not d or len(noms) < 2 or len(buts) < 2:
            continue
        vus.add(m.group(1))
        jour, mois = int(d.group(1)), int(d.group(2))
        an = SAISON if mois >= 7 else SAISON + 1  # saison d'août à juin
        termines.append((Date(an, mois, jour), joli_nom(noms[0]), joli_nom(noms[1]), buts[0], buts[1]))
    if not termines:
        raise RuntimeError("aucun match terminé lu sur foot-direct.com (la page a peut-être changé).")

    # On retrouve chaque match dans data.json par sa date (à un jour près)
    changes = 0
    for date_fd, dom_fd, ext_fd, b_dom, b_ext in termines:
        if US not in (dom_fd, ext_fd):
            continue
        for m in data.get("matches", []):
            try:
                ecart = abs((datetime.strptime(m[0], "%Y-%m-%d").date() - date_fd).days)
            except ValueError:
                continue
            if ecart > 1:
                continue
            meme_sens = (m[2] == US) == (dom_fd == US)
            score = f"{b_dom}-{b_ext}" if meme_sens else f"{b_ext}-{b_dom}"
            if m[4] != score:
                if m[4]:
                    print(f"Score corrigé pour {m[0]} {m[2]}-{m[3]} : {m[4]} -> {score}")
                m[4] = score
                m[1] = ""
                changes += 1
            break
        else:
            print(f"Match du {date_fd} ({dom_fd}-{ext_fd}) absent de data.json : ignoré.")

    # Matchs à venir : on reprend la date et l'heure annoncées (changements de programmation TV)
    a_venir = {}
    for m in re.finditer(r'data-status="fixture"\s+data-matchid="(\d+)"', html):
        bloc = html[m.end(): m.end() + 4000].split('data-status="', 1)[0]
        noms = re.findall(r'match__team--(?:home|away).*?alt="([^"]+)"', bloc, re.S)
        jour = re.search(r'data-date="(\d{4})(\d{2})(\d{2})"', bloc)
        heure = re.search(r"match__dateTime[^>]*>\s*(\d{1,2}):(\d{2})", bloc)
        if len(noms) < 2 or not jour:
            continue  # équipes pas encore connues
        if m.group(1) in a_venir and not heure:
            continue  # on garde la version qui a une heure
        a_venir[m.group(1)] = (
            Date(int(jour.group(1)), int(jour.group(2)), int(jour.group(3))),
            joli_nom(noms[0]), joli_nom(noms[1]),
            f"{int(heure.group(1)):02d}:{heure.group(2)}" if heure else "",
        )

    def cle(nom: str) -> str:
        mots = re.sub(r"[^A-Z0-9 ]", " ", sans_accents(nom).upper()).split()
        return " ".join(w for w in mots if w not in {"FC", "US", "SC", "AS", "SM", "RC", "AC", "VF", "VFC", "FBBP"})

    aujourdhui = datetime.now(TZ).date()
    deplaces = 0
    for date_fd, dom_fd, ext_fd, heure_fd in a_venir.values():
        if US not in (dom_fd, ext_fd) or date_fd < aujourdhui:
            continue
        domicile = dom_fd == US
        adv = cle(ext_fd if domicile else dom_fd)
        meilleur, note_max = None, 0.6
        for m in data.get("matches", []):
            if m[4] or (m[2] == US) != domicile:
                continue
            try:
                d = datetime.strptime(m[0], "%Y-%m-%d").date()
            except ValueError:
                continue
            if abs((d - date_fd).days) > 21:  # même match = à moins de 3 semaines d'écart
                continue
            autre = cle(m[3] if domicile else m[2])
            note = 1.0 if (adv and autre and (adv in autre or autre in adv)) else difflib.SequenceMatcher(None, adv, autre).ratio()
            if note > note_max:
                meilleur, note_max = m, note
        if meilleur is None:
            print(f"Match à venir du {date_fd} ({dom_fd}-{ext_fd}) absent de data.json : ignoré.")
            continue
        nouvelle = date_fd.isoformat()
        if meilleur[0] != nouvelle or (heure_fd and meilleur[1] != heure_fd):
            print(f"Horaire mis à jour : {meilleur[2]}-{meilleur[3]} {meilleur[0]} {meilleur[1]} -> {nouvelle} {heure_fd or meilleur[1]}")
            meilleur[0] = nouvelle
            if heure_fd:
                meilleur[1] = heure_fd
            deplaces += 1
    data["matches"].sort(key=lambda x: x[0])

    # Classement : « Versailles occupe actuellement la 4e position »
    texte = re.sub(r"<[^>]+>", " ", html)
    rang = re.search(r"occupe actuellement la (\d{1,2})e position", texte)
    if rang:
        data["rank"] = int(rang.group(1))
    data["sources"] = "foot-direct.com (complément automatique, FFF indisponible)."
    return (f"{len(termines)} matchs terminés lus sur foot-direct.com, {changes} score(s) ajouté(s) ou corrigé(s), "
            f"{deplaces} date(s)/heure(s) de match à venir mise(s) à jour")

# ---------------------------------------------------------------- source TheSportsDB (complément gratuit)
TSDB_KEY = os.environ.get("THESPORTSDB_KEY", "").strip() or "123"
TSDB = f"https://www.thesportsdb.com/api/v1/json/{TSDB_KEY}"
TSDB_LIGUE3 = "4637"  # identifiant de la Ligue 3 chez TheSportsDB

# Noms affichés -> noms TheSportsDB, quand ils diffèrent. Ajoutez des lignes si besoin.
NOMS_TSDB = {
    "La Roche-sur-Yon": "VFC La Roche-sur-Yon", "Le Puy": "Le Puy-en-Velay",
    "Quevilly-Rouen": "Quevilly-Rouen Métropole", "Villefranche": "Villefranche Beaujolais",
    "Thionville": "Thionville Lusitanos", "Aubagne": "Aubagne Air Bel", "FC Nantes": "Nantes",
}

def tsdb(chemin: str, **params):
    import time
    import requests

    time.sleep(2.1)  # formule gratuite : 30 requêtes par minute au maximum
    r = requests.get(f"{TSDB}/{chemin}", params=params, timeout=30)
    r.raise_for_status()
    return r.json()

def maj_tsdb(data: dict) -> str:
    """Complète les scores manquants des matchs déjà joués, sans toucher au calendrier."""
    saison = f"{SAISON}-{SAISON + 1}"
    aujourdhui = datetime.now(TZ).strftime("%Y-%m-%d")
    trouves = 0
    for m in data.get("matches", []):
        date, dom, ext, score = m[0], m[2], m[3], m[4]
        if score or date >= aujourdhui:
            continue
        for d_nom, e_nom in {(NOMS_TSDB.get(dom, dom), NOMS_TSDB.get(ext, ext)), (dom, ext)}:
            evts = tsdb("searchevents.php", e=f"{d_nom} vs {e_nom}".replace(" ", "_"), s=saison).get("event") or []
            ev = next((e for e in evts
                       if e.get("dateEvent") == date
                       and e.get("strStatus") in {"FT", "AET", "PEN", "Match Finished"}
                       and e.get("intHomeScore") not in (None, "")
                       and e.get("intAwayScore") not in (None, "")), None)
            if ev:
                m[4] = f"{ev['intHomeScore']}-{ev['intAwayScore']}"
                m[1] = ""
                trouves += 1
                break
    try:  # classement : la formule gratuite ne donne que les 5 premiers
        for ligne in tsdb("lookuptable.php", l=TSDB_LIGUE3, s=saison).get("table") or []:
            if joli_nom(ligne.get("strTeam", "")) == US:
                data["rank"] = int(ligne["intRank"])
    except Exception as e:
        print(f"Classement TheSportsDB non lu : {e}")
    data["sources"] = "TheSportsDB (complément automatique, FFF indisponible)."
    return f"{trouves} score(s) complété(s) via TheSportsDB"

# ---------------------------------------------------------------- classement complet de la Ligue 3
CLASSEMENT_URL = os.environ.get("CLASSEMENT_URL", "https://www.foot-direct.com/france/ligue-3/classement")
ZONES = {"ranking--qualifying": "promo", "ranking--qualifying--2": "playoff", "ranking--relegation": "releg"}

def maj_classement(data: dict) -> str:
    """Lit le classement complet (18 équipes) sur foot-direct.com et le range dans data["standings"]."""
    import requests

    r = requests.get(CLASSEMENT_URL, timeout=30, headers={
        "User-Agent": "Mozilla/5.0 (mise a jour automatique FC Versailles)",
        "Accept-Language": "fr-FR,fr;q=0.9",
    })
    r.raise_for_status()
    html = r.text
    debut = html.find("<tbody", html.find("<table"))
    fin = html.find("</tbody>", debut)
    if debut < 0 or fin < 0:
        raise RuntimeError("tableau du classement introuvable (la page a peut-être changé).")
    nettoie = lambda s: re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", s)).strip()
    lignes = []
    for attrs, contenu in re.findall(r"<tr([^>]*)>(.*?)</tr>", html[debut:fin], re.S):
        cases = [nettoie(c) for c in re.findall(r"<td[^>]*>(.*?)</td>", contenu, re.S)]
        # cases : évolution, rang, équipe, Pts, J, G, N, D, BP, BC, DIF
        if len(cases) < 11 or not cases[1].isdigit():
            continue
        classe = re.search(r'class="([^"]*)"', attrs)
        zone = ZONES.get(classe.group(1).strip(), "") if classe else ""
        try:
            chiffres = [int(x) for x in cases[3:11]]
        except ValueError:
            continue
        lignes.append([int(cases[1]), cases[2], *chiffres, zone])
    if len(lignes) < 10:
        raise RuntimeError(f"seulement {len(lignes)} équipes lues dans le classement.")
    data["standings"] = lignes
    data["standings_source"] = "foot-direct.com, classement général de la Ligue 3"
    for ligne in lignes:
        if "VERSAILLES" in ligne[1].upper():
            data["rank"] = ligne[0]
    return f"classement complet lu ({len(lignes)} équipes)"

# ---------------------------------------------------------------- programme
def main() -> int:
    data = charger()
    avant = json.dumps({k: data.get(k) for k in ("matches", "rank", "players", "standings")}, ensure_ascii=False)
    etapes = [("FFF", maj_fff)]
    if os.environ.get("API_FOOTBALL_KEY", "").strip():
        etapes.append(("API-Football", maj_api))
    etapes.append(("Foot Direct", maj_footdirect))
    etapes.append(("TheSportsDB", maj_tsdb))
    bilan = None
    for nom, fonction in etapes:
        try:
            bilan = fonction(data)
            print(f"Source utilisée : {nom}")
            break
        except Exception as e:
            print(f"⚠️  {nom} indisponible : {e}")
    if bilan is None:
        print("⚠️  Aucune source n'a fonctionné pour les matchs.")
    try:  # le classement complet est lu à chaque fois, indépendamment des matchs
        print(maj_classement(data))
    except Exception as e:
        print(f"⚠️  Classement complet non mis à jour (on garde l'ancien) : {e}")
    apres = json.dumps({k: data.get(k) for k in ("matches", "rank", "players", "standings")}, ensure_ascii=False)
    if avant == apres:
        print(f"Rien de nouveau ({bilan or 'aucune source pour les matchs'}).")
        return 0
    enregistrer(data)
    print(f"✅ data.json mis à jour : {bilan or 'classement seulement'}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
