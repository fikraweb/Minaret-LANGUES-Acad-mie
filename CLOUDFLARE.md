# Minaret sur Cloudflare

Le Worker reçoit les requêtes HTTPS. Un Durable Object pilote une instance Cloudflare Containers avec Django et Gunicorn. Les dossiers et sessions restent dans PostgreSQL externe. Les images publiques ajoutées par les administrateurs sont stockées dans R2. Le logo initial et les ressources compilées sont inclus dans l’image Docker.

## Préparatifs

1. Vérifier le tarif et activer Workers Paid avec accès à Containers. Prévoir les frais de calcul, stockage et base de données. La configuration autorise une instance et la met en veille après dix minutes d’inactivité. Le premier accès peut prendre plus de temps.
2. Dans R2 Object Storage, créer un bucket privé nommé exactement `minaret-academy-images`. Le Worker sert uniquement les WebP publiés par l’application. Laisser l’accès direct public désactivé.
3. Créer une base PostgreSQL dédiée, par exemple chez Neon. Choisir une connexion directe avec certificat public valide, sans pooler transactionnel. Le compte doit pouvoir appliquer les migrations, créer les contraintes, fonctions et déclencheurs. Les options de connexion de l’URL sont ignorées et la vérification TLS complète est imposée. Sauvegarder avant chaque mise à jour. Le déploiement initialise une nouvelle base et ne transfère pas les données de développement.
4. Préparer les cinq secrets ci-dessous dans un gestionnaire de mots de passe. Ne jamais les envoyer dans le chat, le dépôt public ou les journaux de build.

## Déployer

Dans Workers & Pages, sélectionner le dépôt GitHub et la branche main. Utiliser ces paramètres lorsque le service de build permet de construire et pousser des images Docker.

| Champ | Valeur |
| --- | --- |
| Project name | minaret-langues-acad-mie |
| Root directory | racine du dépôt |
| Build command | npm ci |
| Deploy command | npx wrangler deploy |
| Node version | 24 |

Wrangler lance automatiquement la compilation React, les contrôles TypeScript et le build Docker. Autoriser le déploiement uniquement depuis la branche principale. Ne pas donner les secrets de production aux builds de branches ou de contributions externes.

Si le build hébergé ne permet pas Docker, déployer depuis un ordinateur disposant de Git, Node 24 et Docker Desktop démarré en mode conteneurs Linux. Dans le terminal, exécuter les commandes suivantes après avoir créé le bucket.

```bash
git clone https://github.com/fikraweb/Minaret-LANGUES-Acad-mie.git
cd Minaret-LANGUES-Acad-mie
npm ci
npx wrangler login
npm run deploy -- --dry-run
npm run deploy
```

## Configurer les secrets d’exécution

Dans Workers & Pages → minaret-langues-acad-mie → Settings → Variables and Secrets, ajouter les valeurs suivantes comme secrets en une seule modification, puis déployer cette configuration. Le Worker renvoie 503 tant que les deux premières valeurs manquent. Les secrets de build ne sont pas transmis au Worker.

| Nom | Valeur |
| --- | --- |
| DATABASE_URL | URL directe postgresql://utilisateur:mot-de-passe@hote/base fournie par le prestataire, caractères spéciaux encodés |
| SECRET_KEY | Secret Django aléatoire stable de 64 caractères ou plus, généré avec un gestionnaire de mots de passe |
| ADMIN_USERNAME | Identifiant initial choisi par le responsable |
| ADMIN_EMAIL | E-mail privé du responsable |
| ADMIN_PASSWORD | Mot de passe unique et aléatoire de 24 caractères ou plus |

Accéder au domaine workers.dev indiqué par Cloudflare pour lancer la première migration. Vérifier ensuite la connexion sur /admin/. Une fois connecté, supprimer les trois secrets ADMIN_ et redéployer. Le compte reste en base. Ces variables ne réinitialisent jamais un compte existant. Pour une récupération, utiliser une console Django de confiance sur la même base et la commande changepassword.

Pour un domaine personnalisé, ajouter le domaine dans les paramètres du Worker et définir HOSTS avec les noms exacts autorisés séparés par des virgules sans espaces. En l’absence de HOSTS, seuls les hôtes sous workers.dev sont acceptés. Après modification des secrets, attendre le renouvellement de l’instance si nécessaire. Les secrets facultatifs Resend et WhatsApp sont décrits dans le README. Les variables DEV et PG locales ne doivent pas être ajoutées au Worker.

## Recette après déploiement

- Vérifier /ar/, /fr/, /en/, la connexion /admin/ et le refus d’accès sans authentification.
- Avec des données fictives, tester une demande, une notification et un essai. Vérifier que les données persistent après la mise en veille.
- Publier une image autorisée de test, vérifier sa présence dans R2 et son affichage après redémarrage. Le stockage est accessible en écriture uniquement depuis le conteneur par interception du domaine interne images.internal.
- Vérifier les canaux externes et les règles de confidentialité du README avant toute collecte réelle.
- En cas de panne, vérifier les journaux Workers et Containers, la liaison IMAGES, la disponibilité PostgreSQL et le certificat, sans journaliser les données privées.

