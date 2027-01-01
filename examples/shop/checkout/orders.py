"""A deliberately small, synthetic shopping example."""


def submit_order(items):
    return {"count": len(items), "state": "created"}
