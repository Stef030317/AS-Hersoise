# Page FC Versailles 78 : mise à jour automatique avec GitHub

Ce dossier contient la page (calendrier, joueurs, tendances) et un petit programme
que GitHub fait tourner tout seul **chaque dimanche et chaque mercredi vers 20h**.
Il va relire les données, met à jour `data.json`, et la page se met à jour en
une minute. Personne n'a besoin d'y toucher.

## Ce qu'il y a dans le dossier

| Fichier | Rôle |
|---|---|
| `index.html` | La page elle-même (ne pas modifier pour les mises à jour) |
| `data.json` | Les données : matchs, scores, classement, 5 meilleurs joueurs |
| `scripts/update_data.py` | Le programme qui va chercher les nouvelles données |
| `.github/workflows/update.yml` | Dit à GitHub quand lancer le programme |
| `requirements.txt` | Les outils dont le programme a besoin |

---

## Mise en place (une seule fois, environ 15 minutes)

### 1. Créer un compte GitHub
Allez sur **github.com** → *Sign up*. C'est gratuit.

### 2. Créer un dépôt (le « dossier » en ligne)
1. En haut à droite : **+** → **New repository**.
2. Nom : `versailles` (par exemple).
3. Cochez **Public** (obligatoire pour GitHub Pages gratuit).
4. Cliquez **Create repository**.

### 3. Envoyer les fichiers
1. Dans le dépôt vide, cliquez **uploading an existing file**.
2. Glissez-déposez `index.html`, `data.json`, `requirements.txt`, `README.md`
   et le dossier `scripts`. Cliquez **Commit changes**.
3. Le dossier `.github` est souvent invisible sur l'ordinateur : créez-le à la main.
   **Add file** → **Create new file**, tapez exactement comme nom
   `.github/workflows/update.yml`, collez le contenu du fichier `update.yml`,
   puis **Commit changes**.

### 4. Autoriser le programme à enregistrer les données
**Settings** (Paramètres du dépôt) → **Actions** → **General** → tout en bas,
*Workflow permissions* : cochez **Read and write permissions** → **Save**.

### 5. Mettre la page en ligne
**Settings** → **Pages** → *Source* : **Deploy from a branch** →
Branche **main**, dossier **/ (root)** → **Save**.
Après une ou deux minutes, l'adresse s'affiche en haut de cette page, du type
`https://votre-nom.github.io/versailles/`. C'est le lien à partager.

### 6. Faire un premier essai
Onglet **Actions** → à gauche **Mise à jour Versailles** → bouton
**Run workflow** → **Run workflow**. Au bout de 2 à 3 minutes :
- ✅ vert : c'est fini. Ouvrez le détail de l'étape *Lire les nouvelles données*
  pour lire le message (« data.json mis à jour… » ou « Rien de nouveau »).
- ⚠️ « Mise à jour annulée » : la source n'a pas répondu correctement
  (par exemple fff.fr en panne). **La page garde ses anciennes données**, et le
  programme réessaiera à la prochaine exécution.

Ce bouton **Run workflow** est aussi votre bouton « mettre à jour maintenant ».

---

## Les deux sources de données

### Par défaut : fff.fr
Le programme ouvre la page de l'équipe sur fff.fr avec un navigateur automatique
et en lit les matchs. C'est gratuit, mais :
- si la FFF change la présentation de son site, la lecture peut échouer : la page
  garde alors ses anciennes données, et il faudra adapter le programme ;
- fff.fr ne publie pas les statistiques des joueurs : l'onglet **Joueurs** n'est
  **pas** mis à jour avec cette source (modifiez `data.json` à la main si besoin) ;
- vérifiez que les conditions d'utilisation de fff.fr autorisent cette lecture.

À chaque nouvelle saison, changez `SAISON: "2026"` en `"2027"` dans
`.github/workflows/update.yml`. Si l'adresse de la page FFF change, corrigez
`FFF_URL` dans `scripts/update_data.py`.

### Option : API-Football (matchs + classement + joueurs)
1. Créez un compte sur **dashboard.api-football.com** et copiez votre clé.
   Vérifiez avant que votre formule couvre la **Ligue 3 française** et la **saison
   en cours** (les offres gratuites sont limitées).
2. Dans le dépôt : **Settings** → **Secrets and variables** → **Actions**.
   - Onglet *Secrets* → **New repository secret** : nom `API_FOOTBALL_KEY`, valeur = votre clé.
   - Onglet *Variables* → **New repository variable** : nom `SOURCE`, valeur `apifootball`.
3. Relancez **Run workflow**.

Pour revenir à fff.fr, supprimez la variable `SOURCE`.

---

## Changer les jours ou l'heure
Dans `.github/workflows/update.yml`, la ligne `cron: "13 19 * * 0,3"` signifie
« à 19h13 UTC le dimanche (0) et le mercredi (3) ». Exemples :
- tous les jours à 23h (heure de Paris en hiver) : `"0 22 * * *"`
- le samedi et le dimanche à 22h30 : `"30 21 * * 6,0"`

GitHub peut lancer la tâche avec quelques minutes de retard, c'est normal.
Si le dépôt reste sans aucune activité pendant 60 jours, GitHub met la
programmation en pause : un clic sur **Enable workflow** dans l'onglet Actions la relance.

## Corriger un nom d'équipe mal écrit
Dans `scripts/update_data.py`, la liste `NOMS` traduit les noms FFF en noms
affichés. Ajoutez une ligne, par exemple `"US ORLEANS LOIRET": "Orléans",`.
