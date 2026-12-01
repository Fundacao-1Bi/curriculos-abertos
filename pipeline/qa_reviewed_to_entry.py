"""Watchdog child entry for an already admitted reviewed TO receipt.

The worker itself authenticates the parent lease, watchdog, workspace and
reviewed inputs. This entry does not create a lease or admit a run.
"""
import json

from qa_reviewed_to_worker import run_reviewed_to


if __name__ == '__main__':
    # The worker authenticates the parent lease, watchdog and registered child
    # before reading any corpus inputs or creating a claim.
    print(json.dumps(run_reviewed_to(), ensure_ascii=False, separators=(',', ':')))
