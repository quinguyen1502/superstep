"""Sample private Storage collection and files for the public demo."""

import io
from time import time

from ..models import StorageCollection, Team, TeamMember
from ..repositories import TeamRepository, UserRepository, WorkflowRepository, WorkflowShareRepository
from ..repositories.storage_library import StorageRepository
from .access import AccessService
from .storage_library import StorageService

TEAM_ID = "demo-storage"
TEAM_NAME = "Superstep demo storage"
COLLECTION_ID = "demo-operations-docs"
COLLECTION_NAME = "Operations docs"

SAMPLE_FILES: tuple[tuple[str, str, str, bytes], ...] = (
    (
        "demo-support-playbook",
        "support-playbook.md",
        "text/markdown",
        (
            b"# Support Triage Playbook\n\n"
            b"## Response Targets\n"
            b"- Priority 1 (outage): acknowledge within 15 minutes\n"
            b"- Priority 2 (degraded): acknowledge within 1 hour\n"
            b"- Priority 3 (question): acknowledge within 4 business hours\n\n"
            b"## Escalation Checklist\n"
            b"1. Verify recent workflow run traces and error codes.\n"
            b"2. Collect correlation ID, workspace ID, and affected dataset or collection.\n"
            b"3. Route billing requests directly to the Billing queue.\n"
        ),
    ),
    (
        "demo-monthly-metrics",
        "monthly-metrics.csv",
        "text/csv",
        (
            b"month,tickets,resolved,avg_response_min,csat\n"
            b"2026-08,118,115,19,96.4\n"
            b"2026-09,134,130,17,97.1\n"
            b"2026-10,125,122,15,97.8\n"
            b"2026-11,142,140,14,98.2\n"
        ),
    ),
    (
        "demo-release-checklist",
        "release-checklist.txt",
        "text/plain",
        (
            b"Superstep Demo Release Checklist\n"
            b"================================\n"
            b"[x] Verify health and readiness endpoints\n"
            b"[x] Confirm offline mock responses for English and Vietnamese\n"
            b"[x] Validate read-only sample datasets and Storage previews\n"
            b"[ ] Review weekly metrics in monthly-metrics.csv\n"
        ),
    ),
    (
        "demo-routing-rules",
        "routing-rules.json",
        "application/json",
        (
            b'{\n'
            b'  "default_queue": "Support",\n'
            b'  "sla_minutes": {\n'
            b'    "urgent": 15,\n'
            b'    "normal": 240\n'
            b'  },\n'
            b'  "queues": [\n'
            b'    {"keyword": "invoice", "team": "Billing"},\n'
            b'    {"keyword": "vpn", "team": "Infrastructure"}\n'
            b'  ]\n'
            b'}\n'
        ),
    ),
)


def seed(db, owner: str) -> None:
    """Create the shared read-only demo Storage collection and sample files idempotently."""
    teams = TeamRepository(db)
    now = time()
    if teams.get(TEAM_ID) is None:
        teams.save(Team(id=TEAM_ID, name=TEAM_NAME, created=now, created_by=owner))
    teams.add_member(TeamMember(team_id=TEAM_ID, user_id=owner, added=now))

    repo = StorageRepository(db)
    if repo.collection(owner, COLLECTION_ID) is None:
        repo.create_collection(
            StorageCollection(
                id=COLLECTION_ID,
                owner_id=None,
                team_id=TEAM_ID,
                name=COLLECTION_NAME,
                name_key=COLLECTION_NAME.casefold(),
                created=now,
            )
        )

    existing = {row.name_key for row in repo.files(COLLECTION_ID, "", 100, 0)}
    users = UserRepository(db)
    access = AccessService(users, WorkflowRepository(db), WorkflowShareRepository(db), teams)
    storage = StorageService(repo, access)
    for upload_key, name, content_type, payload in SAMPLE_FILES:
        if name.casefold() in existing:
            continue
        storage.upload(owner, COLLECTION_ID, name, content_type, io.BytesIO(payload), upload_key)


def share(db, visitor_ids: list[str], now: float) -> None:
    """Grant demo visitors membership to the read-only demo Storage team."""
    teams = TeamRepository(db)
    if teams.get(TEAM_ID) is None:
        return
    for uid in visitor_ids:
        teams.add_member(TeamMember(team_id=TEAM_ID, user_id=uid, added=now))
