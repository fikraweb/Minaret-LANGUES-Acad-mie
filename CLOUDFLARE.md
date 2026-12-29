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
