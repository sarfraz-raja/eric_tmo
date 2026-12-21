"""
Features under test - one switch per feature.

16-Dec-2026 | Asked by: Sarfraz A. Raja | Changed by: Vinay Gupta
Sidebar 'Test Script' (/T-Mobile/script-test/) runs the same job as 'LTE/NR Script' but with usid.test_mode = True.

  'test' -> feature runs only for jobs from the Test Script tab (main tool unchanged)
  'main' -> feature runs for all jobs (= merged to main tool)
  'off'  -> feature runs nowhere

New feature under test: add one line here and wrap the new code with  if is_on(self.usid, '<key>'):
After final: change its value to 'main'.  (Later, when cleaning up, the if-check can be removed.)
"""

FEATURES = {
    # key              : (mode,   description shown on Test Script page)
    'lte09_xml': ('test', 'lte_09_BaseLine also as XML (MOS run on node model in tool), MOS file unchanged'),
    'baseline_sheet': ('test', 'LTE baseline from sheets condition_defination / condition_parameters (in lte_09 XML only)'),
}


def is_on(usid, key: str) -> bool:
    mode = FEATURES.get(key, ('off', ''))[0]
    return mode == 'main' or (mode == 'test' and getattr(usid, 'test_mode', False))


def features_in_test() -> list:
    return [(key, desc) for key, (mode, desc) in FEATURES.items() if mode == 'test']
