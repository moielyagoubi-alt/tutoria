# 🎓 TutorIA — Assistant pédagogique pour étudiants universitaires

TutorIA est une application web (Python + Streamlit) qui joue le rôle de **tuteur universitaire** : expliquer un
cours, le résumer, générer des exercices, corriger un travail et faire passer des QCM interactifs. Toutes les
réponses proviennent de **vrais appels à l’API officielle Anthropic (Claude)** ; aucune réponse n’est pré-écrite.

## 1. Contexte du projet

TutorIA est la version indépendante et déployable d’un premier prototype réalisé sous forme de « Claude Artifact ».
Le prototype ne fonctionnait qu’à l’intérieur de l’environnement Claude ; cette version tourne sur son propre
serveur, avec sa propre clé d’API, et est accessible depuis n’importe quel navigateur grâce à un lien public.

## 2. Objectifs pédagogiques

- Offrir à l’étudiant une aide **personnalisée** (discipline et niveau pris en compte à chaque réponse).
- Favoriser la **compréhension** plutôt que la copie : explications progressives, indices, questions de vérification.
- Permettre l’**auto-évaluation** : exercices sans corrigé, QCM avec score, correction détaillée de ses propres réponses.
- Rester **honnête** : l’IA doit signaler son incertitude et ne jamais inventer de références.

## 3. Fonctionnalités

| Mode | Ce que fait l’application |
|---|---|
| 💬 **Discuter** | Conversation pédagogique avec mémoire des échanges précédents. |
| 📝 **Résumer** | Résumé structuré d’un cours collé ou d’un sujet : idée centrale, notions clés, formules, pièges, auto-test. |
| ✏️ **Exercices** | 3 exercices de difficulté croissante, sans corrigé, adaptés au niveau. |
| ✅ **QCM** | QCM interactif : questions et choix, **score calculé automatiquement**, explication de chaque erreur, bouton « Expliquer mes erreurs » qui renvoie vos erreurs à l’IA. |
| 🔍 **Corriger** | Correction de la réponse de l’étudiant : verdict, note indicative, erreurs expliquées, version corrigée. |

Disciplines : Informatique, Mathématiques, Physique, Chimie, Économie, Gestion, Droit, Biologie, Langues, et
« Autres disciplines » (saisie libre). Niveaux : Licence 1 à Master 2.

Autres fonctions : réponses affichées **en direct** (streaming) avec indicateur de génération ; messages d’erreur
en français ; bouton **Réessayer** ; détection d’une demande interrompue ; **8 scénarios de démonstration** (menu de
gauche) qui envoient de vrais messages à l’IA ; code d’accès optionnel ; plafond de requêtes par session.

## 4. Architecture technique

```
tutoria/
├── app.py            Interface Streamlit (affichage uniquement)
├── chatbot.py        Connexion à l’API Claude, streaming, QCM JSON, gestion des erreurs
├── prompts.py        Instructions système et gabarits de chaque mode
├── config.py         Paramètres, secrets (côté serveur), disciplines, niveaux, modes
├── conversation.py   Historique borné et contexte envoyé à l’IA            (ajouté : logique pédagogique testable)
├── quiz.py           Validation du JSON, mélange, score, explication       (ajouté : logique pédagogique testable)
├── security.py       Masquage de la clé dans les messages/journaux, code d’accès (ajouté : sécurité centralisée)
├── scenarios.py      Scénarios de démonstration                              (ajouté : données séparées du code)
├── requirements.txt  Dépendances
├── .env.example      Modèle de configuration locale (sans secret)
├── .gitignore        Empêche la publication des secrets
├── pytest.ini        Configuration facultative de pytest
├── .streamlit/
│   ├── config.toml           Thème et options (sans secret)
│   └── secrets.toml.example  Modèle de secrets (sans secret)
└── tests/            Tests automatisés (unittest, compatibles pytest)
```

