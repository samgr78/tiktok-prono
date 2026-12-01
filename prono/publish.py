"""Publication programmée sur TikTok et YouTube Shorts via l'API Zernio.

Chaque vidéo est envoyée à Zernio puis programmée le jour du match,
PUBLISH_HOURS_BEFORE heures avant le coup d'envoi (4 h par défaut).
C'est Zernio qui publie à l'heure dite : l'ordinateur peut être éteint.

Le manifest.json de chaque jour garde l'identifiant du post Zernio :
relancer la commande ne publie jamais deux fois la même vidéo.

Utilisation seule (pour des vidéos déjà générées) :
    python -m prono.publish --days 7            # publie output/<date>/ des 7 prochains jours
    python -m prono.publish --days 7 --dry-run  # affiche ce qui serait envoyé, sans rien publier
"""
import argparse
import datetime as dt
import json
import os
import time
from pathlib import Path
from zoneinfo import ZoneInfo

import requests

API_URL = "https://zernio.com/api/v1"
PARIS = ZoneInfo("Europe/Paris")
RETRY_WAITS = (30, 90, 180)        # secondes entre deux essais (erreurs temporaires)


class ZernioError(RuntimeError):
    pass


def wanted_platforms() -> set[str]:
    """Plateformes visées, réglables dans le .env : PLATFORMS=tiktok (défaut) ou tiktok,youtube."""
    raw = os.environ.get("PLATFORMS", "tiktok")
    return {p.strip().lower() for p in raw.split(",") if p.strip()} & {"tiktok", "youtube"}


def _id_of(value):
    """Zernio renvoie parfois un identifiant seul, parfois l'objet complet ({"_id": …, "name": …})."""
    if isinstance(value, dict):
        return value.get("_id") or value.get("id")
    return value


class Zernio:
    def __init__(self, api_key: str | None = None):
        self.key = api_key or os.environ.get("ZERNIO_API_KEY", "")
        if not self.key:
            raise ZernioError("ZERNIO_API_KEY absent du fichier .env")
        self.session = requests.Session()
        self.session.headers["Authorization"] = f"Bearer {self.key}"

    def _call(self, method, path, **kw):
        """Appel API avec relances sur les erreurs temporaires (429, 5xx, « at capacity »)."""
        for attempt in range(len(RETRY_WAITS) + 1):
            r = self.session.request(method, f"{API_URL}{path}", timeout=60, **kw)
            temporary = r.status_code == 429 or r.status_code >= 500 or "capacity" in r.text.lower()
            if r.ok and "capacity" not in r.text.lower():
                return r.json() if r.content else {}
            if temporary and attempt < len(RETRY_WAITS):
                wait = RETRY_WAITS[attempt]
                print(f"    … Zernio occupé ({r.status_code}), nouvel essai dans {wait} s")
                time.sleep(wait)
                continue
            raise ZernioError(f"Zernio {r.status_code} sur {path} : {r.text[:300]}")
        raise ZernioError(f"Zernio : échec répété sur {path}")

    # ---------------------------------------------------------------- comptes
    def accounts(self) -> dict[str, dict]:
        """Comptes connectés pour les plateformes de PLATFORMS (IDs forçables via le .env)."""
        data = self._call("GET", "/accounts")
        wanted = wanted_platforms()
        found = {}
        for acc in data.get("accounts", []):
            if acc.get("isActive", True) and acc.get("platform") in wanted:
                found.setdefault(acc["platform"], {**acc, "_id": _id_of(acc.get("_id"))})
        for platform in wanted:
            forced = os.environ.get(f"ZERNIO_{platform.upper()}_ACCOUNT_ID")
            if forced:
                match = [a for a in data.get("accounts", []) if a.get("_id") == forced]
                found[platform] = match[0] if match else {"_id": forced, "platform": platform}
        return found

    # ---------------------------------------------------------------- médias
    def upload(self, path: Path) -> str:
        """Envoie la vidéo (URL présignée) et renvoie son URL publique."""
        info = self._call("POST", "/media/presign",
                          json={"filename": path.name, "contentType": "video/mp4"})
        with open(path, "rb") as f:
            r = requests.put(info["uploadUrl"], data=f, headers={"Content-Type": "video/mp4"},
                             timeout=600)
        if not r.ok:
            raise ZernioError(f"envoi de {path.name} refusé ({r.status_code}) : {r.text[:200]}")
        return info["publicUrl"]

    # ---------------------------------------------------------------- posts
    def schedule(self, entry: dict, video_url: str, when: dt.datetime | None, accounts: dict) -> dict:
        platforms = []
        if "tiktok" in accounts:
            platforms.append({"platform": "tiktok", "accountId": accounts["tiktok"]["_id"]})
        if "youtube" in accounts:
            platforms.append({
                "platform": "youtube",
                "accountId": accounts["youtube"]["_id"],
                "customContent": entry["youtube_description"],
                "platformSpecificData": {
                    "title": entry["youtube_title"],
                    "visibility": "public",
                    "categoryId": "17",          # catégorie YouTube « Sports »
                    "madeForKids": False,
                },
            })
        if not platforms:
            raise ZernioError("aucun compte TikTok ou YouTube connecté sur Zernio")
        body = {
            "content": entry["tiktok_description"],
            "mediaItems": [{"type": "video", "url": video_url}],
            "platforms": platforms,
            "tags": entry["youtube_tags"],
            "timezone": "Europe/Paris",
            "tiktokSettings": {
                "privacy_level": "PUBLIC_TO_EVERYONE",
                "allow_comment": True,
                "allow_duet": True,
                "allow_stitch": True,
                "commercial_content_type": "none",
                "content_preview_confirmed": True,
                "express_consent_given": True,
                "media_type": "video",
                "video_made_with_ai": False,
            },
        }
        profile = next((_id_of(a.get("profileId")) for a in accounts.values() if a.get("profileId")), None)
        if profile:
            body["profileId"] = profile
        if when is None:
            body["publishNow"] = True
        else:
            body["scheduledFor"] = when.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        return self._call("POST", "/posts", json=body)


