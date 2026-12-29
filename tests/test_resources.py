import json
from datetime import datetime, timedelta, timezone

import httpx
import pytest
import respx

from scorimmo.client import ScorimmoApiError, ScorimmoClient
from scorimmo.webhook import ScorimmoWebhook

BASE_URL = "https://pro.scorimmo.com"
TOKENS = {"access_token": "access-abc", "refresh_token": "refresh-xyz", "token_type": "Bearer", "expires_in": 3600}


def make_client(**overrides) -> ScorimmoClient:
    kwargs = dict(email="api@agence.fr", password="secret", base_url=BASE_URL)
    kwargs.update(overrides)
    return ScorimmoClient(**kwargs)


@pytest.fixture
def api():
    with respx.mock(base_url=BASE_URL, assert_all_called=False) as router:
        router.post("/api/v2/auth/token").mock(return_value=httpx.Response(200, json=TOKENS))
        router.post("/api/v2/auth/refresh").mock(return_value=httpx.Response(200, json=TOKENS))
        yield router


def body_of(route: respx.Route) -> dict:
    return json.loads(route.calls.last.request.content)


PAGE = {"data": [], "meta": {}}


# ── Campagnes ─────────────────────────────────────────────────────────────────

def test_campaigns_list_sends_filters(api):
    route = api.get("/api/v2/campaigns").mock(return_value=httpx.Response(200, json=PAGE))
    make_client().campaigns.list(status="open", sort="start:desc")
    assert route.calls.last.request.url.params["status"] == "open"
    assert route.calls.last.request.url.params["sort"] == "start:desc"


def test_campaigns_list_rejects_unknown_status():
    with pytest.raises(ValueError, match='"status"'):
        make_client().campaigns.list(status="running")


def test_campaign_fields_uses_fields_path(api):
    route = api.get("/api/v2/campaigns/fields").mock(return_value=httpx.Response(200, json=PAGE))
    make_client().campaign_fields.list(campaign_id=12)
    assert route.called


def test_contacts_list_requires_campaign_id():
    with pytest.raises(ValueError, match="campaign_id"):
        make_client().campaign_contacts.list(status="new")


def test_contacts_list_keeps_bracket_filters(api):
    route = api.get("/api/v2/campaigns/contacts").mock(return_value=httpx.Response(200, json=PAGE))
    make_client().campaign_contacts.list(campaign_id=12, **{"last_contact_at[gte]": "2026-11-01"})
    assert "last_contact_at[gte]=2026-11-01" in str(route.calls.last.request.url)


def test_contacts_list_rejects_unknown_sub_status():
    with pytest.raises(ValueError, match='"sub_status"'):
        make_client().campaign_contacts.list(campaign_id=12, sub_status="other")


def test_contacts_list_accepts_abandoned_sub_status(api):
    route = api.get("/api/v2/campaigns/contacts").mock(return_value=httpx.Response(200, json=PAGE))
    make_client().campaign_contacts.list(campaign_id=12, sub_status="abandoned")
    assert route.calls.last.request.url.params["sub_status"] == "abandoned"


@pytest.mark.parametrize("date, sent", [
    (datetime(2026, 3, 1, 22, 30, tzinfo=timezone(timedelta(hours=-4))), "2026-03-01T22:30:00-04:00"),
    (datetime(2026, 3, 1, 22, 30, tzinfo=timezone(timedelta(hours=1))), "2026-03-01T22:30:00+01:00"),
    (datetime(2026, 3, 1, 22, 30), "2026-03-01 22:30:00"),
])
def test_since_sends_offset_of_aware_datetimes(api, date, sent):
    route = api.get("/api/v2/leads").mock(return_value=httpx.Response(200, json=PAGE))
    make_client().leads.since(date)
    assert route.calls.last.request.url.params["created_at[gte]"] == sent


