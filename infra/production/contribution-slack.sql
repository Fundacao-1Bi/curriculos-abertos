BEGIN;
SET LOCAL lock_timeout = '5s';
-- Use the same advisory lock as scripts/migrate.ts.
SELECT pg_advisory_xact_lock(918273645);

CREATE TABLE IF NOT EXISTS contribution_slack_notifications (
    contribution_id uuid PRIMARY KEY REFERENCES contributions(id) ON DELETE CASCADE,
    queued_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    delivered_at timestamptz
);

ALTER TABLE contribution_slack_notifications
    ADD COLUMN IF NOT EXISTS failed_attempts integer NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS next_attempt_at timestamptz NOT NULL DEFAULT statement_timestamp();

CREATE INDEX IF NOT EXISTS contribution_slack_due
    ON contribution_slack_notifications (next_attempt_at, queued_at, contribution_id)
    WHERE delivered_at IS NULL;
DROP INDEX IF EXISTS contribution_slack_pending;

CREATE OR REPLACE FUNCTION queue_contribution_slack_notification()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    INSERT INTO contribution_slack_notifications (contribution_id) VALUES (NEW.id);
    RETURN NEW;
END;
$$;

CREATE OR REPLACE TRIGGER queue_contribution_slack_notification
    AFTER INSERT ON contributions FOR EACH ROW
    EXECUTE FUNCTION queue_contribution_slack_notification();

COMMIT;
