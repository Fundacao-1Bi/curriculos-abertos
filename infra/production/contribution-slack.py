"""Deliver committed Currículos Abertos suggestions to the production Slack relay."""

import base64
import json
import os
from pathlib import Path
import subprocess
import sys
from time import monotonic

SHARED = Path("/opt/curriculos/shared")
BATCH_SIZE = 20
# Leave room for the current delivery and database write before systemd's 120s timeout.
RUN_BUDGET_SECONDS = 70
CATEGORIES = {
    "error": "Erro em um registro",
    "source": "Sugestão de fonte",
    "relation": "Correspondência entre aprendizagens",
}
PENDING = """
SELECT json_build_object('id', n.contribution_id, 'kind', c.kind)
FROM contribution_slack_notifications n
JOIN contributions c ON c.id = n.contribution_id
WHERE n.delivered_at IS NULL AND n.next_attempt_at <= statement_timestamp()
ORDER BY n.next_attempt_at, n.queued_at, n.contribution_id
LIMIT :batch_size;
"""
MARK_DELIVERED = """
UPDATE contribution_slack_notifications SET delivered_at = clock_timestamp()
WHERE contribution_id = :'protocol'::uuid AND delivered_at IS NULL;
"""
SCHEDULE_RETRY = """
UPDATE contribution_slack_notifications
SET next_attempt_at = statement_timestamp()
    + LEAST(30 * (1 << LEAST(failed_attempts, 6)), 1800) * interval '1 second',
    failed_attempts = failed_attempts + 1
WHERE contribution_id = :'protocol'::uuid AND delivered_at IS NULL;
"""


def database_client():
    code, settings, _ = (SHARED / "active").read_text().splitlines()
    return [
        "docker", "compose", "--project-name", "curriculos-production",
        "--env-file", str(SHARED / ".env"), "--env-file", settings,
        "-f", f"{code}/compose.yaml", "-f", f"{code}/infra/production/compose.host.yaml",
        "exec", "-T", "db", "sh", "-ec",
        'exec psql -XAtq -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" "$@"',
        "psql",
    ]


def database_query(client, sql, *parameters):
    result = subprocess.run(
        [*client, *parameters], input=sql, capture_output=True, check=True, text=True, timeout=10,
    )
    return result.stdout


def slack_message(contribution, admin_url):
    return (
        "*Currículos Abertos · Nova sugestão de correção*\n"
        f"Categoria: {CATEGORIES[contribution['kind']]}\n"
        f"Protocolo: `{contribution['id']}`\n"
        f"<{admin_url}|Abrir contribuições no painel>"
    )


def deliver(message, relay):
    event = json.dumps({"Records": [{"Sns": {"Message": message}}]}, ensure_ascii=False)
    result = subprocess.run(
        [
            "aws", "lambda", "invoke", "--function-name", relay,
            "--invocation-type", "RequestResponse", "--log-type", "Tail",
            "--cli-binary-format", "raw-in-base64-out", "--payload", event,
            "--cli-connect-timeout", "5", "--cli-read-timeout", "25",
            "--no-cli-pager", "--output", "json", "/dev/null",
        ],
        capture_output=True, check=True, text=True, timeout=32,
    )
    reply = json.loads(result.stdout)
    if not isinstance(reply, dict) or not isinstance(reply.get("LogResult"), str):
        raise RuntimeError("O relay não retornou um registro de entrega.")
    log = base64.b64decode(reply["LogResult"], validate=True).decode("utf-8", errors="replace")
    # The existing relay catches errors, so a successful Lambda invocation alone
    # does not establish delivery. This line is emitted after Slack returns "ok".
    if reply.get("FunctionError") or reply.get("StatusCode") != 200 or not any(
        line.rstrip().endswith("\tMessage sent to Slack.") for line in log.splitlines()
    ):
        raise RuntimeError("O relay não confirmou o recebimento pelo Slack.")


def main():
    relay = os.environ["CONTRIBUTION_SLACK_RELAY"]
    admin_url = os.environ["CONTRIBUTION_SLACK_ADMIN_URL"]
    client = database_client()
    deadline = monotonic() + RUN_BUDGET_SECONDS
    while monotonic() < deadline:
        rows = database_query(client, PENDING, "-v", f"batch_size={BATCH_SIZE}").splitlines()
        if not rows:
            break
        for row in rows:
            if monotonic() >= deadline:
                return 0
            contribution = json.loads(row)
            protocol = contribution["id"]
            message = slack_message(contribution, admin_url)
            try:
                deliver(message, relay)
            except (subprocess.SubprocessError, RuntimeError, ValueError) as error:
                database_query(client, SCHEDULE_RETRY, "-v", f"protocol={protocol}")
                print(f"Protocolo {protocol}: nova tentativa agendada ({error}).", file=sys.stderr)
                continue
            database_query(client, MARK_DELIVERED, "-v", f"protocol={protocol}")
            print(f"Slack confirmou o protocolo {protocol}.", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
