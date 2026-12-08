"""Regression tests for the Slack notification queue."""

from contextlib import ExitStack, redirect_stderr, redirect_stdout
import importlib.util
import io
import json
from pathlib import Path
import unittest
from unittest import mock
from uuid import UUID


SCRIPT = Path(__file__).resolve().parents[1] / "infra/production/contribution-slack.py"
SPEC = importlib.util.spec_from_file_location("contribution_slack", SCRIPT)
notifier = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(notifier)


class ContributionSlackTests(unittest.TestCase):
    def setUp(self):
        self.contexts = ExitStack()
        self.addCleanup(self.contexts.close)
        self.contexts.enter_context(mock.patch.dict(notifier.os.environ, {
            "CONTRIBUTION_SLACK_RELAY": "relay",
            "CONTRIBUTION_SLACK_ADMIN_URL": "https://example.org/admin",
        }))
        self.contexts.enter_context(mock.patch.object(notifier, "database_client", return_value=["db"]))
        self.contexts.enter_context(redirect_stdout(io.StringIO()))
        self.contexts.enter_context(redirect_stderr(io.StringIO()))

    def test_failed_item_is_deferred_and_processing_reaches_the_next_batch(self):
        protocols = [str(UUID(int=index)) for index in range(1, notifier.BATCH_SIZE + 2)]
        rows = [json.dumps({"id": protocol, "kind": "error"}) for protocol in protocols]
        first_batch = "\n".join(rows[:-1])
        deliver = self.contexts.enter_context(mock.patch.object(notifier, "deliver", side_effect=[
            RuntimeError("relay rejected the first message"),
            *([None] * notifier.BATCH_SIZE),
        ]))
        database = self.contexts.enter_context(mock.patch.object(notifier, "database_query", side_effect=[
            first_batch, *([""] * notifier.BATCH_SIZE), rows[-1], "", "",
        ]))
        self.assertEqual(notifier.main(), 0)

        self.assertEqual(deliver.call_count, len(protocols))
        for call, protocol in zip(deliver.call_args_list, protocols):
            self.assertIn(protocol, call.args[0])
        select = mock.call(["db"], notifier.PENDING, "-v", f"batch_size={notifier.BATCH_SIZE}")
        self.assertEqual(database.call_args_list, [
            select,
            mock.call(["db"], notifier.SCHEDULE_RETRY, "-v", f"protocol={protocols[0]}"),
            *[
                mock.call(["db"], notifier.MARK_DELIVERED, "-v", f"protocol={protocol}")
                for protocol in protocols[1:-1]
            ],
            select,
            mock.call(["db"], notifier.MARK_DELIVERED, "-v", f"protocol={protocols[-1]}"),
            select,
        ])


if __name__ == "__main__":
    unittest.main()
