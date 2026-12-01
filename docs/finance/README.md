# Module Gestion Financière & Trésorerie

Module autonome du monolithe modulaire Pharma 360. Il donne au gérant une
vision simple de l'argent disponible, des créances, des dettes, des dépenses,
des transferts, du patrimoine et des emprunts — **sans jargon comptable**.

## Principes

- Brique Lego : tables préfixées `fin_`, **aucune clé étrangère vers les
  tables du monolithe**. Les identifiants externes sont stockés comme de
  simples valeurs.
- Activation : `MODULE_FINANCE_ENABLED=true` (activé par défaut) et licence
  `finance`. Le préfixe HTTP est `/api/v1/finance`.
- Accès : rôles `admin` et `manager` uniquement. Permissions préparées :
  `finance.read`, `finance.write`, `finance.admin`.
- Source de vérité : un journal interne en partie double
  (`fin_transactions` + `fin_transaction_lines`), invisible dans l'interface.
  Les soldes `fin_wallets.current_balance` sont mis à jour dans la même
  transaction PostgreSQL, après verrouillage ordonné (`SELECT ... FOR UPDATE`).
- Le module ne recalcule jamais une vente, un stock ou une clôture : il reçoit
  des montants finaux validés par le monolithe.

## Arborescence

```text
backend/modules/finance/
├── __init__.py          # API publique du module
├── constants.py         # types, comptes techniques, permissions
├── models.py            # tables fin_*
├── schemas.py           # contrats Pydantic
├── router.py            # endpoints /api/v1/finance/*
├── receivables_router.py
├── expenses_router.py
├── sales_router.py
├── supplier_invoices_router.py
└── services/
    ├── errors.py        # erreurs métier (le routeur traduit en HTTP)
    ├── idempotency.py   # clé unique + empreinte du payload
    ├── ledger.py        # journal équilibré, verrous, contre-passation
    ├── wallets.py       # portefeuilles, ajustements, journal
    ├── receivables.py   # créances et encaissements
    ├── expenses.py      # dépenses courantes
    ├── sales.py         # ventes reçues du monolithe
    └── transfers.py     # transferts internes avec frais
```

Frontend : `frontend/src/features/finance/` (manifeste, API, page gérant).

## Brique 0 — socle livré

- Module enregistré dans `backend/modules/registry.py`.
- Migration `scripts/migrations/008_finance.sql` (idempotente).
- Permissions RBAC ajoutées et attribuées à `admin` / `manager`.
- `GET /api/v1/finance/health` (public, sans données).
- Entrée de navigation et route protégée `/finance`.

## Brique 1 — portefeuilles, journal, transferts

### Modèle

| Table | Rôle |
|---|---|
| `fin_wallets` | Portefeuilles (`CASH`, `SAFE`, `BANK`, `MOBILE_MONEY`, `OTHER`) |
| `fin_transactions` | En-tête d'opération, statut `POSTED` / `REVERSED` |
| `fin_transaction_lines` | Lignes équilibrées `IN` / `OUT`, montant > 0 |
| `fin_transfers` | Transferts internes, frais optionnels |
| `fin_integration_events` | Idempotence : clé unique + empreinte SHA-256 |
| `fin_settings` | Configuration (mapping canal → portefeuille, à venir) |
| `fin_activity_log` | Audit fonctionnel |

Invariant de solde :

```text
current_balance = opening_balance + Σ lignes WALLET IN − Σ lignes WALLET OUT
```

Un solde négatif est refusé (`409 insufficient_funds`) sauf si le portefeuille
a `allow_negative = true`.

### Endpoints

| Méthode | Route | Rôle |
|---|---|---|
| `GET` | `/finance/health` | Santé du module |
| `GET` | `/finance/wallets` | Lister les portefeuilles + total |
| `POST` | `/finance/wallets` | Créer un portefeuille |
| `GET` | `/finance/wallets/{id}` | Détail |
| `PATCH` | `/finance/wallets/{id}` | Renommer / activer / `allow_negative` |
| `GET` | `/finance/wallets/{id}/movements?from=&to=` | Journal du portefeuille |
| `POST` | `/finance/wallets/{id}/adjustment` | Correction motivée et idempotente |
| `GET` | `/finance/transfers?from=&to=` | Lister les transferts |
| `POST` | `/finance/transfers` | Créer un transfert (frais optionnels) |
| `GET` | `/finance/transfers/{id}` | Détail |
| `POST` | `/finance/transfers/{id}/cancel` | Contre-passation |

