# Changelog

Les versions suivent le [versionnage sémantique](https://semver.org/lang/fr/). À chaque release, le numéro de cette page, `pyproject.toml` et le tag git `vX.Y.Z` doivent correspondre. `scorimmo.__version__` est lu dans les métadonnées du paquet installé.

La version du SDK est distincte de `X-Scorimmo-Version`, qui date le contrat de l'API.

## [1.2.1] - 2026-12-29

### Corrigé

- Les threads qui partagent un `ScorimmoClient` attendent un seul renouvellement de token. Chacun lançait le sien, ce qui pouvait révoquer la chaîne OAuth ou, par email/password, atteindre la limite de 5 refresh tokens.
- `ScorimmoWebhook` lève `WebhookAuthError` sur une signature non ASCII et `WebhookValidationError` sur un corps non UTF-8, au lieu d'une exception non gérée (500).

## [1.2.0] - 2026-12-29

### Ajouté

- Sous-statut `abandoned` des contacts de campagne, que `campaign_contacts.list()` refusait.
- `ScorimmoApiError.api_code` vaut `second_factor_required` quand le compte est soumis à la double authentification (403).

### Corrigé

- `leads.since()` envoie les `datetime` avec `tzinfo` accompagnés de leur offset. Sans lui, l'API lit la date dans le fuseau du compte, ce qui pouvait faire manquer des leads. Pour partir du début d'un jour, passez une chaîne `"2026-06-01"`. Un `datetime` sans `tzinfo` est envoyé comme avant.

### Documentation

- Webhooks v3 : payloads de la v2, avec des dates ISO 8601 avec offset.
- `customer.title` de `form.submit()` accepte aussi `mr`, `mrs`, `Mr` et `Mrs`.

### Changements de l'API à prendre en compte

- `leads.update()` sur un lead clôturé, ou en attente de validation de perte, répond 409 (`CONFLICT`) au lieu de 400.
- Les téléphones sont renvoyés en E.164 (`+33612345678`), dans l'API comme dans les webhooks v2 et v3.
- Les filtres de date portent sur des jours du fuseau du compte API, et non plus toujours d'Europe/Paris.
- `transfered` peut valoir `None` (aucune tentative de transfert).
- Les comptes soumis à la double authentification doivent passer par OAuth.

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
