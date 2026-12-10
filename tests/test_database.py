"""Tests for the optional MongoDB load (no database connection needed).

A small fake collection records what the pipeline would send to MongoDB, so the
tests check the documents and the upsert logic without network access or credentials.
"""

import numpy as np
import pandas as pd
import pytest

from nfl_etl.database import get_atlas_settings, summary_to_documents, write_documents
from nfl_etl.extract import extract
from nfl_etl.transform import transform

from test_pipeline import FIXTURE


class FakeBulkResult:
    def __init__(self, upserted, matched):
        self.upserted_count, self.matched_count = upserted, matched


class FakeCollection:
    """Stands in for a pymongo collection: stores the operations it receives."""

    def __init__(self):
        self.operations = []

    def bulk_write(self, operations):
        self.operations = operations
        return FakeBulkResult(upserted=len(operations), matched=0)


def test_settings_are_none_when_mongodb_url_not_set():
    """Without MONGODB_ATLAS_URL the database step is skipped (settings is None)."""
    assert get_atlas_settings({}) is None
    assert get_atlas_settings({"MONGODB_ATLAS_URL": "  "}) is None


def test_settings_read_from_environment_with_defaults():
    """URL, user and password come from the environment; db/collection have defaults."""
    env = {"MONGODB_ATLAS_URL": "mongodb+srv://example.net",
           "MONGODB_ATLAS_USER": "u", "MONGODB_ATLAS_PWD": "p"}
    assert get_atlas_settings(env) == {
        "url": "mongodb+srv://example.net", "user": "u", "password": "p",
        "database": "nfl", "collection": "team_offense",
    }


def test_settings_missing_password_raises_clear_error():
    """A URL without user/password is a configuration error, not a silent skip."""
    with pytest.raises(ValueError, match="MONGODB_ATLAS_PWD"):
        get_atlas_settings({"MONGODB_ATLAS_URL": "mongodb+srv://example.net",
                            "MONGODB_ATLAS_USER": "u"})


def test_summary_becomes_one_document_per_team_with_plain_values():
    """The fixture summary gives two documents with the same values as the CSV."""
    summary, _, _ = transform(extract(FIXTURE))
    docs = summary_to_documents(summary, source="plays_small.csv")

    assert [d["team"] for d in docs] == ["AAA", "BBB"]
    aaa = docs[0]
    assert aaa["plays"] == 3 and aaa["epa_per_play"] == 0.733
    assert aaa["source"] == "plays_small.csv" and "loaded_at" in aaa
    # numpy numbers are converted so pymongo can store them
    assert not any(isinstance(v, np.generic) for v in aaa.values())


def test_write_documents_upserts_by_source_and_team():
    """Each team becomes one ReplaceOne(upsert=True) keyed by source and team."""
    docs = summary_to_documents(pd.DataFrame({"team": ["AAA", "BBB"], "plays": [3, 2]}),
                                source="s.csv")
    collection = FakeCollection()

    written = write_documents(collection, docs)

    assert written == 2
    filters = [op._filter for op in collection.operations]
    assert filters == [{"source": "s.csv", "team": "AAA"}, {"source": "s.csv", "team": "BBB"}]
    assert all(op._upsert for op in collection.operations)


def test_write_documents_with_no_rows_writes_nothing():
    """An empty summary does not call the database."""
    assert write_documents(FakeCollection(), []) == 0
