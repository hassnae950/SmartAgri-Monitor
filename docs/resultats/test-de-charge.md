# Test de charge : Data Collection

Ce document présente la méthode, les résultats et l'interprétation des tests de charge menés sur le service Data Collection (Phase 12).

## 1. Méthode

| Élément | Valeur |
|---|---|
| Outil | `tests/load/loadtest.py` (clients simultanés = threads Python, client `httpx`) |
| Paliers | 1, 5, 10, 20 et 50 clients simultanés |
| Durée | 30 s par palier, pause de 10 s entre deux paliers |
| Cibles | `POST /measurements` (écriture) et `GET /measurements/latest` (lecture) |
| Conditions | simulateur arrêté, valeurs normales (aucune alerte), environ 76 000 mesures déjà en base |
| Machine | PC Windows 11, Docker Desktop, générateur de charge sur la même machine |
| Mesures | débit (req/s), latences p50 / p95 / p99, erreurs, retard d'Analysis |

Commandes : `python tests\load\loadtest.py --endpoint post` puis `--endpoint latest` ; graphes avec `plot_results.py` et `plot_comparison.py`.

## 2. Écriture : POST /measurements

Résultats avant et après l'ajout de l'index `(sensor_id, id DESC)` (0 erreur à tous les paliers) :

| Clients | Débit avant → après (req/s) | p95 avant → après (ms) |
|---|---|---|
| 1 | 14,7 → 14,1 | 92 → 90 |
| 5 | 55,8 → 65,3 | 144 → 128 |
| 10 | 59,8 → 64,8 | 252 → 277 |
| 20 | 65,2 → 73,7 | 436 → 436 |
| 50 | 53,6 → 73,5 | 1638 → 1123 |

Les écarts vont dans les deux sens : c'est du bruit de mesure. Conclusion : l'index n'a pas de coût mesurable sur l'écriture. Le débit plafonne autour de 60 à 75 req/s dès 5 à 10 clients, et la latence augmente avec le nombre de clients : le service est saturé, mais il ne produit aucune erreur.

![POST avant / après index](graphes/5_post_avant_apres_index.png)

## 3. Lecture : GET /measurements/latest

**Problème.** La requête utilisait `DISTINCT ON (sensor_id)` sur toute la table : lecture séquentielle de ~76 000 lignes puis tri sur disque, pour n'en garder que 9 (une par capteur). Mesure `EXPLAIN ANALYZE` : 212 à 262 ms par appel, et ce coût croît avec la taille de la table.

**Correction.** Pour chaque capteur, on cherche sa dernière mesure avec `ORDER BY id DESC LIMIT 1` (sous-requête corrélée). Le coût ne dépend plus du nombre de mesures : 1,18 ms dans PostgreSQL. Un index `(sensor_id, id DESC)` a aussi été ajouté au schéma d'initialisation. Lors du test, PostgreSQL a surtout utilisé la clé primaire à l'envers : le gain vient de la forme de la requête, l'index est une assurance si un capteur reste silencieux longtemps.

| Clients | Débit avant → après (req/s) | p95 avant → après (ms) |
|---|---|---|
| 1 | 6,8 → 17,8 | 233 → 84 |
| 5 | 32,9 → 73,8 | 203 → 129 |
| 10 | 34,5 → 83,2 | 515 → 185 |
| 20 | 31,0 → 98,1 | 1086 → 302 |
| 50 | 28,1 → 88,2 | 2734 → 1017 |

Le débit maximal passe de 34,5 à 98,1 req/s (×2,8) et le p95 est divisé par 1,6 à 3,6. Aucune erreur.

![latest avant / après](graphes/4_latest_avant_apres.png)

## 4. Interprétation

- **Le goulot s'est déplacé.** Dans PostgreSQL le gain est d'environ ×200 (212 ms → 1,2 ms), mais de bout en bout il n'est que d'environ ×3 : il reste le coût de FastAPI, de la conversion JSON, de Docker Desktop et du générateur de charge.
- **Saturation.** Au-delà de 10 clients, le débit ne monte plus et la latence augmente : les requêtes font la queue (loi de Little : latence ≈ clients ÷ débit). Hypothèse à vérifier : un seul processus uvicorn par service. Pistes : plusieurs workers, plusieurs instances derrière un répartiteur de charge.
- **Retard d'Analysis.** Pendant l'écriture intensive, le retard maximal reste borné (environ 290 à 390 mesures dès 5 clients) et ne croît pas avec le nombre de clients (graphe 3).
- **Isolation.** Aucune erreur sous charge : le système ralentit sans casser.

## 5. Limites de la mesure

- Générateur de charge et services sur la même machine (CPU partagé) ; threads Python limités par le GIL.
- Windows + Docker Desktop : performances différentes d'un serveur Linux.
- Un seul passage de 30 s par palier : deux exécutions du même test ont donné des écarts d'environ 10 %. Seuls les gros écarts (comme le ×2,8 sur `/latest`) sont significatifs.
- La base grossit pendant les tests, et l'horodatage a une précision d'une seconde.
- Le fichier `charge-latest.csv` est un premier passage, moins contrôlé ; les références « avant » et « après » sont `charge-latest-avant.csv` et `charge-latest-apres.csv`.