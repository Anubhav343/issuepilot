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