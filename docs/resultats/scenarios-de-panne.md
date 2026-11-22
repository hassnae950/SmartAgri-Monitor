# Resultats des scenarios de panne

## Scenario 1 - arret de l'Alert Service (20/11/2026)

Protocole : `docker compose stop alert-service`, injection d'une mesure anormale
(capteur 1, 55 C), puis `docker compose start alert-service`.

| Etape | Observation |
|---|---|
| Pendant la panne | Analysis detecte `alert_up: False` (`Alert Service indisponible (ConnectError)`) |
| Collection pendant la panne | Continue de stocker : dernier id 5184 -> 5293 |
| Curseur d'Analysis | Bloque a 5256, juste avant la mesure anormale (id 5257, 55 C) |
| Apres le retour | Analysis rattrape depuis son curseur et cree l'alerte id 256 (measurement_id 5257, CRITICAL) |
| Idempotence | `count(*) = count(DISTINCT measurement_id) = 263` : aucun doublon |

Conclusion : isolation de la panne, aucune perte, reprise automatique par curseur,
idempotence grace a la contrainte UNIQUE sur `alerts.measurement_id`.

## Scenario 2 - arret du Data Collection Service (22/11/2026)

Protocole : `docker compose stop data-collection`, attente 60 s, puis
`docker compose start data-collection`, attente 35 s. Le simulateur tourne en conteneur
(9 capteurs, un cycle toutes les 5 s, tampon `BUFFER_MAX = 1000`, `HTTP_TIMEOUT = 3 s`).

| Mesure | Avant | Apres |
|---|---|---|
| Nombre de mesures (`total`) | 15 882 | 15 999 |
| Dernier id | 15 882 | 15 999 |
| Taille du tampon (pic) | 0 | 72 mesures (8 cycles x 9 capteurs) |
| Message du simulateur | - | "Data Collection est de retour : tampon vide" |
| Plus grand ecart entre 2 mesures du capteur 1 | 5 s (nominal) | 29,3 s |

Interpretation :
- Aucune perte : +117 mesures = 13 cycles x 9 capteurs, aucun trou dans les ids,
  tampon entierement vide au retour du service.
- Le rythme d'echantillonnage est degrade : le simulateur est mono-thread. Pendant la
  panne, chaque tentative d'envoi bloque jusqu'a 3 s (cycle ~8 s au lieu de 5 s) ; au
  retour, le renvoi sequentiel des 72 mesures retarde le cycle suivant (~24 s).
- Limites : au-dela de ~9 minutes de panne (1000 mesures a 1,8 mesure/s), les plus
  anciennes mesures du tampon seraient perdues (`deque(maxlen=1000)`) ; le tampon est
  en memoire, donc perdu si le simulateur redemarre.
- Amelioration possible : separer l'echantillonnage (thread/horloge fixe) de l'envoi
  (thread qui vide le tampon), ou envoyer par lots.