def test_inject_posts_campaign_and_contacts(api):
    report = {"data": [{"index": 0, "status": "created", "id": 1}], "meta": {"received": 1, "created": 1, "rejected": 0}}
    contacts = [{"last_name": "Dupont", "phone": "0612345678"}]
    route = api.post("/api/v2/campaigns/contacts").mock(return_value=httpx.Response(201, json=report))
    assert make_client().campaign_contacts.inject(12, contacts) == report
    assert body_of(route) == {"campaign_id": 12, "contacts": contacts}


@pytest.mark.parametrize("contacts", [[], [{"last_name": "A", "phone": "0"}] * 101])
def test_inject_rejects_empty_and_oversized_batches(contacts):
    with pytest.raises(ValueError, match="between 1 and 100"):
        make_client().campaign_contacts.inject(12, contacts)


def test_inject_returns_report_when_every_contact_is_rejected(api):
    report = {
        "data": [{"index": 0, "status": "rejected", "errors": [{"field": "phone", "message": "x"}]}],
        "meta": {"received": 1, "created": 0, "rejected": 1},
    }
    api.post("/api/v2/campaigns/contacts").mock(return_value=httpx.Response(422, json=report))
    assert make_client().campaign_contacts.inject(12, [{"last_name": "A", "phone": "x"}]) == report


def test_inject_reraises_other_validation_errors(api):
    api.post("/api/v2/campaigns/contacts").mock(return_value=httpx.Response(422, json={"message": "Campaign closed"}))
    with pytest.raises(ScorimmoApiError, match="Campaign closed"):
        make_client().campaign_contacts.inject(12, [{"last_name": "A", "phone": "0612345678"}])


# ── Abonnements webhook ───────────────────────────────────────────────────────

def test_webhooks_list_rejects_unknown_sort():
    with pytest.raises(ValueError, match='"sort"'):
        make_client().webhooks.list(sort="url:asc")


def test_webhooks_errors_uses_errors_path(api):
    route = api.get("/api/v2/webhooks/errors").mock(return_value=httpx.Response(200, json=PAGE))
    make_client().webhooks.errors(status=500, page=2)
    assert route.calls.last.request.url.params["status"] == "500"


def test_webhooks_errors_validates_pagination():
    with pytest.raises(ValueError, match='"limit"'):
        make_client().webhooks.errors(limit=101)


def test_webhooks_create_posts_payload(api):
    payload = {"store_id": 3, "name": "CRM", "url": "https://crm.test/hook", "events": ["CAMPAIGN_CLOSED"]}
    route = api.post("/api/v2/webhooks").mock(return_value=httpx.Response(201, json={"id": 9}))
    assert make_client().webhooks.create(payload) == {"id": 9}
    assert body_of(route) == payload


def test_webhooks_create_requires_events():
    with pytest.raises(ValueError, match='"events"'):
        make_client().webhooks.create({"store_id": 3, "name": "CRM", "url": "https://crm.test/hook"})


def test_webhooks_update_patches(api):
    route = api.patch("/api/v2/webhooks/9").mock(return_value=httpx.Response(200, json={"id": 9}))
    make_client().webhooks.update(9, {"name": "Nouveau"})
    assert body_of(route) == {"name": "Nouveau"}


def test_webhooks_update_rejects_empty_payload():
    with pytest.raises(ValueError, match="at least one field"):
        make_client().webhooks.update(9, {})


def test_webhooks_delete_handles_empty_response(api):
    route = api.delete("/api/v2/webhooks/9").mock(return_value=httpx.Response(204))
    assert make_client().webhooks.delete(9) is None
    assert route.called


# ── Formulaires ───────────────────────────────────────────────────────────────

FORM = {"store_id": 1, "libelle_id": 2, "to_email": "a@b.fr", "origin": "Site", "message": "Bonjour"}


def test_form_converts_legacy_civility(api):
    route = api.post("/api/v2/form").mock(return_value=httpx.Response(201, json={"id": 1}))
    make_client().form.submit({**FORM, "customer": {"civility": "M.", "last_name": "Dupont"}})
    assert body_of(route)["customer"] == {"title": "M.", "last_name": "Dupont"}


