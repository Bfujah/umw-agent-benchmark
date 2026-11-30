import sys
from pathlib import Path

# eval_harness_v053.py lives in the scripts/ subfolder, so add it to the
# import path before importing (this file sits in the project root).
sys.path.insert(0, str(Path(__file__).parent / "scripts"))

import eval_harness_v053 as h

class FakeState:
    dataset_dir = Path(r'<DATA_ROOT>\UMW_Code\Dataset')

state = FakeState()
tasks = h._build_complexity_tier3_tasks(state, None)
print(f'Loaded {len(tasks)} tasks')
print()
print('First 3 tasks:')
for t in tasks[:3]:
    print(f'  {t.task_id}')
    print(f'    prompt starts: {t.question[:100]}...')
print()
print('Last 3 tasks:')
for t in tasks[-3:]:
    print(f'  {t.task_id}')
    print(f'    prompt starts: {t.question[:100]}...')
