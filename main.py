"""Génère les vidéos « prono » des matchs les plus suivis, et peut les programmer
sur TikTok + YouTube Shorts (via Zernio), chacune le jour de son match.

Exemples :
    python main.py --demo                          # matchs fictifs, sans API
    python main.py                                 # 2 plus gros matchs du jour
    python main.py --days 7                        # 2 plus gros matchs par jour, 7 prochains jours
    python main.py --days 7 --publish              # … et programmation automatique
    python main.py --days 7 --publish --dry-run    # affiche la programmation sans rien publier

Match saisi à la main (amical, Ligue des nations…) :
    python main.py --home France --away Brésil --date 2026-12-05 --time 21:00 --winner France \
                   --competition "International Friendly" --publish
"""
import argparse
import datetime as dt
import json
import os
import random
import time
from pathlib import Path

from prono.captions import captions
from prono.fixtures import DEFAULT_LEAGUES, demo_fixtures, fetch_upcoming, manual_fixture, pick_top
from prono.games import GAMES
from prono.palette import random_palette
from prono.video import VideoWriter


def load_dotenv(path=".env"):
    """Mini lecteur de .env (évite une dépendance de plus)."""
    if not os.path.exists(path):
        return
    for line in open(path, encoding="utf-8"):
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip())


def caption(fx) -> str:
    """Description TikTok (gardé pour test_pipeline.py)."""
    return captions(fx)["tiktok_description"]


def select_matches(start: dt.date, days: int, per_day: int, demo: bool) -> dict:
    if demo:
        all_fx = [f for i in range(days) for f in demo_fixtures(start + dt.timedelta(days=i))]
    else:
        all_fx = fetch_upcoming(start, days, DEFAULT_LEAGUES)
    return pick_top(all_fx, per_day)


def render_day(day: dt.date, fixtures, out: Path, game_choice: str) -> list[dict]:
    """Génère les vidéos d'un jour et met à jour son manifest.json."""
    out_dir = out / day.isoformat()
    out_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = out_dir / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.exists() else []
    known = {e["fixture_id"]: e for e in manifest}

    for k, fx in enumerate(fixtures):
        old = known.get(fx.id)
        if old and (out_dir / old["video"]).exists():
            print(f"= {fx.home} vs {fx.away} : vidéo déjà générée ({old['video']})")
            continue
        # Graine propre à chaque match : couleurs, jeu et parcours différents à chaque vidéo,
        # mais reproductibles si on relance le script pour le même match.
        rng = random.Random(f"{fx.id}-{day}")
        game_name = rng.choice(list(GAMES)) if game_choice == "random" else game_choice
        game = GAMES[game_name](fx, random_palette(rng), rng)

        stem = f"{fx.id}_{game_name}"
        video_path = out_dir / f"{stem}.mp4"
        print(f"▶ {fx.kickoff:%d/%m %H:%M}  {fx.home} vs {fx.away} ({fx.league}) – {game_name}, "
              f"intérêt {fx.extra.get('interest', '?')}, proba domicile {fx.home_win_prob:.0%}")
        t0 = time.time()
        writer = VideoWriter(str(video_path))
        try:
            winner = game.run(writer)
        finally:
            writer.close()
        winner_name = (fx.home, fx.away)[winner]
        print(f"  ✓ {video_path} ({time.time() - t0:.0f}s) – prono : {winner_name}")

        texts = captions(fx, hook_index=fx.id + k)
        (out_dir / f"{stem}.txt").write_text(
            f"{texts['youtube_title']}\n\n{texts['tiktok_description']}", encoding="utf-8")
        entry = {
            "fixture_id": fx.id, "league": fx.league, "kickoff": fx.kickoff.isoformat(),
            "home": fx.home, "away": fx.away, "home_win_prob": fx.home_win_prob,
            "interest": fx.extra.get("interest"), "game": game_name, "prediction": winner_name,
            "video": video_path.name, **texts,
        }
        manifest = [e for e in manifest if e["fixture_id"] != fx.id] + [entry]
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return manifest


def main():
    load_dotenv()
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", type=dt.date.fromisoformat, default=dt.date.today(),
                    help="premier jour (par défaut aujourd'hui)")
    ap.add_argument("--days", type=int, default=1, help="nombre de jours à couvrir (max 9)")
    ap.add_argument("--per-day", type=int, default=int(os.environ.get("MATCHES_PER_DAY", 2)),
                    help="matchs par jour (les plus suivis)")
    ap.add_argument("--game", choices=list(GAMES) + ["random"], default="random")
    ap.add_argument("--demo", action="store_true", help="matchs fictifs, sans API")
    ap.add_argument("--publish", action="store_true", help="programmer sur TikTok + YouTube via Zernio")
    ap.add_argument("--dry-run", action="store_true", help="avec --publish : afficher sans publier")
    ap.add_argument("--out", default="output")
    manual = ap.add_argument_group("match saisi à la main")
    manual.add_argument("--home", help="équipe à domicile (ex. France)")
    manual.add_argument("--away", help="équipe à l'extérieur (ex. Brésil)")
    manual.add_argument("--time", type=dt.time.fromisoformat, help="heure du coup d'envoi (ex. 21:00)")
    manual.add_argument("--winner", help="équipe qui doit gagner (sinon 50/50)")
    manual.add_argument("--competition", default="International Friendly",
                        help="nom affiché (ex. \"Nations League\")")
    manual.add_argument("--home-code", help="code 3 lettres affiché dans la balle (ex. FRA)")
    manual.add_argument("--away-code", help="code 3 lettres (ex. BRA)")
    args = ap.parse_args()

    if args.home or args.away:
        if not (args.home and args.away and args.time):
            ap.error("un match manuel demande --home, --away et --time (et --date si ce n'est pas aujourd'hui)")
        try:
            fx = manual_fixture(args.home, args.away, args.date, args.time, args.winner,
                                args.competition, args.home_code, args.away_code)
        except ValueError as exc:
            ap.error(str(exc))
        by_day = {args.date: [fx]}
        args.days = 1
    else:
        demo = args.demo or not os.environ.get("FOOTBALL_DATA_TOKEN")
        if demo and not args.demo:
            print("FOOTBALL_DATA_TOKEN absent : passage en mode démo")
        by_day = select_matches(args.date, args.days, args.per_day, demo)
    if not by_day:
        print("Aucun match à venir sur la période dans les 5 grands championnats.")
        return

    print("Matchs retenus :")
    for day, fixtures in by_day.items():
        for fx in fixtures:
            reasons = ", ".join(fx.extra.get("interest_reasons", []))
            print(f"  {day:%d/%m}  {fx.home} vs {fx.away} ({fx.league}) — intérêt "
                  f"{fx.extra.get('interest')} : {reasons}")
    print()

    out = Path(args.out)
    for day, fixtures in by_day.items():
        render_day(day, fixtures, out, args.game)

    if args.publish:
        from prono.publish import publish_range
        print("\nProgrammation sur Zernio…")
        n = publish_range(out, args.date, args.days, dry_run=args.dry_run)
        print(f"\n{n} vidéo(s) programmée(s).")


if __name__ == "__main__":
    main()
