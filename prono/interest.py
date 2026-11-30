"""Score d'intérêt d'un match : sert à choisir les matchs qui attirent le plus.

Les volumes de paris ne sont pas publics, on s'appuie donc sur ce qui fait
l'audience d'un match :
  - la popularité des deux clubs (liste faite à la main, 0 à 10) ;
  - les derbys / classiques (PSG-OM, Real-Barça, Inter-Milan…) ;
  - le classement : choc entre équipes du haut de tableau, écart de places.
"""
import unicodedata

# Popularité (audience, réseaux sociaux, poids chez les parieurs). Les clés
# sont des mots du nom officiel renvoyé par l'API (sans accents, en minuscules).
POPULARITY = {
    # Ligue 1
    "paris saint-germain": 10, "marseille": 8, "lyon": 6, "monaco": 5, "lille": 5,
    "lens": 4, "nice": 4, "rennais": 4, "nantes": 3, "strasbourg": 3,
    # Premier League
    "manchester united": 10, "liverpool": 10, "manchester city": 9, "arsenal": 9,
    "chelsea": 9, "tottenham": 8, "newcastle": 6, "aston villa": 5, "west ham": 4, "everton": 4,
    # La Liga
    "real madrid": 10, "barcelona": 10, "atletico": 7, "sevilla": 5, "athletic": 5,
    "betis": 4, "valencia": 4, "villarreal": 4, "real sociedad": 4,
    # Serie A
    "juventus": 9, "milan": 8, "internazionale": 8, "napoli": 7, "roma": 7,
    "lazio": 5, "atalanta": 5, "fiorentina": 4,
    # Bundesliga
    "bayern": 10, "dortmund": 8, "leverkusen": 6, "leipzig": 5, "frankfurt": 4,
    "stuttgart": 4, "schalke": 4,
    # Autres clubs habitués de la Ligue des champions
    "benfica": 6, "porto": 6, "sporting": 5, "ajax": 6, "psv": 5, "feyenoord": 4,
    "celtic": 5, "rangers": 4, "galatasaray": 5, "fenerbahce": 4, "brugge": 4,
    "olympiacos": 4, "salzburg": 3, "shakhtar": 3,
}

# Derbys et classiques : (mot du club A, mot du club B)
DERBIES = [
    ("paris saint-germain", "marseille"), ("marseille", "lyon"), ("paris saint-germain", "lyon"),
    ("lille", "lens"), ("monaco", "nice"),
    ("manchester united", "manchester city"), ("liverpool", "everton"),
    ("liverpool", "manchester united"), ("arsenal", "tottenham"), ("arsenal", "chelsea"),
    ("chelsea", "tottenham"), ("liverpool", "manchester city"),
    ("real madrid", "barcelona"), ("real madrid", "atletico"), ("sevilla", "betis"),
    ("barcelona", "atletico"),
    ("internazionale", "milan"), ("juventus", "internazionale"), ("roma", "lazio"),
    ("juventus", "milan"), ("napoli", "juventus"),
    ("bayern", "dortmund"), ("dortmund", "schalke"),
]

# Bonus par compétition : une soirée de C1 attire plus qu'un match de championnat
LEAGUE_BONUS = {"CL": 3.0, "PL": 1.0, "PD": 0.5, "FL1": 0.5, "SA": 0.3, "BL1": 0.3}


def _norm(name: str) -> str:
    s = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    return f" {s} "


def _key(name: str) -> str | None:
    """Clé de popularité du club, ou None si club peu suivi."""
    n = _norm(name)
    # « milan » ne doit pas matcher « internazionale milano » : on teste le plus long d'abord
    for k in sorted(POPULARITY, key=len, reverse=True):
        if f" {k} " in n or (" " in k and k in n):
            return k
    return None


def popularity(name: str) -> int:
    k = _key(name)
    return POPULARITY.get(k, 2) if k else 2


def is_derby(home: str, away: str) -> bool:
    a, b = _key(home), _key(away)
    return bool(a and b) and ((a, b) in DERBIES or (b, a) in DERBIES)


def interest(home: str, away: str, league_code: str = "",
             home_pos: int | None = None, away_pos: int | None = None) -> tuple[float, list[str]]:
    """Renvoie (score, raisons). Plus le score est haut, plus le match attire."""
    ph, pa = popularity(home), popularity(away)
    score = ph + pa
    reasons = [f"popularité {ph}+{pa}"]
    if ph >= 7 and pa >= 7:
        score += 4
        reasons.append("affiche entre gros clubs")
    if is_derby(home, away):
        score += 6
        reasons.append("derby / classique")
    if home_pos and away_pos:
        if home_pos <= 6 and away_pos <= 6:
            score += 3
            reasons.append(f"choc du haut de tableau ({home_pos}e vs {away_pos}e)")
        score += 2 * max(0.0, 1 - abs(home_pos - away_pos) / 20)
    score += LEAGUE_BONUS.get(league_code, 0)
    return round(score, 2), reasons
