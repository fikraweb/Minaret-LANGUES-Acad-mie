# Minaret Class · Contrôle avant publication

Exécuter sur une copie de travail jetable sous Linux, avec un compte non privilégié.
Utiliser Python 3.12, Node 22 ou ultérieur, Chromium sur le PATH et PostgreSQL
15 ou ultérieur disposant de pg_ctl et initdb de la même version. Prévoir Pango,
les polices arabes et pdftotext pour vérifier aussi le contenu du PDF.
Ne fournir aucun secret ni accès de production. Installer les dépendances dans
un environnement virtuel puis lancer le contrôle depuis la racine.

```sh
python -m pip install -r requirements-dev.txt
npm ci
bash scripts/qa.sh
```

Un code de sortie non nul bloque la publication. Le script ne publie rien et
ne planifie pas de tâche. Il construit les fichiers locaux, teste le Worker
dans Miniflare, vérifie les migrations, exécute la suite Django sur SQLite et
sur PostgreSQL, puis les scénarios Chromium sur des serveurs locaux.
Le runner PostgreSQL choisit un port local, un mot de passe aléatoire et deux
répertoires temporaires. Il ne reçoit ni DSN ni chemin de sauvegarde externe.
Les modules Chromium ont des bases de test séparées. Les fenêtres 360 et
390 pixels simulent des tailles de téléphone, sans tester Safari ou un appareil
physique. Les médias tiers sont remplacés dans le test de défilement.

## Lecture des résultats

- school.test_resilience vérifie 100 formulaires valides pour 120 élèves,
  10 répétitions, 14 formulaires invalides et 8 envois concurrents sur PostgreSQL.
  Pour les 50 essais programmés, la file finale contient 70 nouveaux, 10 en
  attente et 30 admis avec 20 responsables distincts. Les 10 refus laissent
  les fratries intactes. La simulation utilise des adresses de documentation.
- browser.cohort complète ce test par 15 formulaires pour 20 élèves depuis le
  navigateur. Le PDF exporté après filtrage doit contenir les 12 admis et
  exclure les 8 autres. Il s'agit d'une autre base et d'un scénario distinct.
- Le transport est simulé. Un succès du fournisseur ne garantit pas la remise
  effective en boîte de réception. Ne pas utiliser de boîte réelle sans accord
  explicite. La clé de réessai doit rester stable pour la même réservation.
- Un échec d'un test n'autorise aucune action sur les données réelles.
  Ne pas joindre de données personnelles ou de secrets aux rapports de CI.

## Reprise et observation

L'exercice local copie un cluster fictif arrêté proprement au schéma 0020,
redémarre la copie, applique les migrations restantes et vérifie la fratrie,
l'admission et le verrou des essais terminés. Il ne valide ni la rétention
actuelle de Neon ni la restauration à un instant donné en production.

Avant toute publication autorisée, vérifier auprès du propriétaire la branche
Neon, le créneau de restauration et un point de reprise privé. Tester la reprise
sur une branche sans application connectée et sans envoi. Comparer les
agrégats, le registre de migrations et les protections SQL. Documenter la
durée de restauration et la perte maximale de données admissibles.

Le dépôt ne configure pas de sonde périodique de disponibilité ni d'alarme
d'erreurs vérifiable. Vérifier séparément les réglages Cloudflare existants.
Après publication autorisée, examiner les taux de 5xx, les erreurs de démarrage
et les délais du Worker. Contrôler en lecture seule les trois accueils, leur
canonical, robots.txt, sitemap.xml et la redirection de l'administration
anonyme. Examiner les compteurs d'échecs de notification sans journaliser
les destinataires, le contenu des messages ou les formulaires.

## Publication et retour arrière

1. Vérifier le dernier main, réconcilier les évolutions et rejouer le contrôle
   sur l'arbre exact à publier. Enregistrer le commit et la version Worker et
   conteneur précédents. Ne jamais forcer la mise à jour de main.
2. Aucun changement de schéma dans ce correctif. Le démarrage du conteneur
   exécute les migrations en attente. Vérifier leur absence avant déploiement.
3. Si la disponibilité, les inscriptions ou les notifications régressent,
   rétablir la version applicative compatible précédente ou annuler le seul
   commit correctif et reconstruire. Vérifier à nouveau le service. Ne pas
   restaurer la base par-dessus les écritures récentes, ni rejouer les envois.
