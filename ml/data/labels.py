"""Maps GitHub label names to the three issue classes (bug, feature, question).
An issue whose labels map to more than one class, or to none, has no class and is dropped by the caller.
"""

LABEL_MAP = {
    "bug": "bug",
    "feature-request": "feature",
    "*question": "question",
    "*dev-question": "question",
}


def map_labels(label_names, label_map):
    classes = {label_map[name] for name in label_names if name in label_map}
    if len(classes) == 1:
        return classes.pop()
    return None
