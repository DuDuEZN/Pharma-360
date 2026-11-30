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
└── services/
    ├── errors.py        # erreurs métier (le routeur traduit en HTTP)
    ├── idempotency.py   # clé unique + empreinte du payload
    ├── ledger.py        # journal équilibré, verrous, contre-passation
    ├── wallets.py       # portefeuilles, ajustements, journal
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
