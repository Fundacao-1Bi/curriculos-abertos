"""Watchdog-only entry for reviewed MT receipt; admission is external."""
import json
from qa_reviewed_mt_worker import run_reviewed_mt

if __name__ == '__main__':
    print(json.dumps(run_reviewed_mt(),ensure_ascii=False,separators=(',',':')))
