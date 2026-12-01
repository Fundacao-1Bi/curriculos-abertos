"""Pure reference checks for a PB source-level portability diagnostic."""


def external_parent_ids(raw_parent_ids, replacements, effective_target_ids):
    parents = set(raw_parent_ids)
    for item in replacements:
        if not isinstance(item, dict):
            raise ValueError('Invalid replacement')
        parent = item.get('parent_id')
        if parent is not None:
            if not isinstance(parent, str) or not parent:
                raise ValueError('Invalid replacement parent')
            parents.add(parent)
    if any(not isinstance(parent, str) or not parent for parent in parents):
        raise ValueError('Invalid raw parent')
    return parents - set(effective_target_ids)