### Alertes WhatsApp des inscriptions
Dans Meta WhatsApp Manager, utiliser un expéditeur distinct du destinataire et faire approuver un modèle en arabe, par exemple `new_registration` avec un seul paramètre positionnel dans le corps.

> توصلت إدارة Minaret Langues Academy بطلب تسجيل جديد يحمل المرجع {{1}}. للاطلاع على التفاصيل، افتحوا قسم التسجيلات في لوحة الإدارة.

Dans le Worker de production, ajouter le secret WA_TOKEN (jeton serveur avec whatsapp_business_messaging) et les variables WA_PHONE_ID (identifiant du numéro expéditeur), WA_VERSION (version Graph prise en charge avec préfixe v), WA_TEMPLATE (nom exact accepté), WA_LANGUAGE (ar pour ce modèle). Redémarrer le conteneur Academy après déploiement des variables. Vérifier Académie → Paramètres → Alertes des inscriptions. Un accord du destinataire et un numéro autorisé sont nécessaires. Le journal du dossier indique l’acceptation par Meta, pas la livraison.

### Protection des réclamations et remarques
Créer un widget Turnstile en mode Managed pour les hôtes publics MinaretClass. Ajouter les deux valeurs comme secrets d'exécution du Worker : `FEEDBACK_TURNSTILE_SITE_KEY` et `FEEDBACK_TURNSTILE_SECRET_KEY`. Ne jamais versionner la clé secrète. Le Worker valide le jeton auprès de Siteverify et transmet au conteneur Django uniquement la clé publique et le résultat chiffré, horodaté et authentifié. La clé secrète reste dans le Worker. En production, aucun message n'est enregistré si la configuration, le jeton, l'action `feedback` ou le nom d'hôte ne sont pas valides. La protection s'applique uniquement aux trois versions de la page de réclamations ; l'administration et les autres formulaires restent inchangés.

## Gestion des élèves et sécurité du tableau de bord

Les files « Nouvelles inscriptions » et « En attente » sont calculées par élève. La fiche associée au parent de l’essai est prioritaire, puis la plus récente. Les autres inscriptions restent accessibles dans les dossiers familiaux. Une date à confirmer (pending) sans programmation explicite reste dans les nouveaux dossiers. Seul un essai confirmé ou effectué avec une inscription vérifiée, un parent vérifié et un e-mail ou numéro WhatsApp renseigné place le dossier en attente. Une annulation le remet parmi les nouveaux dossiers. La reprogrammation ne crée aucune ligne. Le statut administratif de la famille reste indépendant. Seule une admission positive existante ou explicitement validée alimente la liste officielle. Aucun ancien refus ne déclenche de suppression rétroactive.

La consultation des files nécessite les mêmes droits de lecture que la fiche officielle. La décision requiert aussi `change_trial` et `decide_admission`. Dès la programmation confirmée, le responsable peut admettre directement l’élève. Le refus est possible dès la confirmation de l’essai, même si l’élève ne se présente pas. Les deux actions exigent un dossier en attente et une nouvelle vérification des conditions lors du POST. Les anciens dossiers non vérifiés restent bloqués pour examen. Le refus destructif requiert en plus `school.purge_refused_pupil` et les droits de suppression sur Student, Enrollment, Choice, Identity, Trial, History et Notification. Ne les attribuer qu’aux responsables habilités. Aucune attribution automatique aux groupes.

### Migration 0018 et refus

Avant publication, vérifier sur une copie isolée les droits du propriétaire de la fonction PostgreSQL `protect_trial()`, la présence du déclencheur `lock_trial` et la disponibilité d’une sauvegarde restaurable. La migration crée la table des reçus et remplace le corps de la fonction existante. Sous SQLite elle remplace uniquement le déclencheur de suppression. Elle ne convertit et ne supprime aucun dossier. Les modifications d’essais effectués restent interdites.

Le refus passe par une prévisualisation signée de dix minutes, une case de confirmation et la saisie du numéro d’essai. Dans une transaction, le service verrouille les lignes, vérifie le périmètre, ouvre un reçu pour l’essai et l’élève exacts, contrôle les suppressions et referme le reçu avant validation. Les dossiers multiples, notifications partagées et décisions existantes bloquent le refus. Le reçu conserve les numéros techniques et la date. Les dossiers familiaux, notes partagées, journaux administratifs, sauvegardes et messages déjà envoyés ne sont pas effacés.

Pour revenir au code précédent, conserver le schéma étendu tant que des reçus existent. Un retour à la migration 0017 rétablit le verrou antérieur et supprime la table des reçus. Sauvegarder les reçus avant toute opération de ce type et arrêter les écritures pendant le retour. Une annulation de migration ne restaure pas les dossiers supprimés par une décision humaine.

