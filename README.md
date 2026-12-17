# Minaret LANGUES | Académie

**Déploiement Cloudflare** — [Guide Workers, Containers et R2](CLOUDFLARE.md).
Site trilingue et gestion des inscriptions. Le français est la langue de travail de l’administration. Les familles choisissent entre arabe, français et anglais. La racine utilise la langue par défaut de l’académie, initialement l’arabe.

## Installation locale

Utiliser Python 3.12, Node 24 et npm 11. Depuis la racine du dépôt, sous Linux ou macOS, exécuter les commandes suivantes.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
npm ci
npm run build
export DEV=1
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver 127.0.0.1:8000
```

Le mot de passe se saisit à l’invite. Aucun compte prédéfini. Ouvrir le serveur local sur le port 8000, puis /admin/ pour la gestion. Après une modification de frontend/form.tsx, relancer npm run build. Le JavaScript compilé est ignoré par Git. Conserver DEV=1 pour le développement local uniquement. SQLite crée db.sqlite3 sauf si PGDATABASE est défini. Utiliser des données fictives en développement.

### Vérifications

```bash
npm run build
python manage.py check
python manage.py makemigrations --check
python manage.py test school
python manage.py test browser.check
```

Le dernier test exige Chromium dans le PATH ou le navigateur installé avec python -m playwright install chromium. Sur PostgreSQL, utiliser une instance de test distincte et un rôle pouvant y créer une base temporaire. Les tests neutralisent les clés de livraison. Le scénario navigateur parcourt les pages, la FAQ, le formulaire de contact et les cinq étapes avec deux élèves et deux programmes, puis la connexion et la recherche administratives. Les largeurs testées sont 390, 768 et 1440 pixels dans Chromium. Prévoir aussi une recette Safari iOS et Android sur appareils réels.

## Architecture

- academy/settings.py et urls.py configurent Django 5.2, les sessions, les protections, les routes et WhiteNoise.
- templates/ et assets/ servent le site rendu sur le serveur, les polices locales, les icônes Lucide, le logo JPEG fourni et le visuel d’accueil généré. Aucun profil enseignant prérempli.
- frontend/form.tsx contient le parcours React et TypeScript. Les champs restent en mémoire du navigateur jusqu’au POST JSON sur /{lang}/apply/. Un jeton UUID unique protège la soumission. Le serveur recalcule les contrôles, enregistre le dossier et la notification interne dans une transaction, puis tente les envois externes.
- school/views.py traite les routes publiques, le contact et la limitation des demandes. school/registration.py et identity.py gèrent les profils et leurs correspondances. school/delivery.py gère les intégrations serveur. school/admin.py et templates/admin/ fournissent l’interface Django Unfold.
- /ar/, /fr/ et /en/ acceptent les chemins about/, programs/, programs/{id}/, team/, faq/, contact/, register/ et privacy/. Le changement de langue conserve le chemin. Terminer une inscription avant de changer de langue, car le changement recharge la page.
- Aucun paiement, tarif ou compte élève public. Les liens de contact ouvrent directement les réseaux configurés. Les anciens messages restent dans l’administration.

## Schéma et migrations

Voir school/models.py et school/migrations/. La migration 0001 crée les tables et index, 0002 installe les textes initiaux, les quatre programmes, les niveaux, les onze FAQ, les paramètres et les déclencheurs de protection des essais. La migration 0003 ajoute l’adresse privée des enseignants. Pour une évolution, générer une nouvelle migration, contrôler les déclencheurs et lancer les tests sur les deux moteurs. Ne pas modifier les migrations appliquées.

| Relations | Rôle |
| --- | --- |
| auth_user, groupes, permissions, sessions, axes | Identités administratives, rôles et verrouillage des tentatives |
| Parent 1–1 Registration | Coordonnées et fuseau propres à la demande, référence, consentement horodaté, disponibilités en heure locale, statut et notes |
| Registration 1–N Enrollment N–1 Student | Plusieurs enfants par demande, historique par élève et informations de communication |
| Student 1–N Identity | Empreintes du nom normalisé, de la naissance et de l’e-mail ou du téléphone, y compris les corrections administratives |
| Enrollment 1–N Choice N–1 Level N–1 Program | Niveau, acquis et objectifs par programme |
| Student 1–1 Trial 1–N History | Un seul dossier d’essai, enseignant, parent, heures UTC, lien privé et historique |
| Teacher N–N Program, Teacher 1–N Credential | Spécialités, photo et rubriques de profil traduites |
| Content, FAQ, Settings | Textes, images, coordonnées et préférences |
| Contact, Notification, RateWindow | Messages, résultats de livraison et compteurs partagés entre processus |

Les heures demandées sont des créneaux préférés dans le fuseau IANA familial. Le rendez-vous réel est saisi en UTC et affiché également en heure locale. Une contrainte impose une durée de 60 minutes aux essais proposés, confirmés et effectués. Une clé unique interdit un second essai par profil. Un déclencheur interdit de modifier ou supprimer un essai effectué, y compris par mise à jour SQL directe.

La correspondance automatique ne prouve pas l’identité civile. Contrôler les dossiers similaires avant chaque confirmation, en particulier si les deux coordonnées, le nom ou la date ont changé. Une demande ultérieure ne modifie pas le parent destinataire de l’essai initial. Un changement d’e-mail du parent invalide sa vérification. Corriger les coordonnées après contrôle de l’autorité parentale.

## Exploitation depuis /admin/

1. Dans Paramètres, renseigner les coordonnées officielles, les réseaux, la langue, les images et les préférences. Les canaux vides restent masqués. Pour les listes benefits, steps et goals, conserver le séparateur arabe « ؛ » dans les trois langues.
2. Dans Programmes, renseigner les trois titres, et les descriptions avec public visé. Chaque matière propose automatiquement les niveaux Débutant, Intermédiaire et Avancé. Les anciennes sélections restent dans les dossiers existants. Dans Enseignants, saisir les biographies, les rubriques traduites et les spécialités. Utiliser uniquement des photos autorisées. Les images sont réencodées en WebP, avec une limite de 5 Mo et 16 mégapixels.
3. Consulter Notifications, puis Inscriptions. Rechercher le parent, l’élève ou la référence, filtrer par pays, programme, date et statut. Ouvrir la famille et les profils associés pour modifier les informations. L’export CSV est réservé au superutilisateur via l’action sur la sélection. Conserver les exports chiffrés et les supprimer dès que possible.
4. Dans Cours d’essai, examiner les antécédents, proposer un créneau de 60 minutes et contacter le parent hors site. Après confirmation, vérifier le destinataire, choisir l’enseignant, saisir un lien généré manuellement dans Google Meet et confirmer. Les actions de liste permettent d’envoyer séparément au parent et à l’enseignant affecté. Après report ou annulation, prévenir les intéressés et révoquer l’ancien lien dans Google. Marquer effectué seulement après le cours. Ce statut est définitif.
5. Dans Utilisateurs et Groupes, créer des comptes nominatifs, activer le statut équipe et n’accorder que les permissions utiles. Réserver les dossiers familiaux, les essais, les messages et les notifications au personnel autorisé. Le personnel éditorial doit rester limité aux programmes, niveaux, FAQ, contenus, enseignants et rubriques. Les permissions Django donnent accès à l’ensemble des lignes du modèle. Réserver les comptes, groupes, paramètres et journaux aux responsables de confiance.

## Configuration serveur

Les valeurs sont injectées dans l’environnement du processus. Aucun fichier .env n’est chargé automatiquement.

| Variables | Usage |
| --- | --- |
| DEV | 1 uniquement en local. Omettre en production |
| SECRET_KEY | Secret stable et aléatoire unique par environnement, obligatoire en production. Générer avec python -c "import secrets; print(secrets.token_urlsafe(64))" dans un terminal privé |
| HOSTS | Noms de domaine séparés par des virgules, sans schéma ni espace. À renseigner pour le domaine réel |
| PGDATABASE, PGUSER, PGPASSWORD, PGHOST, PGPORT | Base PostgreSQL et paramètres libpq. PGDATABASE est obligatoire hors développement. Utiliser un gestionnaire de secrets ou une identité gérée |
| PGSSLMODE, PGSSLROOTCERT | verify-full et chemin du certificat de confiance pour un serveur PostgreSQL distant |
| TRUST_PROXY | 1 exclusivement si le proxy de confiance remplace X-Forwarded-Proto et bloque l’accès direct |
| HSTS_SUBDOMAINS, HSTS_PRELOAD | Options à 1 après vérification HTTPS de tous les sous-domaines et décision explicite de préchargement. Par défaut, HSTS vise uniquement le domaine courant |
| RESEND_API_KEY | Clé Resend pour le domaine vérifié minaretclass.com. Expéditeur unique administration@minaretclass.com |
| WA_PHONE_ID, WA_TOKEN, WA_TEMPLATE, WA_VERSION | Identifiant de numéro Meta, jeton serveur, nom de modèle approuvé et version Graph prise en charge avec préfixe v |

### Intégrations

Vérifier le domaine chez Resend, autoriser api.resend.com en HTTPS, définir le secret RESEND_API_KEY en production. Le Worker transmet le secret chiffré uniquement aux requêtes de messagerie, sans redémarrage après rotation. Les confirmations parentales sont rédigées en arabe. Les e-mails Meet sont déclenchés manuellement. Sans fournisseur, transmettre le lien uniquement par un canal privé vérifié.

Pour WhatsApp Business Cloud API, autoriser graph.facebook.com en HTTPS. Créer chez Meta un modèle approuvé de langue WA_LANGUAGE (fr par défaut, ar pour l’arabe) avec un seul paramètre de corps texte pour la référence UUID. Configurer le numéro destinataire de l’académie au format international + suivi des chiffres, obtenir son accord et activer la préférence. Aucun détail d’enfant dans cette alerte.

Les envois sont synchrones après validation de l’inscription, avec délai réseau de cinq secondes par appel. Consulter Notifications pour distinguer configuration absente, échec et acceptation par le fournisseur. L’acceptation ne prouve pas la réception. Il n’y a pas de relance automatique. Vérifier les journaux fournisseur et reprendre les échecs manuellement. Aucun accès Google Calendar requis.

## Déploiement

1. Utiliser un service Linux, PostgreSQL 15 ou ultérieur isolé du réseau public et une terminaison TLS. Fournir les variables de production avant les commandes Django. Sauvegarder et tester la restauration avant migration. Utiliser un rôle de migration distinct et limiter le rôle applicatif aux opérations nécessaires sur les données et séquences, sans privilèges de propriétaire ni possibilité de désactiver les déclencheurs.
2. Dans un environnement virtuel activé, installer puis construire.

```bash
python -m pip install -r requirements.txt
npm ci
npm run build
python manage.py migrate
python manage.py collectstatic --noinput
python manage.py check --deploy
python manage.py createsuperuser
gunicorn --no-control-socket --workers 3 --bind 127.0.0.1:8000 academy.wsgi
```

3. Exécuter la création du premier compte une seule fois dans une console privée. Superviser Gunicorn. Configurer le proxy pour conserver Host, terminer TLS et transmettre une adresse cliente fiable. La limite applicative de 15 soumissions par adresse et tranche de dix minutes utilise REMOTE_ADDR. Si le proxy masque les adresses, tous ses visiteurs partagent le compteur. Configurer le transport PROXY avec des pairs restreints si nécessaire. Limiter aussi les requêtes et la taille des corps au niveau du proxy. Les tentatives de connexion répétées sont limitées par Axes.
4. WhiteNoise sert /static/. Monter media/ sur un volume durable et servir uniquement /media/public/ comme images statiques sans exécution, sans index et avec nosniff. Ne jamais exposer le dépôt, la base, les sauvegardes ou les journaux. Ne pas mettre les pages administratives ou les formulaires en cache. Planifier python manage.py clearsessions. Les avertissements HSTS de sous-domaines et de préchargement sont attendus tant que ces politiques facultatives restent désactivées.
5. Avant toute collecte de données réelles, valider les coordonnées, l’information légale, le consentement, la durée de conservation, les transferts internationaux et le traitement des demandes d’effacement avec le responsable de la protection des données. Supprimer une inscription efface ses choix et notifications associés, mais conserve les parents, élèves, empreintes, essais et historiques. Prévoir une procédure contrôlée d’anonymisation et de purge, y compris des journaux et sauvegardes. Ne jamais consigner les corps des formulaires dans la télémétrie. Réaliser un test de livraison avec des destinataires autorisés et vérifier une restauration complète.

### Pays et heure locale

Le formulaire enregistre le code du pays et la zone IANA choisie. Le serveur calcule les décalages à l’ouverture du formulaire. Pour les pays avec plusieurs zones, la zone du navigateur est proposée si elle correspond au pays. Sinon, une zone locale est présélectionnée et la famille peut la corriger.

Le fichier versionné `school/countries.json` couvre les 249 codes ISO 3166-1 et le Kosovo (XK). Pour le régénérer après une mise à jour de tzdata, installer Babel 2.19 dans un environnement de développement Linux, puis lancer `python scripts/build_countries.py`. Les libellés proviennent d’Unicode CLDR via Babel et les zones d’IANA tzdata (zone.tab). Babel n’est pas requis en production.
