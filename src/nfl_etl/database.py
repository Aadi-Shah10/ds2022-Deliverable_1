"""Optional database load: save the team summary to MongoDB Atlas.

Credentials are read from environment variables (see .env.example); nothing is
stored in the code or the image. If MONGODB_ATLAS_URL is not set, the database
step is skipped and the pipeline only writes files.

Environment variables:
    MONGODB_ATLAS_URL   cluster address, e.g. mongodb+srv://cluster0.abcde.mongodb.net
    MONGODB_ATLAS_USER  database user
    MONGODB_ATLAS_PWD   database user's password
    MONGODB_DATABASE    database name   (default: nfl)
    MONGODB_COLLECTION  collection name (default: team_offense)
"""

import os
from datetime import datetime, timezone

import pandas as pd
from pymongo import MongoClient, ReplaceOne

DEFAULT_DATABASE = "nfl"
DEFAULT_COLLECTION = "team_offense"


def get_atlas_settings(env: dict | None = None) -> dict | None:
    """Return the MongoDB settings from the environment, or None if not configured.

    Raises:
        ValueError: if MONGODB_ATLAS_URL is set but the user or password is missing.
    """
    env = os.environ if env is None else env
    url = env.get("MONGODB_ATLAS_URL", "").strip()
    if not url:
        return None
    user, password = env.get("MONGODB_ATLAS_USER", ""), env.get("MONGODB_ATLAS_PWD", "")
    if not user or not password:
        raise ValueError("MONGODB_ATLAS_URL is set, so MONGODB_ATLAS_USER and "
                         "MONGODB_ATLAS_PWD must be set too")
    return {
        "url": url,
        "user": user,
        "password": password,
        "database": env.get("MONGODB_DATABASE") or DEFAULT_DATABASE,
        "collection": env.get("MONGODB_COLLECTION") or DEFAULT_COLLECTION,
    }


def summary_to_documents(summary: pd.DataFrame, source: str) -> list[dict]:
    """Convert the summary table into one MongoDB document per team.

    Each document holds the summary fields as plain Python numbers, plus the
    input file it came from (``source``) and the load time (``loaded_at``, UTC).
    """
    loaded_at = datetime.now(timezone.utc)
    documents = []
    for record in summary.to_dict(orient="records"):
        doc = {key: (value.item() if hasattr(value, "item") else value)
               for key, value in record.items()}
        doc["source"] = source
        doc["loaded_at"] = loaded_at
        documents.append(doc)
    return documents


def write_documents(collection, documents: list[dict]) -> int:
    """Upsert documents into ``collection``, keyed by (source, team).

    Running the pipeline again on the same input replaces the previous
    documents instead of adding duplicates. Returns the number of documents written.
    """
    if not documents:
        return 0
    operations = [
        ReplaceOne({"source": doc["source"], "team": doc["team"]}, doc, upsert=True)
        for doc in documents
    ]
    result = collection.bulk_write(operations)
    # New documents are 'upserted'; documents that replace an earlier run are 'matched'.
    return result.upserted_count + result.matched_count


def load_to_mongodb(summary: pd.DataFrame, source: str, settings: dict) -> int:
    """Connect to Atlas, write the summary, and close the connection.

    Returns the number of documents written.
    """
    client = MongoClient(
        settings["url"],
        username=settings["user"],
        password=settings["password"],
        serverSelectionTimeoutMS=10000,  # fail after 10 s instead of 30 s
    )
    try:
        collection = client[settings["database"]][settings["collection"]]
        return write_documents(collection, summary_to_documents(summary, source))
    finally:
        client.close()
