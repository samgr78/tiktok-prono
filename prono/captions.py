"""Titres, descriptions et hashtags (en anglais, pour un référencement plus large)."""
import re
import unicodedata

LEAGUE_TAGS = {
    "Ligue 1": ["ligue1"],
    "Premier League": ["premierleague", "epl"],
    "La Liga": ["laliga"],
    "Serie A": ["seriea"],
    "Bundesliga": ["bundesliga"],
    "Champions League": ["championsleague", "ucl"],
}
BASE_TAGS = ["football", "soccer", "prediction", "footballprediction"]

# Accroches variées : évite que toutes les descriptions se ressemblent
HOOKS = [
    "Who wins tonight? Watch till the end 👀",
    "Our simulation picked a winner… do you agree? 👀",
    "Who takes this one? The answer is at the end 👀",
    "Prediction time! Stay until the end 🔥",
    "One simulation, one winner. Who's your pick? ⚽",
]


def _tag(name: str) -> str:
    """'Atlético Madrid' -> 'atleticomadrid'."""
    s = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]", "", s)


def _kickoff(fx) -> str:
    tz = fx.kickoff.tzname() or "CET"
    return f"{fx.kickoff:%a %d %b, %H:%M} {tz}"


def hashtags(fx, extra=()) -> list[str]:
    tags = BASE_TAGS + LEAGUE_TAGS.get(fx.league, []) + [_tag(fx.home), _tag(fx.away)] + list(extra)
    seen, out = set(), []
    for t in tags:
        if t and t not in seen:
            seen.add(t)
            out.append(t)
    return out


def tiktok_description(fx, hook_index: int = 0) -> str:
    hook = HOOKS[hook_index % len(HOOKS)]
    tags = " ".join(f"#{t}" for t in hashtags(fx, ["fyp", "foryou"]))
    return (f"🔮 {fx.home} vs {fx.away} — {hook}\n"
            f"🏆 {fx.league} • {_kickoff(fx)}\n"
            f"Drop your prediction in the comments ⬇️\n\n{tags}")


def youtube_title(fx) -> str:
    title = f"{fx.home} vs {fx.away} ⚽ Who Wins? {fx.league} Prediction #shorts"
    if len(title) > 100:
        title = f"{fx.home} vs {fx.away} ⚽ {fx.league} Prediction #shorts"
    return title[:100]


def youtube_description(fx, hook_index: int = 0) -> str:
    hook = HOOKS[hook_index % len(HOOKS)]
    tags = " ".join(f"#{t}" for t in hashtags(fx, ["shorts"]))
    return (f"{fx.home} vs {fx.away} — {hook}\n"
            f"{fx.league} • {_kickoff(fx)}\n\n"
            "Every match day we simulate the biggest games with a physics mini-game. "
            "The winner is weighted by the teams' current form. Subscribe for tomorrow's predictions!\n\n"
            f"{tags}")


def youtube_tags(fx) -> list[str]:
    """Tags YouTube : 100 caractères max chacun, 500 au total."""
    tags = [f"{fx.home} vs {fx.away}", f"{fx.league} prediction", fx.home, fx.away,
            "football prediction", "soccer prediction", fx.league, "football", "soccer", "shorts"]
    out, total = [], 0
    for t in tags:
        t = t[:100]
        if total + len(t) > 480:
            break
        out.append(t)
        total += len(t)
    return out


def captions(fx, hook_index: int = 0) -> dict:
    return {
        "tiktok_description": tiktok_description(fx, hook_index),
        "youtube_title": youtube_title(fx),
        "youtube_description": youtube_description(fx, hook_index),
        "youtube_tags": youtube_tags(fx),
    }
