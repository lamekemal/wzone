# API WiFi Zone

Cette API FastAPI reçoit les tickets synchronisés depuis MikroTik, les enregistre dans PostgreSQL et fournit les statistiques utilisées par le tableau de bord. Elle écoute sur le port `8000`. Nginx sert le frontend sur le port `80` et relaie les appels `/api/` vers cette API.

## Prérequis

- Python 3.10 ou plus récent
- PostgreSQL accessible depuis le serveur
- Un routeur MikroTik configuré pour appeler `/api/sync-tickets`

## Installation et démarrage

Depuis la racine du projet :

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r Api/requirements.txt
cp Api/.env.exemple Api/.env
```

Modifiez `Api/.env` avec les paramètres de connexion à PostgreSQL. Pour un lancement au premier plan (le terminal reste attaché au serveur) :

```bash
uvicorn Api.main:app --host 0.0.0.0 --port 8000
```

Pour le laisser tourner en arrière-plan après avoir fermé le terminal :

```bash
nohup .venv/bin/uvicorn Api.main:app --host 0.0.0.0 --port 8000 \
  > /tmp/wzone-api.log 2>&1 < /dev/null &
echo $! > /tmp/wzone-api.pid
```

Vérifiez le démarrage avec `curl http://127.0.0.1:8000/docs` et consultez les logs avec `tail -f /tmp/wzone-api.log`. Pour arrêter ce processus, exécutez `kill "$(cat /tmp/wzone-api.pid)"`. Pour un redémarrage automatique après reboot ou en cas d’erreur, configurez plutôt une unité `systemd`.

La table `tickets_vendus` et l’index de date sont créés automatiquement au démarrage. L’API ne démarre pas si la base de données est inaccessible.

## Configuration MikroTik

Le script `mikrotik-scripts` envoie les tickets vers `http://10.0.50.90:8000/api/sync-tickets`. Remplacez cette adresse par l’adresse IP du serveur API accessible depuis le routeur, puis planifiez le script selon votre fréquence de synchronisation.

Les tickets sont identifiés par le couple `(code, date_creation)`. Une synchronisation répétée ne crée donc pas de doublon ; elle actualise l’uptime et l’heure de synchronisation.

## Routes

| Méthode | Route | Description |
| --- | --- | --- |
| `POST` | `/api/sync-tickets` | Synchronise une liste de tickets MikroTik. |
| `GET` | `/api/stats/mois?mois=YYYY-MM` | Retourne les recettes, le nombre de tickets et les ventes regroupées par forfait. |
| `GET` | `/api/stats/jours?mois=YYYY-MM` | Retourne le nombre de tickets et les recettes pour chaque jour de vente du mois. |
Exemple de ticket à synchroniser :

```json
{
  "code": "ticket-123",
  "forfait": "Forfait-100f-12H",
  "prix": 100,
  "date_creation": "2026-12-07",
  "commentaire": "07.12.26-9.11",
  "uptime": "1h20m"
}
```

Les prix et montants sont exprimés en francs CFA (FCFA). Les routes de statistiques attendent le paramètre `mois` au format `YYYY-MM`.

## Notes de déploiement

- Gardez `.env` privé et n’exposez pas le port PostgreSQL au réseau public.
- Autorisez l’accès au port `80` pour les utilisateurs du tableau de bord et au port `8000` depuis le MikroTik. Le port `8000` peut être limité au réseau du routeur ; Nginx communique avec l’API via `127.0.0.1`.
- La documentation interactive FastAPI est disponible à `/docs`.
