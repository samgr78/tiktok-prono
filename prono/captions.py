"""Titres, descriptions et hashtags (en anglais, pour un référencement plus large).

Les vidéos sont présentées comme des mini-jeux de divertissement : aucun
vocabulaire de paris ou de pronostic (prediction, tips, odds, bet…), que les
plateformes assimilent à du contenu de jeux d'argent.
"""
import re
import unicodedata

GAME_NAMES = {
    "ball_race": "Marble Race",
    "ring_escape": "Ring Escape",
    "color_war": "Color War",
    "ball_battle": "Ball Battle",
}
LEAGUE_TAGS = {
    "Ligue 1": ["ligue1"],
    "Premier League": ["premierleague"],
    "La Liga": ["laliga"],
    "Serie A": ["seriea"],
    "Bundesliga": ["bundesliga"],
    "Champions League": ["championsleague"],
}
BASE_TAGS = ["football", "soccer", "simulation", "minigame", "satisfying"]

# Accroches variées : évite que toutes les descriptions se ressemblent
HOOKS = [
    "Who wins this {game}? Watch till the end 👀",
    "Two teams, one {game}, only one winner 🔥",
    "{game} time! Which ball is yours? ⚽",
    "Pick your side before the start 👀",
    "Stay until the end of this {game} 🔥",
]
QUESTIONS = [
    "Which team were you cheering for? 💬",
    "Who's your team? Tell us in the comments 💬",
    "Did your team win the {game}? 💬",
]


def _tag(name: str) -> str:
    """'Atlético Madrid' -> 'atleticomadrid'."""
    s = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]", "", s)


def _kickoff(fx) -> str:
    tz = fx.kickoff.tzname() or "CET"
    return f"{fx.kickoff:%a %d %b, %H:%M} {tz}"


def game_label(game: str | None) -> str:
    return GAME_NAMES.get(game or "", "Mini Game")


def hashtags(fx, game=None, extra=()) -> list[str]:
    tags = (BASE_TAGS + [_tag(game_label(game))] + LEAGUE_TAGS.get(fx.league, [])
            + [_tag(fx.home), _tag(fx.away)] + list(extra))
    seen, out = set(), []
    for t in tags:
        if t and t not in seen:
            seen.add(t)
            out.append(t)
    return out


def tiktok_description(fx, game=None, hook_index: int = 0) -> str:
    g = game_label(game)
    hook = HOOKS[hook_index % len(HOOKS)].format(game=g)
    question = QUESTIONS[hook_index % len(QUESTIONS)].format(game=g)
    tags = " ".join(f"#{t}" for t in hashtags(fx, game, ["fyp"]))
    return (f"⚽ {fx.home} vs {fx.away} — {hook}\n"
            f"🏟️ {fx.league} • {_kickoff(fx)}\n"
            f"{question}\n\n{tags}")


def youtube_title(fx, game=None) -> str:
    title = f"{fx.home} vs {fx.away} ⚽ {game_label(game)} | {fx.league} #shorts"
    if len(title) > 100:
        title = f"{fx.home} vs {fx.away} ⚽ {game_label(game)} #shorts"
    return title[:100]


def youtube_description(fx, game=None, hook_index: int = 0) -> str:
    g = game_label(game)
    hook = HOOKS[hook_index % len(HOOKS)].format(game=g)
    tags = " ".join(f"#{t}" for t in hashtags(fx, game, ["shorts"]))
    return (f"{fx.home} vs {fx.away} — {hook}\n"
            f"{fx.league} • {_kickoff(fx)}\n\n"
            "Every match day, the biggest games get their own physics mini-game: marble races, "
            "ring escapes, color wars and ball battles. Just for fun! "
            "Subscribe to see tomorrow's matchups.\n\n"
            f"{tags}")


def youtube_tags(fx, game=None) -> list[str]:
    """Tags YouTube : 100 caractères max chacun, 500 au total."""
    tags = [f"{fx.home} vs {fx.away}", game_label(game), fx.home, fx.away, fx.league,
            "football simulation", "marble race", "satisfying", "football", "soccer", "shorts"]
    out, total = [], 0
    for t in tags:
        t = t[:100]
        if total + len(t) > 480:
            break
        out.append(t)
        total += len(t)
    return out


def captions(fx, hook_index: int = 0, game: str | None = None) -> dict:
    return {
        "tiktok_description": tiktok_description(fx, game, hook_index),
        "youtube_title": youtube_title(fx, game),
        "youtube_description": youtube_description(fx, game, hook_index),
        "youtube_tags": youtube_tags(fx, game),
    }
