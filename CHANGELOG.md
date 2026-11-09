# Changelog

Les versions suivent le [versionnage sémantique](https://semver.org/lang/fr/). À chaque release, le numéro de cette page, `pyproject.toml` et le tag git `vX.Y.Z` doivent correspondre. `scorimmo.__version__` est lu dans les métadonnées du paquet installé.

La version du SDK est distincte de `X-Scorimmo-Version`, qui date le contrat de l'API.

## [1.1.0] - 2026-11-09

### Ajouté

- Campagnes : `campaigns`, `campaign_fields`, `campaign_contacts`, dont `campaign_contacts.inject()`.
- Abonnements webhook : `webhooks` (`list`, `get`, `errors`, `create`, `update`, `delete`).
- Réception des événements `campaign_contact_updated`, `campaign_contact_closed` et `campaign_closed`.
- Authentification OAuth : classe `ScorimmoOAuth` et paramètre `oauth_client_id` de `ScorimmoClient`.
- Refresh tokens : `list_tokens()`, `delete_token()` et paramètre `token_name`.
- `ScorimmoApiError` expose `body`, `retry_after` et `get_field_errors()`.
- En-tête `User-Agent: scorimmo-python/<version>`.

### Corrigé

- `revoke_token()` envoie le Bearer exigé par l'API, qui répondait toujours 401.
- Les messages d'erreur des routes `/auth/*` et `/oauth/*` ne sont plus remplacés par le libellé HTTP.
- `scorimmo.__version__` valait `0.2.0` quelle que soit la version installée.

### Modifié

- `form.submit()` : `customer.civility` devient `customer.title`. L'ancienne clé est encore convertie par le SDK.

### Documentation

- `to_email` n'accepte qu'une seule adresse.
- Le filtre `external_lead_id` de `leads.list()` est retiré : le serveur l'ignore.
- Limite de 5 refresh tokens actifs par compte.

## [1.0.0] - 2026-09-01

Première version stable.
