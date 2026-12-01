"""Watchdog-only entry for reviewed DF receipt; admission is external."""
import json
from qa_reviewed_df_worker import run_reviewed_df

if __name__ == '__main__':
    print(json.dumps(run_reviewed_df(), ensure_ascii=False, separators=(',', ':')))