### Mot de passe

Utiliser Paramètres → Changer mon mot de passe pour un compte Django disposant d’un mot de passe utilisable. Django vérifie le mot de passe actuel, applique ses validateurs, protège le POST par CSRF et renouvelle la session. Le secret externe `ADMIN_PASSWORD` sert exclusivement au premier démarrage sans superutilisateur. Le démarrage ne réécrit jamais le mot de passe d’un compte existant. Le formulaire ne lit et ne modifie aucun secret du Worker. Conserver au moins un superutilisateur et gérer le secret d’amorçage séparément selon les procédures de l’académie.


### Migration 0019 et notification du cours d’essai

Appliquer après 0018 avec une sauvegarde restaurable. PostgreSQL ajoute uniquement la colonne nullable `school_trial.booked_at`. Le choix historique `booked` est un libellé Django. Aucune reprise de données. Conserver la colonne et les événements en cas de retour au code précédent.

Le bouton confirme la programmation sans inventer un créneau. L’agent doit avoir vérifié le parent et son adresse hors ligne et disposer de `change_trial` et des droits de lecture. Pour une nouvelle identité, seul un superutilisateur peut la confirmer dans ce même geste, sans rapprochement automatique. Les doublons potentiels et les dossiers partagés nécessitent un examen. La date et le lien précis restent gérés dans le calendrier existant.

Le Worker doit disposer du secret Resend `RESEND_API_KEY` pour le domaine expéditeur de l’académie. Il transmet déjà le secret chiffré pour les POST administratifs. Le message part après validation de la transaction, en arabe, français ou anglais selon le parent. Vérifier la notification « Invitation essai » en cas d’échec. La fiche permet une nouvelle tentative manuelle sous la même clé pendant 23 heures. Au-delà ou si les données de contact ont changé, vérifier la livraison chez le prestataire avant tout contact. Aucun envoi rétroactif.

### Migration 0020 et rendez-vous daté (V4)

Après 0019 et vérification d’une sauvegarde restaurable, 0020 ajoute uniquement `school_trial.booking_timezone` (nullable, aucun rattrapage). Le rendez-vous saisi utilise la date, l'heure et le fuseau IANA du parent. Les heures inexistantes ou ambiguës lors d’un changement d’heure sont refusées. La durée interne du cours d’essai est de 60 minutes, sans autre champ de saisie. La carte affiche la date, l'heure locale, le fuseau et le lien WhatsApp préparé; ce dernier nécessite une action humaine pour envoyer. L’e-mail est envoyé après validation auprès du parent concerné, avec la date et l’heure exactes. Un ancien dossier sans date peut être complété après vérification explicite de l’identité, sans relance ni fusion automatique. Aucun e-mail n’est envoyé par la migration.

### 0021 — Retrait individuel et archives

Appliquer sur 0020 après vérification du point de restauration. La migration ajoute uniquement un horodatage nullable sur Admission et déclare la permission `school.archive_admission`. Aucun dossier existant ne change de statut. En cas de retour au code antérieur, conserver cette colonne et tenir compte du fait que l’ancien code affiche aussi les élèves archivés.

- Dans Nouvelles inscriptions, Supprimer utilise la même permission et la même confirmation individuelle que le refus. Seul un dossier unique lié au même parent, sans admission ni essai confirmé, est éligible. Examiner les identités anciennes ou ambiguës avant de continuer. Les dossiers partagés ou à notifications liées sont protégés. En attente, utiliser Refuser et supprimer.
- Dans Élèves officiels, Archiver retire l’élève de la liste active et de son compteur. Archives permet de le restaurer. Les créneaux restent enregistrés, la décision ne change pas et aucune notification ne part. La gestion exige les droits de décision et de modification de l’admission ainsi que la permission d’archivage. Les opérations sont consignées dans le journal Django.
- Les listes des candidatures, enseignants, messages, programmes et FAQ utilisent une confirmation individuelle signée, valable dix minutes dans la session qui l’a demandée. Les programmes et les enseignants déjà référencés restent protégés. Les niveaux et justificatifs liés exigent aussi les permissions de suppression correspondantes. La suppression groupée reste réservée aux réclamations et remarques. Tout supprimer couvre la boîte entière, même depuis une liste filtrée. Le total est confirmé par POST dans les cinq minutes. Les messages arrivés après la prévisualisation sont exclus et tout changement du périmètre initial impose une nouvelle confirmation. Les clés de contenu fixes et les paramètres uniques de l’académie restent modifiables uniquement.
- Vérifier avec les données synthétiques via `DEV=1 python manage.py test school` puis `DEV=1 python manage.py test browser.check browser.phone browser.removal browser.roster` avec Chromium dans le PATH. Définir ROSTER_SCREENSHOTS pour conserver les captures.
