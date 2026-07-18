"""Tests for MetaEndpoints — edges hang off the account node, fields are declared."""

from __future__ import annotations

from app.integrations.meta.endpoints import MetaEndpoints, MetaResource


def _endpoints() -> MetaEndpoints:
    return MetaEndpoints("v19.0", "act_1234567890")


def test_account_level_edges() -> None:
    e = _endpoints()
    assert e.campaigns == "/act_1234567890/campaigns"
    assert e.adsets == "/act_1234567890/adsets"
    assert e.ads == "/act_1234567890/ads"
    assert e.insights == "/act_1234567890/insights"


def test_node_level_edges() -> None:
    e = _endpoints()
    assert e.campaign_insights("23851234567890") == "/23851234567890/insights"
    assert e.campaign_adsets("23851234567890") == "/23851234567890/adsets"
    assert e.adset_ads("23851230000001") == "/23851230000001/ads"


def test_top_level_paths_cover_every_resource() -> None:
    paths = _endpoints().top_level_paths()
    assert set(paths) == {"campaigns", "adsets", "ads", "insights"}
    assert all("act_1234567890" in path for path in paths.values())


def test_default_fields_are_declared_for_every_resource() -> None:
    e = _endpoints()
    for resource in MetaResource:
        fields = e.default_fields(resource)
        assert isinstance(fields, tuple)
        assert "id" in fields or "campaign_id" in fields  # every edge selects an identity field


def test_insight_fields_include_the_columns_raw_needs() -> None:
    fields = _endpoints().default_fields(MetaResource.INSIGHTS)
    for column in ("spend", "impressions", "clicks", "reach", "actions", "date_start"):
        assert column in fields


def test_exposes_version_and_account() -> None:
    e = _endpoints()
    assert e.api_version == "v19.0"
    assert e.account_edge == "act_1234567890"
