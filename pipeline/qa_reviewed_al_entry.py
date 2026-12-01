"""Watchdog-only entry for reviewed AL receipt; admission is external."""
import json
from qa_reviewed_al_worker import run_reviewed_al

if __name__ == "__main__":
    print(json.dumps(run_reviewed_al(), ensure_ascii=False, separators=(",", ":")))