def test_form_keeps_title_over_civility(api):
    route = api.post("/api/v2/form").mock(return_value=httpx.Response(201, json={"id": 1}))
    make_client().form.submit({**FORM, "customer": {"civility": "M.", "title": "Mme"}})
    assert body_of(route)["customer"] == {"title": "Mme"}


def test_form_does_not_mutate_caller_payload(api):
    api.post("/api/v2/form").mock(return_value=httpx.Response(201, json={"id": 1}))
    customer = {"civility": "M."}
    make_client().form.submit({**FORM, "customer": customer})
    assert customer == {"civility": "M."}


# ── Tokens ────────────────────────────────────────────────────────────────────

def test_token_name_is_sent_on_login(api):
    make_client(token_name="batch-nuit").get_token()
    assert body_of(api.routes[0]) == {"email": "api@agence.fr", "password": "secret", "name": "batch-nuit"}


def test_login_error_exposes_api_error_message():
    with respx.mock(base_url=BASE_URL) as router:
        router.post("/api/v2/auth/token").mock(
            return_value=httpx.Response(403, json={"code": 403, "error": "Refresh token limit reached (5)"})
        )
        with pytest.raises(ScorimmoApiError, match="limit reached") as exc:
            make_client().get_token()
    assert exc.value.status_code == 403


def test_second_factor_required_is_exposed_in_api_code():
    with respx.mock(base_url=BASE_URL) as router:
        router.post("/api/v2/auth/token").mock(
            return_value=httpx.Response(403, json={"code": 403, "error": "second_factor_required"})
        )
        with pytest.raises(ScorimmoApiError) as exc:
            make_client().get_token()
    assert exc.value.api_code == "second_factor_required"
    assert exc.value.status_code == 403


def test_revoke_token_sends_bearer(api):
    route = api.post("/api/v2/auth/revoke").mock(return_value=httpx.Response(200, json={"code": 200}))
    make_client().revoke_token()
    assert route.calls.last.request.headers["Authorization"] == "Bearer access-abc"
    assert body_of(route) == {"revoke_all": True}


def test_revoke_token_targets_rotated_token(api):
    route = api.post("/api/v2/auth/revoke").mock(return_value=httpx.Response(200, json={"code": 200}))
    ScorimmoClient(base_url=BASE_URL, refresh_token="initial").revoke_token("initial")
    assert body_of(route) == {"refresh_token": "refresh-xyz"}


def test_list_and_delete_tokens(api):
    listing = api.get("/api/v2/auth/tokens").mock(return_value=httpx.Response(200, json={"code": 200, "data": []}))
    deletion = api.delete("/api/v2/auth/tokens/7").mock(return_value=httpx.Response(200, json={"code": 200}))
    client = make_client()
    client.list_tokens()
    client.delete_token(7)
    assert listing.called and deletion.called


# ── Détail des erreurs ────────────────────────────────────────────────────────

def test_api_error_exposes_body_field_errors_and_retry_after(api):
    body = {"status": 422, "code": "UNPROCESSABLE_ENTITY", "message": "Validation failed", "errors": [{"field": "url", "message": "invalide"}]}
    api.patch("/api/v2/webhooks/1").mock(return_value=httpx.Response(422, json=body, headers={"Retry-After": "30"}))
    with pytest.raises(ScorimmoApiError) as exc:
        make_client().webhooks.update(1, {"url": "x"})
    assert exc.value.body == body
    assert exc.value.get_field_errors() == body["errors"]
    assert exc.value.retry_after == 30


# ── Événements de campagne ────────────────────────────────────────────────────

@pytest.mark.parametrize("event", ["campaign_contact_updated", "campaign_contact_closed", "campaign_closed"])
def test_campaign_events_reach_named_handler(event):
    received = []
    ScorimmoWebhook().handle({}, json.dumps({"event": event, "campaign_id": 12}), {
        event: received.append,
        "unknown": lambda e: pytest.fail("Campaign event routed to unknown handler"),
    })
    assert received[0]["campaign_id"] == 12
