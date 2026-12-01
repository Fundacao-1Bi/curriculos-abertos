"""Watchdog-only entry for reviewed RO receipt; admission is external."""
import json
from qa_reviewed_ro_worker import run_reviewed_ro

if __name__ == '__main__':
    print(json.dumps(run_reviewed_ro(), ensure_ascii=False, separators=(',', ':')))
