"""
Adds toasts in HTMX responses via OOB-swap
"""

from flask import Response, render_template


def add_toast(response, message, category="info"):
    """
    Adds a toast (flask.flash) to a rendered template.
    Category can also be "warning" or "danger"
    """
    response = response if isinstance(response, Response) else Response(response)
    toast = render_template("toast.html", category=category, message=message)
    response.data = (response.get_data().decode("utf-8") + "\n\n" + toast).encode(
        "utf-8"
    )
    return response
