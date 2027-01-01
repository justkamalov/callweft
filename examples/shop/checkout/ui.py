from .orders import submit_order


def on_click(items):
    return submit_order(items)
