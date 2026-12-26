"""Backfill workspace_id and legacy_unverified status for older legacy extractions.

Revision ID: 004_legacy_extractions
Revises: 003_job_idempotency

Migration 002 only updated the latest extraction per legacy note. Databases
already at revision 002 or 003 therefore retained older pre-provenance
extractions with status='completed' and possibly NULL workspace_id.
"""
import sqlalchemy as sa
from alembic import op

revision = "004_legacy_extractions"
down_revision = "003_job_idempotency"
branch_labels = None
depends_on = None


def upgrade() -> None:
    connection = op.get_bind()
    legacy_notes = connection.execute(sa.text("""
        SELECT DISTINCT n.id, n.workspace_id, n.session_id
        FROM notes n
        JOIN note_revisions nr ON nr.note_id = n.id
        WHERE nr.creation_reason = 'legacy_import_unverified'
        ORDER BY n.id
    """)).mappings().all()

    for note in legacy_notes:
        note_id = note["id"]
        workspace_id = (
            note["workspace_id"]
            or note["session_id"]
            or f"legacy-unverified-{note_id}"
        )
        # Only update pre-provenance extractions (source_revision_id IS NULL);
        # revision-bound extractions created after migration 002 remain intact.
        connection.execute(sa.text("""
            UPDATE extractions SET
                workspace_id = COALESCE(workspace_id, :workspace_id),
                status = 'legacy_unverified'
            WHERE note_id = :note_id
              AND source_revision_id IS NULL
        """), {
            "workspace_id": workspace_id,
            "note_id": note_id,
        })


def downgrade() -> None:
    raise RuntimeError(
        "Legacy extraction backfill is intentionally irreversible; "
        "do not restore unverified extractions as completed"
    )
