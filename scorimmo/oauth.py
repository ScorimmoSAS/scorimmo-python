"""Flux OAuth 2.1 ``authorization_code`` + PKCE de l'API Scorimmo v2."""
from __future__ import annotations

import base64
import hashlib
import secrets
from typing import Any, Iterable
from urllib.parse import quote, urlencode

import httpx

from ._version import USER_AGENT
from .client import ScorimmoApiError


class ScorimmoOAuth:
    """
    Flux OAuth 2.1 ``authorization_code`` + PKCE de l'API Scorimmo v2 (RFC 6749 / RFC 7636).

    Destiné aux outils tiers qui agissent pour le compte d'un utilisateur sans manipuler son
    mot de passe. Le client OAuth est public : aucun ``client_secret``, la sécurité de
    l'échange repose sur PKCE. Ces endpoints ne demandent pas d'authentification, d'où une
    classe distincte de :class:`scorimmo.client.ScorimmoClient`, qui exige des identifiants
    à la construction.

    Endpoints couverts :

      * POST /api/v2/oauth/register    → :meth:`register`
      * GET  /api/v2/oauth/authorize   → :meth:`authorization_url` (à ouvrir dans le navigateur de l'utilisateur)
      * POST /api/v2/oauth/token       → :meth:`exchange_code`
      * POST /api/v2/oauth/revoke      → :meth:`revoke`

    Une fois les tokens obtenus, le client API prend le relais et renouvelle lui-même
    l'access token ::

        client = ScorimmoClient(refresh_token=tokens["refresh_token"], oauth_client_id=client_id)
    """

    def __init__(
        self,
        base_url: str = "https://pro.scorimmo.com",
        *,
        timeout: float = 25.0,
        http_client: httpx.Client | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._http = http_client or httpx.Client(
            base_url=self._base_url,
            timeout=timeout,
            headers={"Content-Type": "application/json", "Accept": "application/json", "User-Agent": USER_AGENT},
        )

    @staticmethod
    def generate_pkce() -> dict[str, str]:
        """
        Génère un couple PKCE. Conserver ``code_verifier`` côté serveur jusqu'à
        :meth:`exchange_code`, ne transmettre que ``code_challenge`` à :meth:`authorization_url`.

        :returns: ``{"code_verifier": ..., "code_challenge": ...}``.
        """
        verifier = secrets.token_urlsafe(48)
        digest = hashlib.sha256(verifier.encode("ascii")).digest()
        return {
            "code_verifier": verifier,
            "code_challenge": base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii"),
        }

    @staticmethod
    def generate_state() -> str:
        """
        Génère une valeur ``state`` à conserver en session, puis à comparer via
        :func:`secrets.compare_digest` à celle reçue sur le ``redirect_uri``, pour se prémunir
        du CSRF.
        """
        return secrets.token_hex(16)

    def register(self, redirect_uris: Iterable[str], client_name: str | None = None) -> dict[str, Any]:
        """
        Enregistre l'outil comme client OAuth. À faire une seule fois par outil, pas par utilisateur.

        Hors localhost, seuls les hôtes autorisés par Scorimmo sont acceptés, en https. Les
        adresses refusées sont retirées sans erreur : comparer ``redirect_uris`` de la réponse
        à la demande.

        :param redirect_uris: URL de callback de l'outil.
        :param client_name:   Nom affiché sur l'écran de consentement (60 caractères max).
        :raises ValueError:       Si ``redirect_uris`` est vide.
        :raises ScorimmoApiError: 400 si aucune adresse n'est acceptable (``invalid_redirect_uri``).
        """
        uris = list(redirect_uris)
        if not uris:
            raise ValueError("register() requires at least one redirect URI")

        body: dict[str, Any] = {"redirect_uris": uris}
        if client_name is not None:
            body["client_name"] = client_name
        return self._post("/api/v2/oauth/register", body)

    def authorization_url(self, client_id: str, redirect_uri: str, code_challenge: str, state: str) -> str:
        """
        Construit l'URL de consentement vers laquelle rediriger le navigateur de l'utilisateur.

        Après validation, Scorimmo redirige vers ``redirect_uri`` avec ``?code=...&state=...``,
        ou ``?error=...&error_description=...&state=...`` en cas de refus.

        :param redirect_uri: Strictement identique à l'une des URL enregistrées.
        """
        query = urlencode(
            {
                "client_id": client_id,
                "redirect_uri": redirect_uri,
                "state": state,
                "code_challenge": code_challenge,
                "code_challenge_method": "S256",
            },
            quote_via=quote,
        )
        return f"{self._base_url}/api/v2/oauth/authorize?{query}"

    def exchange_code(self, code: str, code_verifier: str, redirect_uri: str, client_id: str) -> dict[str, Any]:
        """
        Échange le code reçu sur le ``redirect_uri`` contre une paire de tokens. À appeler
        depuis le backend : le code est à usage unique et expire au bout de 60 secondes.

        Le refresh token retourné tourne à chaque renouvellement. Présenter à nouveau un token
        déjà remplacé révoque toute la chaîne : l'utilisateur devra autoriser l'outil à nouveau.

        :param redirect_uri: Strictement identique à celui passé à :meth:`authorization_url`.
        :returns: ``{access_token, token_type, expires_in, refresh_token, scope}``.
        :raises ScorimmoApiError: 400 (``invalid_grant``, ``invalid_client``) ou 403
                                  (``access_denied``), exposés dans ``api_code``.
        """
        return self._post(
            "/api/v2/oauth/token",
            {
                "grant_type": "authorization_code",
                "code": code,
                "code_verifier": code_verifier,
                "redirect_uri": redirect_uri,
                "client_id": client_id,
            },
        )

    def revoke(self, refresh_token: str) -> None:
        """
        Révoque un refresh token OAuth (RFC 7009). L'API répond 200 même si le token est
        inconnu ; l'access token déjà émis reste valable jusqu'à son expiration.

        :raises ScorimmoApiError: Erreur HTTP ou réseau.
        """
        self._post("/api/v2/oauth/revoke", {"token": refresh_token})

    def close(self) -> None:
        """Ferme le client HTTP sous-jacent."""
        self._http.close()

    def __enter__(self) -> "ScorimmoOAuth":
        return self

    def __exit__(self, *exc: Any) -> None:
        self.close()

    def _post(self, path: str, body: dict[str, Any]) -> dict[str, Any]:
        try:
            response = self._http.post(path, json=body)
        except httpx.RequestError as e:
            raise ScorimmoApiError(f"HTTP error: {e}", status_code=0) from e

        status = response.status_code

        try:
            data = response.json() if response.content else {}
        except ValueError:
            data = {}
        if not isinstance(data, dict):
            data = {}

        if status < 200 or status >= 300:
            raise ScorimmoApiError(
                data.get("error_description") or data.get("error") or f"HTTP {status}",
                status_code=status,
                api_code=data.get("error"),
                body=data,
            )

        return data
