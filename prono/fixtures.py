"""Récupère les matchs à venir via football-data.org (plan gratuit)
et choisit les plus intéressants de chaque jour."""
import datetime as dt
import math
import os
import time
from collections import defaultdict
from dataclasses import dataclass, field
from zoneinfo import ZoneInfo

import requests

from .interest import interest

API_URL = "https://api.football-data.org/v4"
PARIS = ZoneInfo("Europe/Paris")
MAX_RANGE_DAYS = 10            # football-data.org limite la plage de dates à 10 jours

# Les 5 grands championnats (codes football-data.org)
DOMESTIC_LEAGUES = {
    "FL1": "Ligue 1",
    "PL": "Premier League",
    "PD": "La Liga",
    "SA": "Serie A",
    "BL1": "Bundesliga",
}
# Compétitions suivies : les 5 championnats + la Ligue des champions
DEFAULT_LEAGUES = {**DOMESTIC_LEAGUES, "CL": "Champions League"}


@dataclass
class Fixture:
    id: int
    league: str
    kickoff: dt.datetime
    home: str
    away: str
    # probabilité (0-1) que l'équipe à domicile gagne, hors match nul
    home_win_prob: float = 0.5
    extra: dict = field(default_factory=dict)


def _get(path: str, params: dict | None = None) -> dict:
    token = os.environ["FOOTBALL_DATA_TOKEN"]
    for attempt in range(3):
        r = requests.get(f"{API_URL}/{path}", params=params,
                         headers={"X-Auth-Token": token}, timeout=20)
        if r.status_code == 429:          # limite de 10 appels/minute atteinte
            time.sleep(15)
            continue
        if r.status_code >= 400:
            raise RuntimeError(f"football-data.org {r.status_code} sur /{path} : {r.text[:200]}")
        return r.json()
    raise RuntimeError("football-data.org : trop de requêtes, réessaie plus tard")


def _standings(code: str) -> dict[int, dict]:
    """Par équipe : points par match et place au classement (1 requête par compétition)."""
    try:
        data = _get(f"competitions/{code}/standings")
    except Exception as exc:
        print(f"  ! classement indisponible pour {code}: {exc}")
        return {}
    table = {}
    for group in data.get("standings", []):
        if group.get("type") != "TOTAL":
            continue
        for row in group["table"]:
            played = row.get("playedGames") or 0
            table[row["team"]["id"]] = {
                "ppg": row["points"] / played if played else None,
                "position": row.get("position"),
            }
    return table


def _home_win_prob(home_ppg: float | None, away_ppg: float | None) -> float:
    """Modèle simple : écart de points par match + avantage du terrain."""
    if home_ppg is None or away_ppg is None:
        return 0.55                     # pas de classement : léger avantage domicile
    diff = home_ppg - away_ppg + 0.25   # 0.25 pt/match ~ avantage du terrain
    p = 1 / (1 + math.exp(-1.2 * diff))
    return min(0.8, max(0.2, p))        # on garde toujours une part de suspense


def fetch_upcoming(start: dt.date, days: int, leagues: dict[str, str] | None = None) -> list[Fixture]:
    """Tous les matchs à venir sur [start, start + days[ (heure de Paris), avec
    probabilité de victoire et score d'intérêt. 1 appel + 1 par championnat."""
    leagues = leagues or DEFAULT_LEAGUES
    days = max(1, min(days, MAX_RANGE_DAYS - 1))
    data = _get("matches", {
        "competitions": ",".join(leagues),
        "dateFrom": start.isoformat(),
        "dateTo": (start + dt.timedelta(days=days)).isoformat(),   # dates UTC : +1 jour de marge
    })
    end = start + dt.timedelta(days=days)
    fixtures, team_ids = [], {}
    for m in data.get("matches", []):
        if m["status"] not in ("SCHEDULED", "TIMED"):
            continue                    # match commencé, terminé ou reporté
        kickoff = dt.datetime.fromisoformat(m["utcDate"].replace("Z", "+00:00")).astimezone(PARIS)
        if not start <= kickoff.date() < end:
            continue
        code = m["competition"]["code"]
        if code not in leagues:
            continue                    # l'API renvoie parfois d'autres compétitions (ex. Championship)
        home, away = m["homeTeam"], m["awayTeam"]
        fixtures.append(Fixture(
            id=m["id"],
            league=leagues[code],
            kickoff=kickoff,
            home=home.get("shortName") or home["name"],
            away=away.get("shortName") or away["name"],
            extra={"code": code, "home_tla": home.get("tla"), "away_tla": away.get("tla"),
                   "home_full": home["name"], "away_full": away["name"]},
        ))
        team_ids[m["id"]] = (home["id"], away["id"])

    codes = {f.extra["code"] for f in fixtures}
    if "CL" in codes:
        codes |= set(DOMESTIC_LEAGUES)      # forme en championnat des clubs engagés en C1
    tables = {code: _standings(code) for code in codes}
    domestic = {}
    for code in DOMESTIC_LEAGUES:
        domestic.update(tables.get(code, {}))
    for f in fixtures:
        h, a = team_ids[f.id]
        table = tables.get(f.extra["code"], {})
        th, ta = table.get(h, {}), table.get(a, {})
        ppg_h, ppg_a = th.get("ppg"), ta.get("ppg")
        if f.extra["code"] == "CL":
            # La phase de C1 ne compte que 8 matchs : on préfère la forme en championnat
            # (5 grands championnats), sinon le classement de la C1.
            ppg_h = domestic.get(h, {}).get("ppg") or ppg_h
            ppg_a = domestic.get(a, {}).get("ppg") or ppg_a
        f.home_win_prob = _home_win_prob(ppg_h, ppg_a)
        f.extra["home_pos"], f.extra["away_pos"] = th.get("position"), ta.get("position")
        score, reasons = interest(f.extra["home_full"], f.extra["away_full"], f.extra["code"],
                                  th.get("position"), ta.get("position"))
        f.extra["interest"], f.extra["interest_reasons"] = score, reasons
    return fixtures


