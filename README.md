# SmartAgri Monitor

Plateforme **distribuée** de supervision de données IoT pour l'agriculture intelligente.
Des capteurs **simulés** (température, humidité de l'air, humidité du sol) alimentent plusieurs
parcelles ; le système collecte les mesures, détecte les anomalies, génère des alertes et affiche
le tout dans un tableau de bord web.

Projet du module **Systèmes Répartis et Distribués** — Master d'Excellence Ingénierie Logicielle,
Faculté des Sciences d'Agadir, 2026 (Projet 3 : plateforme de supervision de données IoT).

## Fonctionnalités

- Collecte et stockage des mesures via une API REST validée (valeurs impossibles rejetées).
- Détection d'anomalies par seuils configurables (globaux ou par parcelle), avec sévérité `WARNING` / `CRITICAL`.
- Alertes idempotentes (une seule alerte par mesure), consultables, filtrables et résolubles.
- Tableau de bord React : état des services, valeurs courantes par parcelle, graphes d'évolution,
  gestion des alertes et des seuils, état interne du service d'analyse.
- **Tolérance aux pannes** : chaque service peut s'arrêter sans perte de données (voir plus bas).
- Déploiement reproductible avec une seule commande (`docker compose up -d --build`).

## Architecture

```
 Sensor Simulator ──POST /measurements──► Data Collection Service ──► PostgreSQL (collection_db)
                                                  ▲
                                                  │ GET /measurements?since_id=N
                                          Analysis Service ──► PostgreSQL (analysis_db)
                                                  │ POST /alerts
                                                  ▼
                                            Alert Service ──► PostgreSQL (alert_db)

 Dashboard React (nginx, port 3000) ──► Data Collection / Analysis / Alert (REST, depuis le navigateur)
```

| Service | Rôle | Technologies | Port hôte | Base de données |
|---|---|---|---|---|
| `sensor-simulator` | Génère 9 capteurs simulés (3 par parcelle), 1 cycle toutes les 5 s, ~5 % d'anomalies injectées | Python (bibliothèque standard) | - | - |
| `data-collection` | Reçoit, valide et stocke les mesures ; expose mesures, statistiques, parcelles, capteurs | FastAPI, SQLAlchemy | 8001 | `collection_db` |
| `analysis` | Lit les nouvelles mesures, les compare aux seuils, envoie les anomalies ; gère les seuils | FastAPI, httpx | 8002 | `analysis_db` |
| `alert-service` | Crée, liste et résout les alertes | FastAPI, SQLAlchemy | 8003 | `alert_db` |
| `frontend` | Tableau de bord web | React, Vite, Tailwind CSS, Recharts, nginx | 3000 | - |
| `postgres` | Une instance PostgreSQL, **trois bases séparées** | PostgreSQL 16 | 5433 | - |

### Choix de conception

- **Services indépendants** : un conteneur par service, une base logique par service, aucune clé étrangère
  entre bases (les alertes ne gardent que des identifiants).
- **Communication REST/HTTP** (pas de RPC classique) : Analysis lit les mesures **via l'API** de Data Collection,
  jamais directement dans sa base.
- **Reprise après panne par curseur** : Analysis mémorise `last_measurement_id` ; le curseur n'avance qu'**après**
  l'envoi réussi de l'alerte, donc rien n'est perdu et les mesures manquées sont rattrapées au redémarrage.
- **Idempotence** : `alerts.measurement_id` est `UNIQUE` ; un renvoi ne crée jamais de doublon.
- **Validation ≠ détection d'anomalie** : Data Collection rejette seulement l'impossible (humidité 150 %) ;
  une valeur possible mais anormale (48 °C) est acceptée et signalée par Analysis.

## Prérequis

- [Docker Desktop](https://www.docker.com/products/docker-desktop/) (Docker Compose v2 inclus), démarré.
- Git.
- Ports libres sur la machine : **3000, 8001, 8002, 8003, 5433**.
- Rien d'autre (ni Python, ni Node.js) : tout est construit dans les conteneurs.

## Installation et exécution

```powershell
# 1. Récupérer le projet
git clone https://github.com/hassnae950/SmartAgri-Monitor.git
cd SmartAgri-Monitor

# 2. Créer le fichier de configuration à partir du modèle
Copy-Item .env.example .env          # Linux / macOS : cp .env.example .env

# 3. Choisir un mot de passe PostgreSQL : ouvrir .env et remplacer "change_me"
#    (lettres et chiffres uniquement)

# 4. Construire et démarrer tous les services
docker compose up -d --build

# 5. Vérifier (environ 1 minute après le démarrage) : tous les services doivent être "healthy"
docker compose ps
```

La première construction télécharge les images de base et peut durer plusieurs minutes ; les suivantes
utilisent le cache. Le simulateur démarre automatiquement : le tableau de bord se remplit tout seul.

### Adresses

| Quoi | URL |
|---|---|
| **Tableau de bord** | http://localhost:3000 |
| Documentation Swagger - Data Collection | http://localhost:8001/docs |
| Documentation Swagger - Analysis | http://localhost:8002/docs |
| Documentation Swagger - Alert | http://localhost:8003/docs |

### Arrêt et remise à zéro

```powershell
docker compose down        # arrête les services, conserve les données
docker compose down -v     # arrête et SUPPRIME les données (base repartant de zéro au prochain démarrage)
```

> Si vous changez `POSTGRES_PASSWORD` après un premier démarrage, faites d'abord `docker compose down -v` :
> PostgreSQL ne prend en compte le mot de passe qu'à la création du volume.

## Utilisation du tableau de bord

| Onglet | Contenu |
|---|---|
| **Vue d'ensemble** | État des 3 services (UP/DOWN) et une carte par parcelle avec les dernières valeurs ; en rouge si hors seuils |
| **Mesures** | Graphe d'évolution par parcelle, type de capteur et fenêtre (5 min, 15 min, 1 h), avec les seuils et les anomalies |
| **Alertes** | Compteurs, filtres (statut, sévérité, parcelle), bouton « Résoudre » ; un badge rouge indique les alertes critiques ouvertes |
| **Configuration** | État interne d'Analysis (curseur, retard, dernière erreur) et gestion des seuils (modification, ajout par parcelle) |

## Scénarios de panne (démonstration)

**1. Panne de l'Alert Service** : Analysis continue de lire les mesures, mais son curseur reste bloqué avant
la première mesure dont l'alerte n'a pas pu être envoyée ; au retour du service, les alertes manquantes sont
créées, sans doublon.

```powershell
docker compose stop alert-service      # onglet Configuration : « Alert : DOWN », le « Retard » augmente
docker compose start alert-service     # le retard revient à 0, les alertes apparaissent (une seule fois)
```

**2. Panne du Data Collection Service** : le simulateur garde les mesures en mémoire (tampon de 1000 mesures)
et les renvoie dans l'ordre dès que le service revient ; le tableau de bord affiche un bandeau
« Données non rafraîchies » et conserve les dernières valeurs.

```powershell
docker compose stop data-collection
docker compose logs sensor-simulator --tail 20      # « (en attente : N mesures) »
docker compose start data-collection                # « Data Collection est de retour : tampon vide »
```

Injecter une mesure anormale à la main (température de 55 °C sur le capteur 1) :

```powershell
$ts = (Get-Date).ToUniversalTime().ToString("yyyy-MM-ddTHH:mm:ssZ")
$body = "{`"sensor_id`":1,`"value`":55,`"unit`":`"C`",`"timestamp`":`"$ts`"}"
Invoke-RestMethod -Method Post -Uri http://localhost:8001/measurements -ContentType "application/json" -Body $body
```

Résultats chiffrés des scénarios : [docs/resultats/scenarios-de-panne.md](docs/resultats/scenarios-de-panne.md).

## API (résumé)

**Data Collection** (`:8001`)

| Méthode | Endpoint | Rôle |
|---|---|---|
| GET | `/health` | État du service et de sa base (503 si la base est injoignable) |
| POST | `/measurements` | Enregistre une mesure (201 ; 404 capteur inconnu ; 422 valeur invalide) |
| GET | `/measurements` | Liste filtrable : `since_id`, `sensor_id`, `plot_id`, `since`, `limit`, `order` |
| GET | `/measurements/latest` | Dernière mesure de chaque capteur |
| GET | `/stats` | Min / max / moyenne / nombre par capteur (`plot_id`, `minutes`) |
| POST, GET, PUT, DELETE | `/plots`, `/plots/{id}` | Gestion des parcelles |
| POST, GET, DELETE | `/sensors`, `/sensors/{id}` | Gestion des capteurs |

Validation : température -50 à 80 (`C`), humidité de l'air 0 à 100 (`%`), humidité du sol 0 à 100 (`%`),
horodatage au plus 5 minutes dans le futur.

**Analysis** (`:8002`) : `GET /health`, `GET /status`, `GET /thresholds`, `POST /thresholds`, `PUT /thresholds/{id}`.

**Alert** (`:8003`) : `GET /health`, `POST /alerts` (201 créée, 200 si déjà connue), `GET /alerts`
(filtres `status`, `severity`, `plot_id`, `limit`, `offset`), `GET /alerts/summary`, `GET /alerts/{id}`,
`PATCH /alerts/{id}/resolve`.

La documentation interactive complète est disponible sur `/docs` de chaque service.

## Configuration (`.env`)

| Variable | Valeur par défaut | Rôle |
|---|---|---|
| `POSTGRES_USER` | `smartagri` | Utilisateur PostgreSQL (obligatoire) |
| `POSTGRES_PASSWORD` | - | Mot de passe PostgreSQL (obligatoire, lettres et chiffres) |
| `POSTGRES_PORT` | 5433 | Port hôte de PostgreSQL |
| `COLLECTION_PORT` / `ANALYSIS_PORT` / `ALERT_PORT` | 8001 / 8002 / 8003 | Ports hôte des services |
| `FRONTEND_PORT` | 3000 | Port du tableau de bord (doit rester 3000 : origine autorisée par le CORS) |
| `SIM_INTERVAL_SECONDS` | 5 | Intervalle entre deux cycles du simulateur |
| `SIM_ANOMALY_PROBABILITY` | 0.05 | Probabilité d'injecter une anomalie par mesure |

Seuils par défaut (modifiables dans le tableau de bord) : température 5-40 °C (`CRITICAL`),
humidité de l'air 30-90 % (`WARNING`), humidité du sol 20-80 % (`WARNING`).

## Structure du dépôt

```
SmartAgri-Monitor/
├── sensor-simulator/          simulateur de capteurs
├── data-collection-service/   collecte et stockage des mesures (FastAPI)
├── analysis-service/          détection d'anomalies et seuils (FastAPI)
├── alert-service/             gestion des alertes (FastAPI)
├── frontend/                  tableau de bord (React + Tailwind, servi par nginx)
├── database/init/             scripts SQL d'initialisation (3 bases, tables, données de départ)
├── tests/                     tests fonctionnels, d'intégration et de charge
├── docs/                      diagrammes, résultats des essais
├── docker-compose.yml         orchestration des 6 conteneurs
└── .env.example               modèle de configuration
```

## Tests et performance

### Tests

Le projet est testé à quatre niveaux (**214 tests**). Chaque niveau prouve quelque chose de différent :

| Niveau | Tests | Ce que ça prouve |
|---|---|---|
| Unitaires (3 services) | 158 (51 + 64 + 43) | La logique de chaque service, isolée de la base et du réseau |
| Fonctionnels | 46 | Le contrat d'API de chaque service, sur la vraie stack Docker |
| Intégration | 8 | La chaîne complète : mesure, Collection, Analysis, Alert |
| Panne (chaos) | 2 | La tolérance aux pannes : arrêt d'Alert, arrêt de Collection |

Prérequis : Docker Desktop démarré ; pour les niveaux 2 à 4, la stack lancée (`docker compose up -d`)
et un environnement Python avec `pip install -r tests\requirements-test.txt`.

    .\run-unit-tests.ps1                  (unitaires, exécutés dans Docker avec Python 3.12)
    .\run-integration-tests.ps1           (fonctionnels + intégration)
    .\run-integration-tests.ps1 -Chaos    (+ tests de panne : arrêtent de vrais conteneurs)

Les résultats sont sauvegardés dans `docs/resultats/` (`tests-unitaires.txt`,
`tests-fonctionnels-integration.txt`, `tests-chaos.txt`).

À savoir :

- Les tests fonctionnels et d'intégration sont en boîte noire : ils appellent les APIs par HTTP,
  sans importer le code des services.
- Les tests de panne sont exclus du `pytest` normal (marqueur `chaos`) ; ils redémarrent toujours
  le conteneur arrêté, même en cas d'échec.
- Les tests d'intégration supposent les seuils par défaut (voir la section Configuration), bornes incluses.
- Les alertes créées par les tests sont résolues automatiquement. Pour repartir d'une base vide :
  `docker compose down -v` puis `docker compose up -d`.

Les scénarios de panne manuels sont documentés dans `docs/resultats/scenarios-de-panne.md` ;
leur version automatisée correspond aux tests de panne ci-dessus.

### Test de charge

Le script `tests/load/loadtest.py` envoie des requêtes simultanées à Data Collection (1, 5, 10, 20 puis 50 clients,
30 s par palier) et mesure le débit, les latences p50 / p95 / p99, les erreurs et le retard d'Analysis.
Le simulateur doit être arrêté pendant la mesure (valeurs normales, aucune alerte déclenchée).

    docker compose stop sensor-simulator
    python tests\load\loadtest.py                      (écriture : POST /measurements)
    python tests\load\loadtest.py --endpoint latest    (lecture : GET /measurements/latest)
    python tests\load\plot_results.py                  (graphes 1 à 3)
    python tests\load\plot_comparison.py               (graphes avant / après)
    docker compose start sensor-simulator

Résultats principaux (0 erreur à tous les paliers) :

| Cible | Constat |
|---|---|
| `POST /measurements` | Le débit plafonne autour de 60 à 75 req/s dès 5 à 10 clients ; la latence augmente ensuite (saturation sans erreur). L'index `(sensor_id, id DESC)` n'a pas de coût mesurable. |
| `GET /measurements/latest` | La requête triait toute la table (212 à 262 ms pour ~76 000 mesures). Réécrite en « une dernière mesure par capteur » : 1,2 ms dans PostgreSQL, et de bout en bout le débit maximal passe de 34,5 à 98,1 req/s (x2,8), le p95 à 50 clients de 2734 à 1017 ms. |

Le goulot s'est déplacé de la base vers le service Python. Méthode, tableaux complets, graphes et limites de la mesure :
[docs/resultats/test-de-charge.md](docs/resultats/test-de-charge.md).

## Limites connues

- Le simulateur est mono-thread : pendant une panne de Data Collection, son rythme d'échantillonnage se dégrade
  (les données, elles, ne sont pas perdues) ; son tampon est en mémoire et limité à 1000 mesures.
- Une seule instance PostgreSQL héberge les trois bases (point de défaillance unique) ; trois instances
  seraient l'étape suivante pour une isolation complète.
- Analysis interroge Data Collection par polling (pas de messagerie asynchrone).
- Pas d'authentification (projet pédagogique) ; mots de passe de développement uniquement.
- Les seuils ne peuvent pas être supprimés depuis l'API (seulement modifiés ou ajoutés).

## Auteure

Hassnae — Master Ingénierie Logicielle, Faculté des Sciences d'Agadir, 2026.