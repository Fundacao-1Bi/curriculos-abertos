"""Watchdog-only entry for reviewed PE receipt; admission is external."""
import json
from qa_reviewed_pe_worker import run_reviewed_pe

if __name__ == '__main__':
    print(json.dumps(run_reviewed_pe(),ensure_ascii=False,separators=(',',':')))