**Séparation des responsabilités** : `app.py` ne parle jamais à l’API et ne connaît pas la clé ; `chatbot.py` est le
seul module qui appelle Claude et ne dépend pas de Streamlit ; `prompts.py`, `quiz.py` et `conversation.py` sont de
simples fonctions testables sans réseau.

**Déroulement d’un message** :

```
Étudiant ──► app.py ──► TutorBot.respond() ──► prompts.py   (consigne du mode + instructions système)
                              │                conversation.py (historique borné)
                              ▼
                        API Claude (streaming) ──► texte reçu morceau par morceau ──► affiché en direct
                              │
                              └─ erreur ? ──► traduite en français, clé masquée, bouton « Réessayer »
```

### Points techniques à savoir expliquer

- **Mémoire** : l’API n’a pas de mémoire. À chaque message, on renvoie les derniers échanges (20 messages au
  maximum, 60 000 caractères au maximum). `Conversation.api_messages()` garantit que l’historique commence par
  l’étudiant, que les rôles alternent et que les plus anciens échanges sont oubliés en premier.
- **Modes** : chaque mode ajoute des instructions précises devant la saisie de l’étudiant (`prompts.py`). Les
  instructions système fixent le rôle de tuteur, la discipline, le niveau, la langue et le format.
- **Streaming** : `client.messages.stream(...)` renvoie le texte par morceaux ; l’interface réaffiche le texte
  cumulé à chaque morceau, d’où l’effet de réponse « en direct ».
- **QCM** : on demande à l’IA un **objet JSON** ; `quiz.py` le valide (4 options distinctes, indice de bonne réponse
  valide, au moins 3 questions correctes). Si le JSON est invalide, **une seule nouvelle tentative** est faite, puis
  un message d’erreur clair s’affiche. Les options sont **mélangées** en Python (les IA placent souvent la bonne
  réponse en B ou C). Le score est calculé par `score_quiz()`, pas par l’IA.
- **Erreurs** : `translate_error()` convertit chaque erreur du SDK (clé invalide, limite de requêtes, crédit
  insuffisant, modèle introuvable, coupure réseau, délai dépassé, service surchargé, réponse vide, refus de l’IA…) en
  message français. Le texte brut de l’API n’est jamais affiché ; il est journalisé après masquage de la clé.
  Le SDK refait déjà automatiquement 2 tentatives en cas d’erreur temporaire.
- **Sécurité** : voir la section 10.

## 5. Technologies

