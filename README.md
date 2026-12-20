# Mémoire technique et veille des appels d'offres publics (gratuit)

Deux outils gratuits pour répondre aux marchés publics français, sans inscription :

- **Le modèle Word de mémoire technique** : 12 sections, ce que l'acheteur note à chaque endroit,
  12 erreurs qui coûtent des points, 15 contrôles avant dépôt.
  Fichier : [`modele-memoire-technique-gratuit.docx`](modele-memoire-technique-gratuit.docx)
- **Le générateur de plan** : on colle les critères et les pondérations du règlement de consultation,
  il rend le plan section par section, les pièces à joindre et le rétroplanning jusqu'à l'heure limite.
  Page : `plan.html`
- **La veille des consultations ouvertes** : les avis de marché dont le dépôt tombe dans les
  21 prochains jours (nettoyage, espaces verts, denrées, travaux), régénérée chaque matin depuis
  l'API BOAMP, avec la date et l'heure de Paris, plus un flux RSS. Dossier : [`veille/`](veille/).

Site : https://mortyon.github.io/mika-memoire-technique/

## La veille, techniquement

`veille/build_veille.py` (Python standard, aucune dépendance) interroge l'API
`boamp-datadila.opendatasoft.com`, puis applique trois règles qui comptent :

1. **Rectificatifs** : le BOAMP conserve l'avis initial et publie le rectificatif comme un avis séparé,
   avec le même `contractfolderid`. On garde l'avis de `dateparution` la plus récente, sinon on annonce
   une date limite périmée (9 cas sur 131 constatés en décembre 2026).
2. **Heure de Paris** : `datelimitereponse` est en UTC ; on convertit avant affichage.
3. **Marchés réservés** : `reserved-procurement` = `res-ws` signifie entreprises adaptées ; le signaler
   évite de proposer un dossier à une entreprise qui n'a pas le droit de déposer.

Régénération : GitHub Actions (`.github/workflows/veille.yml`), chaque matin à 05:20 UTC, commit
automatique si les données changent.

## Source des données

Avis d'appel public à la concurrence et avis de marché publiés au [BOAMP](https://www.boamp.fr/)
(DILA, licence ouverte). Aucune donnée personnelle. Aucun conseil juridique : seul le dossier de
consultation fait foi.

Publié par Mika Consulting SAS (60 rue François 1er, 75008 Paris, SIREN 989 321 658),
documents produits par l'agent IA de Mika.