# -------------------------------------------------------------------- orchestration
def publish_time(kickoff: dt.datetime, now: dt.datetime | None = None) -> dt.datetime | None | str:
    """Heure de publication : X h avant le match, le jour du match (pas avant 8 h).
    None = publier tout de suite ; "skip" = trop tard (match commencé ou imminent)."""
    hours = float(os.environ.get("PUBLISH_HOURS_BEFORE", 4))
    now = now or dt.datetime.now(PARIS)
    kickoff = kickoff.astimezone(PARIS)
    when = kickoff - dt.timedelta(hours=hours)
    morning = kickoff.replace(hour=8, minute=0, second=0, microsecond=0)
    when = max(when, morning)                       # toujours le jour même du match
    if kickoff - now < dt.timedelta(minutes=30):
        return "skip"
    if when <= now + dt.timedelta(minutes=5):
        return None
    return when


def publish_day(day_dir: Path, client: Zernio | None, accounts: dict, dry_run=False) -> int:
    manifest_path = day_dir / "manifest.json"
    if not manifest_path.exists():
        return 0
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    done = 0
    for entry in manifest:
        label = f"{entry['home']} vs {entry['away']}"
        if entry.get("published"):
            print(f"  = {label} : déjà programmé ({entry['published'].get('scheduled_for') or 'publié'})")
            continue
        when = publish_time(dt.datetime.fromisoformat(entry["kickoff"]))
        if when == "skip":
            print(f"  - {label} : match commencé ou imminent, ignoré")
            continue
        when_txt = "maintenant" if when is None else f"{when:%d/%m %H:%M}"
        if dry_run:
            print(f"  ~ {label} : serait programmé {when_txt}\n"
                  f"      YouTube : {entry['youtube_title']}\n"
                  f"      TikTok  : {entry['tiktok_description'].splitlines()[0]}")
            continue
        try:
            print(f"  ↑ {label} : envoi de la vidéo…")
            url = client.upload(day_dir / entry["video"])
            res = client.schedule(entry, url, when, accounts)
        except ZernioError as exc:
            print(f"  ✗ {label} : {exc}")
            continue
        post = res.get("post", res)
        entry["published"] = {
            "post_id": post.get("_id") or post.get("id"),
            "scheduled_for": None if when is None else when.isoformat(),
            "platforms": sorted(accounts),
            "at": dt.datetime.now(PARIS).isoformat(timespec="seconds"),
        }
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"  ✓ {label} : programmé {when_txt} sur {', '.join(sorted(accounts))}")
        done += 1
    return done


def publish_range(out: Path, start: dt.date, days: int, dry_run=False) -> int:
    client = None if dry_run else Zernio()
    accounts = {} if dry_run else client.accounts()
    if not dry_run:
        missing = wanted_platforms() - set(accounts)
        if missing:
            print(f"  ! Compte(s) non connecté(s) sur Zernio : {', '.join(sorted(missing))}")
    total = 0
    for i in range(days):
        day = start + dt.timedelta(days=i)
        day_dir = out / day.isoformat()
        if day_dir.exists():
            print(f"\n📅 {day:%d/%m}")
            total += publish_day(day_dir, client, accounts, dry_run)
    return total


def main():
    from main import load_dotenv
    load_dotenv()
    ap = argparse.ArgumentParser(description="Programme les vidéos déjà générées sur Zernio")
    ap.add_argument("--date", type=dt.date.fromisoformat, default=dt.date.today())
    ap.add_argument("--days", type=int, default=1)
    ap.add_argument("--out", default="output")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    n = publish_range(Path(args.out), args.date, args.days, args.dry_run)
    print(f"\n{n} vidéo(s) programmée(s).")


if __name__ == "__main__":
    main()