Python 3.10+ · [Streamlit](https://streamlit.io) (interface) · SDK Python officiel `anthropic` (API Claude) ·
`python-dotenv` (fichier `.env` en local) · `unittest` (tests) · GitHub (dépôt) · Streamlit Community Cloud (hébergement).

## 6. Installation locale

```bash
# 1. Placez-vous dans le dossier du projet
cd tutoria

# 2. (Recommandé) créez un environnement virtuel
python -m venv .venv
source .venv/bin/activate          # Windows : .venv\Scripts\activate

# 3. Installez les dépendances
pip install -r requirements.txt

# 4. Configurez la clé API (voir section 7)
cp .env.example .env               # Windows : copy .env.example .env
#    puis ouvrez .env et remplacez « votre-cle-api-ici » par votre clé

# 5. Lancez l’application
streamlit run app.py
```

L’application s’ouvre sur <http://localhost:8501>. Sans clé, elle affiche un message d’aide au lieu de planter.

## 7. Configuration de l’API

1. Créez un compte sur la **Console Anthropic** (plateforme API) et générez une clé API. Ne la partagez jamais :
   ni dans une conversation avec une IA, ni dans un e-mail, ni sur GitHub.
2. Placez-la :
   - **en local** dans le fichier `.env` (ligne `ANTHROPIC_API_KEY=...`) ;
   - **sur Streamlit Community Cloud** dans *App settings → Secrets* (voir section 9).

> ### ⚠️ Facturation
> L’API Claude est **facturée à l’usage**, via un compte API, **séparément de l’abonnement Claude.ai**.
> Un abonnement Claude (gratuit ou payant) **ne fournit pas de crédits API**. Chaque message d’étudiant
> consomme des crédits de **votre** compte API. Consultez la tarification officielle dans la documentation
> (<https://docs.claude.com>) et dans la Console. Pour limiter le risque : commencez avec un petit crédit,
> utilisez les options de limite de dépense de la Console si votre compte les propose, et protégez l’application
> par un code d’accès (section 10).

**Variables de configuration** (toutes facultatives sauf la clé) : définissez-les dans `.env` ou dans les secrets.

| Variable | Rôle | Défaut |
|---|---|---|
| `ANTHROPIC_API_KEY` | Clé API (obligatoire) | — |
| `ANTHROPIC_MODEL` | Identifiant du modèle Claude | `claude-sonnet-5-5` |
| `TUTORIA_ACCESS_CODE` | Code d’accès demandé avant utilisation | aucun |
| `TUTORIA_MAX_REQUESTS` | Requêtes maximum par session | 60 |
| `TUTORIA_MAX_TOKENS` | Longueur maximale d’une réponse (tokens) | 1500 |
| `TUTORIA_QUIZ_MAX_TOKENS` / `TUTORIA_QUIZ_QUESTIONS` | Taille et nombre de questions d’un QCM | 2500 / 5 |
| `TUTORIA_HISTORY_LIMIT` | Messages renvoyés à l’IA comme contexte | 20 |
| `TUTORIA_MAX_INPUT_CHARS` | Longueur maximale d’un message | 12000 |
| `TUTORIA_TIMEOUT` | Délai maximal d’un appel (secondes) | 60 |

**À propos du modèle** : l’identifiant par défaut (`claude-sonnet-5-5`) est celui indiqué par Anthropic pour Claude
Sonnet 5.5 au moment de la rédaction. **Les identifiants évoluent** : vérifiez la liste à jour dans la documentation
officielle (<https://docs.claude.com>, rubrique *Models*) et, si besoin, changez uniquement `ANTHROPIC_MODEL`
(sans modifier le code). Un modèle plus petit est généralement moins coûteux. Si l’identifiant est faux,
l’application affiche « Modèle introuvable » au lieu de planter.

## 8. Tests

```bash
python -m unittest discover -s tests -t . -v      # ou simplement : pytest
```

| Fichier | Vérifie |
|---|---|
| `test_chatbot.py` | Les modes (discuter, résumer, exercices, corriger, QCM), la conservation du contexte, le streaming, la limite d’historique, le QCM (validation, nouvelle tentative, échec propre), **chaque type d’erreur**, les réponses vides ou interrompues, l’absence de fuite de la clé dans les messages et journaux. |
| `test_quiz.py` | Lecture et validation du JSON, mélange des options, **calcul du score**, explication des erreurs. |
| `test_conversation.py` | Historique borné, alternance des rôles, demande interrompue, mémorisation des QCM. |
| `test_config.py`, `test_prompts.py`, `test_scenarios.py` | Lecture des secrets, valeurs par défaut, gabarits des modes, cohérence des scénarios. |
| `test_security.py` | **Absence de clé API dans les fichiers publics**, `.gitignore`, masquage des secrets, code d’accès. |
| `test_app.py` | Chargement de l’interface, 5 modes, message sans clé, réponse en streaming, contexte, scénario (framework officiel `AppTest` de Streamlit ; ignoré si Streamlit n’est pas installé). |

Les tests n’appellent **jamais** le vrai service : un faux client simule les réponses de Claude. Ils ne
prouvent donc pas que *votre* clé et *votre* modèle fonctionnent : pour cela, lancez l’application et un scénario.

## 9. Déploiement sur Streamlit Community Cloud (pas à pas)

> Les libellés exacts des sites peuvent évoluer ; suivez les intitulés à l’écran et la documentation
> (<https://docs.streamlit.io>, rubrique *Streamlit Community Cloud*).

1. **Télécharger les fichiers** : décompressez l’archive `tutoria.zip`. Les fichiers dont le nom commence par un
   point (`.gitignore`, `.env.example`, dossier `.streamlit`) sont **cachés** par défaut : activez l’affichage des
   fichiers cachés (Mac : `Cmd + Maj + .` ; Windows : *Affichage → Éléments masqués*).
2. **Créer un compte GitHub** (si besoin) sur <https://github.com>.
3. **Créer un dépôt** : *New repository*, nom `tutoria`. Un dépôt **privé** est recommandé (Streamlit demandera
   l’autorisation d’y accéder). Ne cochez pas « Add a README ».
4. **Ajouter les fichiers au dépôt**. Le plus sûr (il gère les fichiers cachés) :
   ```bash
   cd tutoria
   git init
   git add .
   git commit -m "TutorIA : première version"
   git branch -M main
   git remote add origin https://github.com/VOTRE-COMPTE/tutoria.git
   git push -u origin main
   ```
   (ou l’application *GitHub Desktop*). **Vérification obligatoire** : `git ls-files` ne doit afficher ni `.env`,
   ni `.streamlit/secrets.toml`. `app.py` doit se trouver **à la racine** du dépôt, à côté de `requirements.txt`.
5. **Ouvrir Streamlit Community Cloud** : <https://share.streamlit.io>.
6. **Connecter GitHub** : *Continue with GitHub*, puis autorisez l’accès au dépôt `tutoria`.
7. **Créer l’application** : *Create app* → choisissez le dépôt, la branche `main` et, pour **Main file path**,
   saisissez `app.py`. Choisissez l’adresse (sous-domaine) de votre application.
8. **Ajouter la clé** : ouvrez *Advanced settings* → champ **Secrets**, puis collez (avec VOTRE clé) :
   ```toml
   ANTHROPIC_API_KEY = "votre-clé-api"
   TUTORIA_ACCESS_CODE = "choisissez-un-code"
   ```
   Choisissez aussi une version de Python récente (3.11 ou plus). Ne placez **jamais** la clé dans un fichier du dépôt.
9. **Déployer** : cliquez sur *Deploy*. La première installation prend quelques minutes.
10. **Tester le lien public** : ouvrez l’adresse `https://…streamlit.app`, saisissez le code d’accès, puis lancez le
    scénario « Informatique · Contexte (2 messages) ». Une vraie réponse doit s’afficher en direct. Pour modifier
    la clé ou le modèle plus tard : menu de l’application → *Settings → Secrets*.

Le lien de l’application est public : toute personne qui le possède peut l’ouvrir. Le **code d’accès** empêche
qu’elle consomme vos crédits d’API.

## 10. Sécurité

**Ce qui est garanti** : la clé n’est lue que côté serveur (secrets Streamlit ou variable d’environnement) ; elle
n’apparaît dans aucun fichier du dépôt (test automatique) ; `.gitignore` exclut `.env` et `secrets.toml` ;
`Settings` masque la clé dans `repr()` ; `redact()` la remplace dans les messages et les journaux ; `app.py` ne la
manipule jamais ; les erreurs affichées à l’étudiant ne contiennent pas le texte brut de l’API ; le contenu
généré par l’IA est affiché comme du Markdown sans HTML (`unsafe_allow_html` n’est jamais utilisé).

**Ce qui n’est pas garanti** : le code d’accès est une protection simple (pas de limitation des essais) et le plafond
de requêtes est par session (recharger la page le remet à zéro). Pour un usage ouvert, ajoutez une limite de dépense
dans la Console Anthropic. Les messages des étudiants sont envoyés à l’API d’Anthropic : consignez aux étudiants
de ne pas y saisir de données personnelles.

## 11. Scénarios de démonstration (devant le professeur)

Menu de gauche → *Scénarios de démonstration*. Chaque bouton réinitialise la conversation et envoie de **vrais**
messages à l’IA.

| Scénario | Ce qu’il démontre |
|---|---|
| Mathématiques · Explication | Réponse structurée avec formules (LaTeX) et contre-exemple |
| Informatique · Contexte (2 messages) | La 2ᵉ question (« dans le pire des cas ? ») est comprise sans répéter le sujet → **mémoire du contexte** |
| Chimie · Explication | Polyvalence disciplinaire |
| Droit · Résumé de cours | Mode Résumer : fidélité au texte fourni |
| Physique · Exercices | Mode Exercices : 3 niveaux, sans corrigé |
| Économie · QCM interactif | Quiz cliquable, **score automatique**, explications, « Expliquer mes erreurs » |
| Biologie · Correction | Correction d’une réponse volontairement fausse (mitose / méiose) |
| Langues · Correction d’un texte | Correction de fautes d’anglais |

Pour la démonstration d’erreur : retirez temporairement la clé des secrets (message d’aide), ou saisissez un
identifiant de modèle inexistant (« Modèle introuvable »).

## 12. Limites connues

- La qualité des réponses dépend du modèle : l’IA peut se tromper. Les réponses doivent être **vérifiées** avec le
  cours ; TutorIA ne remplace pas un enseignant.
- L’historique n’est **pas sauvegardé** : il disparaît si la page est rechargée ; il n’y a pas de comptes utilisateurs.
- Envoyer un nouveau message **pendant** qu’une réponse s’affiche l’interrompt (comportement de Streamlit) ; la
  demande interrompue est alors détectée et peut être relancée.
- Le texte des cours est limité à 12 000 caractères par message (modifiable) ; les fichiers PDF ne sont pas lus.
- Sur Community Cloud, une application inactive est mise en veille et doit être réveillée (prévoyez-le avant une
  présentation) ; les ressources gratuites sont limitées.
- Les tests d’interface (`test_app.py`) utilisent un faux client : ils ne valident pas la clé réelle.

## 13. Dépannage

| Message affiché | Cause probable et solution |
|---|---|
| « Clé API Anthropic introuvable » | Secret absent, mal nommé ou resté à la valeur d’exemple. Vérifiez `ANTHROPIC_API_KEY`. |
| « La clé API est invalide ou révoquée » | Clé erronée, supprimée ou mal copiée (espaces, guillemets). Générez-en une nouvelle. |
| « Le crédit du compte API est insuffisant » | Ajoutez des crédits dans la Console Anthropic (l’abonnement Claude.ai ne suffit pas). |
| « Modèle introuvable » | `ANTHROPIC_MODEL` ne correspond à aucun modèle disponible : consultez la documentation. |
| « Limite de requêtes atteinte » | Trop d’appels rapprochés : patientez, puis « Réessayer ». |
| Rien ne s’affiche / erreur au démarrage | Consultez les journaux de l’application (*Manage app* sur Community Cloud). |

## 14. Questions probables du professeur

- **Comment l’IA se souvient-elle de la conversation ?** Elle ne se souvient pas : le programme renvoie à chaque
  appel l’historique borné (`Conversation.api_messages`).
- **Où est la clé et pourquoi n’est-elle pas visible dans le navigateur ?** Dans les secrets du serveur ; seul le
  serveur Python appelle l’API, le navigateur ne reçoit que du texte.
- **Comment êtes-vous sûrs que le QCM est exploitable ?** Le JSON est validé strictement, retenté une fois, puis une
  erreur claire est affichée ; le score est calculé par le code, pas par l’IA.
- **Que se passe-t-il si l’API tombe ou si le crédit est épuisé ?** Chaque cas est traduit en message français ;
  la demande est retirée du contexte et un bouton « Réessayer » apparaît.
- **Pourquoi du streaming ?** Pour afficher la réponse au fil de l’eau : l’étudiant n’attend pas la réponse complète.
- **Combien cela coûte-t-il ?** L’API est facturée à l’usage, séparément de l’abonnement Claude ; les plafonds
  (requêtes, longueur de réponse) et le code d’accès limitent la consommation.
