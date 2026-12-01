# tiktok-prono

Génère automatiquement des vidéos de mini-jeux pour les matchs les plus suivis des
5 grands championnats (Ligue 1, Premier League, La Liga, Serie A, Bundesliga)
et de la Ligue des champions,
puis les programme sur TikTok (par défaut ; YouTube possible via `PLATFORMS`),
chacune le jour de son match.

Pour chaque match, deux équipes s'affrontent dans un mini-jeu physique (course de
billes, évasion d'anneaux, guerre de territoire, combat de balles armées). Le
vainqueur est tiré selon la forme des équipes, puis la simulation est choisie pour
que la physique produise ce résultat.

## Installation (macOS)

```bash
brew install ffmpeg
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # puis renseigner les clés
```

- Token football-data.org (gratuit) : https://www.football-data.org/
- Clé Zernio (gratuit jusqu'à 2 comptes) : https://zernio.com — connecter le compte
  TikTok et la chaîne YouTube dans le tableau de bord, puis créer une clé API.

## Utilisation

```bash
python main.py --days 7 --publish --dry-run    # aperçu : matchs choisis + horaires, rien n'est publié
python main.py --days 7 --publish              # génère et programme la semaine
python main.py --days 7                        # génère seulement
python -m prono.publish --days 7               # programme des vidéos déjà générées
python main.py --demo                          # matchs fictifs, sans API
python test_pipeline.py                        # test complet, étape par étape
```

## Match saisi à la main

Pour un match hors des compétitions suivies (amical, Ligue des nations…) :

```bash
python main.py --home France --away Brazil --date 2026-12-05 --time 21:00 \
               --winner France --competition "International Friendly" \
               --home-code FRA --away-code BRA --publish
```

`--winner` impose le vainqueur (sans lui : 50/50). `--home-code` / `--away-code`
sont facultatifs (sinon les 3 premières lettres). `--game` choisit le mini-jeu.

## Choix des matchs

Les volumes de paris ne sont pas publics : chaque match reçoit un **score
d'intérêt** (`prono/interest.py`) basé sur la popularité des clubs, les derbys et
classiques, le classement (chocs du haut de tableau) et un bonus pour les
soirées de Ligue des champions. Les `MATCHES_PER_DAY`
(2 par défaut) meilleurs matchs de chaque jour sont retenus.

## Publication

- Chaque vidéo est programmée `PUBLISH_HOURS_BEFORE` heures avant le coup d'envoi
  (4 h par défaut, jamais avant 8 h le jour du match). Zernio publie à l'heure dite :
  l'ordinateur peut être éteint.
- Titres, descriptions et hashtags sont générés en anglais (`prono/captions.py`).
- `output/<date>/manifest.json` garde l'identifiant de chaque post : relancer la
  commande ne publie jamais deux fois la même vidéo.

## Son

Chaque vidéo a une bande-son générée par le code (`prono/audio.py`) : musique de
fond (tempo et accords variés d'une vidéo à l'autre) et bruitages synchronisés
(rebonds en notes de musique, coups, clashs, captures, anneaux brisés, compte à
rebours, fanfare). Aucun fichier externe, donc aucun souci de droits. Le volume
est normalisé à -14 LUFS.

## Règles des plateformes

TikTok supprime les contenus assimilés aux jeux d'argent. Les vidéos et les
textes ne doivent donc contenir **aucun vocabulaire de paris** (pronostic,
prediction, tips, cotes, bet…) : ce sont des mini-jeux de divertissement.
Garder cette règle en modifiant `prono/hud.py` ou `prono/captions.py`.

## Police

Pour un rendu plus « TikTok », déposer une police `.ttf` grasse dans
`assets/fonts/` (par exemple Montserrat Black sur Google Fonts).

## Automatisation GitHub

`.github/workflows/daily.yml` peut générer et programmer depuis GitHub Actions
(secrets `FOOTBALL_DATA_TOKEN` et `ZERNIO_API_KEY`). Le lancement quotidien est
désactivé par défaut pour éviter les doublons avec la commande locale.