### Exemple — transfert avec frais

```http
POST /api/v1/finance/transfers
Authorization: Bearer <jwt>
Content-Type: application/json

{
  "from_wallet_id": 1,
  "to_wallet_id": 2,
  "amount": 100000,
  "fee_amount": 500,
  "transfer_date": "2026-11-30",
  "reference": "TR-001",
  "idempotency_key": "transfer:2026-11-30:001"
}
```

Écriture interne générée (équilibrée) :

```text
Caisse          OUT 100 500
Coffre          IN  100 000
Frais transfert IN      500
```

### Idempotence

- Rejeu de la même clé avec le **même** contenu : `200` + `duplicate: true`,
  aucun mouvement supplémentaire.
- Rejeu de la même clé avec un contenu **différent** : `409`.
- Les clés recommandées pour les intégrations à venir :
  `supplier-invoice:{source}:{ref}`, `receivable:{source}:{ref}`,
  `cash-closure:{session_id}`.

## Erreurs

```json
{ "detail": { "code": "insufficient_funds", "message": "Solde insuffisant dans le portefeuille « Caisse »." } }
```

Codes HTTP : `400` métier, `403` rôle, `404` introuvable, `409` conflit
(solde, idempotence, annulation), `422` validation Pydantic.

## Déploiement

La migration n'est pas rejouée automatiquement par `deploy-prod.sh` sur une
base existante. L'appliquer explicitement :

```bash
docker exec -i pharma360-db-prod psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" \
  < scripts/migrations/008_finance.sql
docker exec -i pharma360-db-prod psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" \
  < scripts/migrations/009_finance_receivables.sql
docker exec -i pharma360-db-prod psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" \
  < scripts/migrations/010_finance_expenses.sql
docker exec -i pharma360-db-prod psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" \
  < scripts/migrations/011_finance_supplier_invoices.sql
docker exec -i pharma360-db-prod psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" \
  < scripts/migrations/012_finance_sales.sql
```

Puis redémarrer le backend. Vérification :

```bash
curl http://localhost/api/v1/finance/health
```

## Tests

```bash
python -m pytest backend/tests/test_finance_core.py -q
```

Couverture brique 0/1 : module enregistré, health, contrôle de rôle, création
de portefeuille, doublon, ajustement idempotent, solde négatif refusé,
transfert atomique avec frais, solde insuffisant, rejeu idempotent, conflit de
payload, contre-passation et filtres du journal.

## Brique 2 — créances et encaissements

### Modèle

| Table | Rôle |
|---|---|
| `fin_receivables` | Créance `CLIENT` / `INSURER` / `OTHER`, montants et statut |
| `fin_receivable_collections` | Encaissements partiels, retenues et abandons |

Statuts : `OPEN` → `PARTIAL` → `PAID` (ou `CANCELLED` si aucun encaissement).
Invariant :

```text
outstanding = original − collected − written_off
0 ≤ collected + written_off ≤ original
```

### Endpoints

| Méthode | Route | Rôle |
|---|---|---|
| `GET` | `/finance/receivables` | Liste filtrable + synthèse |
| `POST` | `/finance/receivables` | Saisie manuelle |
| `GET` | `/finance/receivables/{id}` | Détail |
| `PATCH` | `/finance/receivables/{id}` | Modifier les métadonnées |
| `GET` | `/finance/receivables/{id}/collections` | Historique |
| `POST` | `/finance/receivables/{id}/collections` | Encaissement total/partiel |
| `POST` | `/finance/receivables/{id}/write-off` | Abandon de tout ou partie |
| `POST` | `/finance/receivables/{id}/cancel` | Annulation sans encaissement |
| `POST` | `/finance/integrations/receivable` | Réception idempotente du monolithe |

Filtres de liste : `receivable_type`, `status`, `overdue`, `debtor_external_id`,
`source_module`, `from`, `to`, `search`.

### Encaissement partiel avec retenue

```http
POST /api/v1/finance/receivables/31/collections
{
  "wallet_id": 1,
  "amount": 200000,
  "write_off_amount": 5000,
  "collection_date": "2026-12-01",
  "method": "BANK",
  "reference": "VIR-8891",
  "notes": "Retenue 2 % appliquée par l'assureur"
}
```

Écriture interne :

```text
Portefeuille    IN  200 000
Créance         OUT 205 000
Retenue (659)   IN    5 000
```

### Intégration monolithe