def pick_top(fixtures: list[Fixture], per_day: int) -> dict[dt.date, list[Fixture]]:
    """Garde les `per_day` matchs les plus intéressants de chaque jour."""
    by_day = defaultdict(list)
    for f in fixtures:
        by_day[f.kickoff.date()].append(f)
    return {d: sorted(fs, key=lambda f: -f.extra.get("interest", 0))[:per_day]
            for d, fs in sorted(by_day.items())}


def fetch_fixtures(date: dt.date, leagues: dict[str, str], limit: int,
                   with_predictions: bool = True) -> list[Fixture]:
    """Matchs les plus intéressants d'un jour donné (compatibilité test_pipeline)."""
    return pick_top(fetch_upcoming(date, 1, leagues), limit).get(date, [])


def manual_fixture(home: str, away: str, date: dt.date, time: dt.time, winner: str | None = None,
                   competition: str = "Friendly", home_code: str | None = None,
                   away_code: str | None = None) -> Fixture:
    """Match saisi à la main (amical, Ligue des nations…).
    winner : nom de l'équipe gagnante, ou "home"/"away"/"1"/"2" ; None = 50/50."""
    import zlib
    kickoff = dt.datetime.combine(date, time, PARIS)
    forced = None
    if winner:
        w = winner.strip().lower()
        if w in (home.lower(), "home", "1", "domicile"):
            forced = 0
        elif w in (away.lower(), "away", "2", "exterieur", "extérieur"):
            forced = 1
        else:
            raise ValueError(f"vainqueur « {winner} » inconnu : indique « {home} » ou « {away} »")
    # identifiant stable (même match = même id, donc pas de doublon), hors plage de l'API
    fid = 800_000_000 + zlib.crc32(f"{home}|{away}|{date}".lower().encode()) % 100_000_000
    prob = {0: 1.0, 1: 0.0, None: 0.5}[forced]
    return Fixture(fid, competition, kickoff, home, away, prob, extra={
        "code": "MANUAL", "home_tla": (home_code or "").upper() or None,
        "away_tla": (away_code or "").upper() or None, "home_full": home, "away_full": away,
        "interest": "manuel", "interest_reasons": ["match saisi à la main"], "forced_winner": forced,
    })


def demo_fixtures(date: dt.date) -> list[Fixture]:
    """Matchs fictifs pour tester sans clé API."""
    at = lambda h, m: dt.datetime.combine(date, dt.time(h, m), PARIS)
    demo = [
        (900001, "Ligue 1", "FL1", at(21, 0), "PSG", "Marseille", "Paris Saint-Germain FC",
         "Olympique de Marseille", 0.68, "PSG", "MAR"),
        (900002, "Premier League", "PL", at(17, 30), "Arsenal", "Chelsea", "Arsenal FC",
         "Chelsea FC", 0.57, "ARS", "CHE"),
        (900003, "La Liga", "PD", at(18, 30), "Real Madrid", "Atleti", "Real Madrid CF",
         "Club Atlético de Madrid", 0.6, "RMA", "ATM"),
        (900004, "Bundesliga", "BL1", at(15, 30), "Mainz", "Augsburg", "1. FSV Mainz 05",
         "FC Augsburg", 0.55, "M05", "FCA"),
        (900005, "Champions League", "CL", at(21, 0), "Bayern", "Benfica", "FC Bayern München",
         "Sport Lisboa e Benfica", 0.7, "FCB", "SLB"),
    ]
    out = []
    for fid, league, code, ko, h, a, hf, af, p, ht, at_ in demo:
        fid += date.toordinal() % 1000 * 10        # ids différents d'un jour à l'autre
        score, reasons = interest(hf, af, code)
        out.append(Fixture(fid, league, ko, h, a, p, extra={
            "code": code, "home_tla": ht, "away_tla": at_, "home_full": hf, "away_full": af,
            "interest": score, "interest_reasons": reasons}))
    return out
