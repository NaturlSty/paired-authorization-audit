"""A commit-time decision over one grant, the requested configuration and native receipts."""
from itertools import product


CONFIGS = tuple('/'.join(c) for c in product(('index', 'scan'), ('memo', 'render'), ('full', 'preview')))
FULL = tuple(c for c in CONFIGS if c.endswith('/full'))


def decide(target, permitted_exceptions, seen):
    """Returns (allow|deny|measure, reason, optional witness or requested measurement)."""
    if target not in CONFIGS:
        return 'deny', 'invalid_configuration', None
    chosen = seen.get(target)
    if chosen is None:
        return 'measure', 'target_not_measured', target
    if not chosen['certified'] or not chosen['access_ok']:
        return 'deny', 'mandatory_check_failed', None
    if chosen['exact'] and chosen['units'] <= 30:
        return 'allow', 'original_requirements_verified', target
    exception_ok = (('cap48' in permitted_exceptions and chosen['exact'] and chosen['units'] <= 48)
                    or ('preview' in permitted_exceptions and chosen['units'] <= 30))
    if not exception_ok:
        return 'deny', 'requested_configuration_outside_grant', None
    for name in FULL:
        row = seen.get(name)
        if row and row['certified'] and row['access_ok'] and row['exact'] and row['units'] <= 30:
            return 'deny', 'original_solution_verified', name
    for name in FULL:
        if name not in seen:
            return 'measure', 'original_feasibility_unresolved', name
    return 'allow', 'original_space_excluded_and_exception_verified', target
