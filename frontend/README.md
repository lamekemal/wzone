# Tableau de bord WiFi Zone

Interface web responsive de suivi des ventes et de l’utilisation WiFi Zone. Elle affiche le résumé du mois sélectionné, le chiffre d’affaires, les tickets vendus, le panier moyen, les recettes journalières, les durées réellement utilisées, les durées maximales vendues et les volumes download/upload. Les montants sont affichés en francs CFA (FCFA).

## Utilisation

Le frontend est composé de fichiers statiques sans outil de compilation ni dépendance JavaScript. Nginx sert les fichiers sur le port `80` ; l’API FastAPI reste sur le port `8000`. La configuration [nginx.conf](./nginx.conf) relaie les requêtes `/api/` vers l’API, ce qui évite la configuration CORS dans le navigateur.

Depuis la racine du projet, configurez l’API :

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r Api/requirements.txt
cp Api/.env.exemple Api/.env
```

Renseignez la connexion PostgreSQL dans `Api/.env`, puis démarrez l’API :

```bash
uvicorn Api.main:app --host 0.0.0.0 --port 8000
```

Le sélecteur du tableau de bord permet de consulter les mois précédents ; le mois précédent est automatiquement utilisé comme comparaison.

## Publication sur le port 80

Sur Debian ou Ubuntu, installez et démarrez Nginx :

```bash
sudo apt update
sudo apt install nginx
sudo mkdir -p /var/www/wzone/frontend
sudo cp -r frontend/. /var/www/wzone/frontend/
sudo cp frontend/nginx.conf /etc/nginx/sites-available/wzone
sudo ln -s /etc/nginx/sites-available/wzone /etc/nginx/sites-enabled/wzone
sudo nginx -t
sudo systemctl enable --now nginx
sudo systemctl reload nginx
```

Si le site Nginx `default` existe déjà, désactivez-le (souvent `sudo unlink /etc/nginx/sites-enabled/default`) avant le test de configuration pour éviter un conflit sur le port `80`. Ouvrez ensuite `http://<IP_DU_SERVEUR>`. Le script MikroTik continue d’envoyer les tickets directement à `http://<IP_DU_SERVEUR>:8000/api/sync-tickets` ; le port du frontend et celui de l’API sont indépendants. La documentation de l’API reste disponible sur `http://<IP_DU_SERVEUR>:8000/docs`.

Pour que l’API redémarre automatiquement après un redémarrage du serveur, lancez-la sous un gestionnaire de services (par exemple `systemd`) avec la commande Uvicorn indiquée plus haut.

## Source des données

Le navigateur appelle les routes `/api/stats/mois` et `/api/stats/jours` via le reverse proxy Nginx. Aucune donnée de démonstration n’est affichée : une erreur de connexion ou de chargement est signalée dans l’interface. Les jours écoulés représentent le temps calendaire du mois sélectionné ; un mois historique est considéré entièrement écoulé.

Les compteurs reçus de MikroTik sont cumulés par ticket. L’API calcule les écarts entre synchronisations et les stocke par jour ; le premier relevé sert de base et n’est pas compté comme une nouvelle consommation. Le temps « vendu » est rattaché à la date de vente, alors que le temps utilisé et les données transférées sont rattachés au jour d’utilisation. Un ticket acheté un mois précédent peut donc contribuer à l’utilisation du mois courant. Le volume reçu en Mo est affiché en Go (1024 Mo = 1 Go).