```http
POST /api/v1/finance/integrations/receivable
{
  "idempotency_key": "receivable:insurance:ASSUR-2026-11-001",
  "source_module": "insurance",
  "external_ref": "ASSUR-2026-11-001",
  "receivable_type": "INSURER",
  "debtor": { "kind": "INSURER", "external_id": 5, "name": "Mutuelle Z" },
  "reference": "Bordereau 2026-11",
  "original_amount": 250000,
  "issue_date": "2026-11-15",
  "due_date": "2026-12-15"
}
```

Upsert par `(source_module, external_ref)` : une correction de montant met à
jour le reste à encaisser **sans jamais réinitialiser** les encaissements déjà
enregistrés. Si le nouveau montant est inférieur aux encaissements, `409`.

Tests : `python -m pytest backend/tests/test_finance_receivables.py -q`

## Brique 3 — catégories et dépenses courantes

### Modèle

| Table | Rôle |
|---|---|
| `fin_categories` | Catégories personnalisables (`EXPENSE` / `INCOME`) |
| `fin_expenses` | Dépenses payées depuis un portefeuille |

Une catégorie porte un `account_code` **optionnel** : le gérant n'en voit pas
la complexité, mais l'expert-comptable peut le renseigner pour l'export. Les
catégories proposées au démarrage (`Loyer`, `Transport`, `Salaires`...) sont
protégées contre la suppression ; elles peuvent être désactivées.

Une dépense est toujours rattachée à une catégorie active et à un portefeuille
actif. Son écriture interne débite le portefeuille et crédite la charge :

```text
Portefeuille        OUT  25 000
Charge (600/622...) IN   25 000
```

### Endpoints

| Méthode | Route | Rôle |
|---|---|---|
| `GET` | `/finance/categories` | Lister (`category_type`, `include_inactive`, `search`) |
| `POST` | `/finance/categories` | Créer une catégorie personnalisée |
| `PATCH` | `/finance/categories/{id}` | Renommer, coder ou désactiver |
| `DELETE` | `/finance/categories/{id}` | Supprimer une catégorie inutilisée |
| `GET` | `/finance/expenses` | Liste filtrable + synthèse |
| `POST` | `/finance/expenses` | Enregistrer une dépense |
| `GET` | `/finance/expenses/{id}` | Détail |
| `POST` | `/finance/expenses/{id}/reverse` | Contre-passation |

Filtres de dépenses : `from`, `to`, `wallet_id`, `category_id`, `status`,
`search`. La synthèse ne compte par défaut que les dépenses `POSTED`.

### Exemple

```http
POST /api/v1/finance/expenses
{
  "wallet_id": 1,
  "category_id": 3,
  "amount": 25000,
  "expense_date": "2026-11-10",
  "beneficiary": "Propriétaire",
  "payment_method": "CASH",
  "reference": "LOY-11",
  "description": "Loyer du mois de novembre",
  "justification": "Quittance n° 118",
  "idempotency_key": "expense:2026-11:loyer"
}
```

Un solde insuffisant renvoie `409 insufficient_funds` ; la contre-passation
recrédite le portefeuille et passe la dépense en `REVERSED`.

Tests : `python -m pytest backend/tests/test_finance_expenses.py -q`

## Brique 4 — factures fournisseurs

### Modèle

| Table | Rôle |
|---|---|
| `fin_supplier_invoices` | Dette fournisseur : montant initial, payé, reste à payer |
| `fin_supplier_payments` | Règlements partiels ou totaux depuis un portefeuille |

Statuts : `OPEN` → `PARTIAL` → `PAID` (ou `CANCELLED` si aucun paiement).
Invariant :

```text
outstanding_amount = original_amount − paid_amount
0 ≤ paid_amount ≤ original_amount
```

La reconnaissance d'une facture crée la dette sans toucher à la trésorerie :

```text
Charge (600/622...) IN  100 000
Dette fournisseur (401) OUT 100 000
```

Le paiement débite le portefeuille choisi :

```text
Portefeuille OUT  40 000
Dette (401)   IN   40 000
```

Le surpaiement est refusé (`409 overpayment`). Une facture déjà partiellement
payée ne peut pas être annulée : les paiements doivent d'abord être corrigés.
L'annulation d'une facture non payée contre-passe uniquement la reconnaissance
de dette (`CANCELLED`).

### Endpoints

