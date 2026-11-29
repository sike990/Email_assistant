"""Load the existing JSON data (mock inbox, prompts, drafts) into the database.

Runs at startup and only inserts rows that are missing, so it is safe to run
repeatedly and never overwrites edits made through the API.
"""
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from api.models import Draft, Email, Prompt
from services.data_manager import load_payload

TIMESTAMP_FORMAT = "%Y-%m-%d %H:%M:%S"


def seed_database(db: Session) -> None:
    existing_emails = set(db.scalars(select(Email.id)))
    for raw in load_payload("mock_inbox.json") or []:
        if raw["id"] in existing_emails:
            continue
        email = Email(
            id=raw["id"],
            sender=raw["sender"],
            name=raw.get("name", ""),
            subject=raw.get("subject", ""),
            body=raw.get("body", ""),
            received_at=datetime.strptime(raw["timestamp"], TIMESTAMP_FORMAT),
            is_read=bool(raw.get("is_read", False)),
            action_item=raw.get("action_item") or None,
            reply=raw.get("reply") or None,
        )
        email.set_tags(raw.get("tags") or [])
        db.add(email)

    existing_prompts = set(db.scalars(select(Prompt.key)))
    for key, text in (load_payload("prompts.json") or {}).items():
        if key not in existing_prompts:
            db.add(Prompt(key=key, text=text))

    # Drafts have no stable id in the JSON file, so only import them into an empty table.
    if db.scalar(select(Draft.id).limit(1)) is None:
        for raw in load_payload("new_compose.json") or []:
            name, _, address = raw.get("recipient", "").rpartition(" | ")
            db.add(Draft(
                recipient_name=name or None,
                recipient_email=address,
                subject=raw.get("subject", ""),
                body=raw.get("body", ""),
            ))

    db.commit()