| Méthode | Route | Rôle |
|---|---|---|
| `GET` | `/finance/supplier-invoices` | Liste filtrable + synthèse |
| `POST` | `/finance/supplier-invoices` | Saisie manuelle |
| `GET` | `/finance/supplier-invoices/{id}` | Détail |
| `PATCH` | `/finance/supplier-invoices/{id}` | Modifier les métadonnées |
| `GET` | `/finance/supplier-invoices/{id}/payments` | Historique des paiements |
| `POST` | `/finance/supplier-invoices/{id}/payments` | Paiement total/partiel |
| `POST` | `/finance/supplier-invoices/{id}/cancel` | Annuler une facture non payée |
| `POST` | `/finance/integrations/supplier-invoice` | Réception idempotente du monolithe |

Filtres de liste : `status`, `overdue`, `supplier_external_id`,
`source_module`, `from`, `to`, `search`. La synthèse ne compte que les
factures `OPEN` et `PARTIAL`.

### Intégration monolithe

```http
POST /api/v1/finance/integrations/supplier-invoice
{
  "idempotency_key": "supplier-invoice:purchases:PO-2026-77",
  "source_module": "purchases",
  "external_ref": "PO-2026-77",
  "supplier_external_id": 12,
  "supplier_name": "Laboratoire Z",
  "reference": "FF-8891",
  "original_amount": 200000,
  "issue_date": "2026-11-03",
  "due_date": "2026-12-03"
}
```

Upsert par `(source_module, external_ref)`. Une correction de montant
contre-passe l'ancienne reconnaissance puis en poste une nouvelle : les
paiements déjà enregistrés sont conservés. Si le nouveau montant est inférieur
au total déjà payé, `409 supplier_invoice_amount_below_paid`.

### Interface gérant

La sidebar regroupe désormais **tous** les écrans financiers sous l'entrée
dépliable « Gestion financière » : vue d'ensemble, crédits clients et créances
assureurs, dépenses courantes et factures fournisseurs. Aucun écran financier
n'apparaît plus au premier niveau du menu.

Tests : `python -m pytest backend/tests/test_finance_supplier_invoices.py -q`


## Brique 5 — ventes, trésorerie et créances automatiques

### Principe

Chaque vente validée en caisse est transmise au module finance au moment du
paiement (`SaleService.validate_payment`), y compris lors de la réconciliation
d'un encaissement hors ligne. Le module reçoit un instantané de **montants
finaux** : il ne recalcule ni le panier, ni la remise, ni la part assureur.

| Table | Rôle |
|---|---|
| `fin_sales` | Une ligne par vente payée : total, encaissé, crédit client, part assureur |

Invariant :

```text
paid_amount + client_credit_amount + insurance_amount = total_amount
```

Trois cas sont couverts :

- **Vente comptant** : le portefeuille correspondant au moyen de paiement est
  crédité (`WALLET IN` / produits `INCOME OUT`).
- **Vente à crédit** : aucune entrée en trésorerie ; une créance `CLIENT` est
  créée pour la part patient.
- **Vente assurance** : la part patient est encaissée dans le portefeuille et
  la part assureur devient une créance `INSURER`. Une vente assurance à crédit
  crée les deux créances (client et assureur).

Les portefeuilles sont choisis par type : `CASH` → caisse, `BANK`/`CARD` →
banque, `MOBILE_MONEY` → Mobile Money, `OTHER` → autre. Si le portefeuille
n'existe pas encore, il est créé automatiquement (« Caisse principale »,
« Banque principale »...) pour ne jamais perdre un encaissement.

L'enregistrement est idempotent sur l'identifiant de vente du monolithe : un
rejeu ne double ni la recette, ni la créance.

### Endpoints

| Méthode | Route | Rôle |
|---|---|---|
| `GET` | `/finance/sales` | Liste filtrable + synthèse (encaissé, crédit, assurance) |
| `GET` | `/finance/sales/{id}` | Détail d'une vente suivie |
| `POST` | `/sales/finance-sync` | Reprise des ventes payées existantes (gérant/admin) |

Filtres de liste : `from`, `to`, `payment_method`, `status`, `source`
(`LIVE` / `BACKFILL`), `search`.

### Reprise des ventes existantes

Après application des migrations, ouvrir **Gestion financière → Ventes** puis
cliquer sur « Récupérer les ventes ». L'opération ne traite que les ventes
`paid` absentes de `fin_sales` ; elle est rejouable sans double comptage.

Exemple attendu sur un historique de 12 ventes :

```text
Total des ventes      23 217
Déjà encaissé         16 141
Crédits clients        4 154
Part assureurs         2 922
```

Tests : `python -m pytest backend/tests/test_finance_sales.py -q`




