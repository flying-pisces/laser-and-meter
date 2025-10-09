from flask import flash, redirect, render_template, request, url_for
from maskhub import models
from maskhub.entities.attachment.search import Search
from urllib.parse import parse_qs, urlparse


MAX_ATTACHMENTS_PER_BULK_DELETE = 1000


def search_lookup():
    request_url = urlparse(request.referrer)
    query_dict = parse_qs(request_url.query)

    if not query_dict:
        flash("Did not provide a search criteria.", category="warning")
        return redirect(request.referrer)

    search_context = Search()
    search_string = query_dict["search"][0]
    options = search_context.parse_options(False, search=search_string)
    query = search_context.query_with_metadata(options)["query"]

    num_items = query.with_entities(models.Attachment.id).count()
    if num_items == 0:
        flash("Did not find any attachment with the search criteria provided.", category="warning")
        return redirect(request.referrer)
    elif num_items > MAX_ATTACHMENTS_PER_BULK_DELETE:
        flash(f"Found more than {MAX_ATTACHMENTS_PER_BULK_DELETE} attachments. MaskHub is too scared to delete them.",
              category="warning")
        return redirect(request.referrer)
    else:
        attachment_ids = {attachment.id for attachment in query.all()}
        if not request.referrer:
            return attachment_ids
        return render_template("attachment/confirm_search_delete.html", ids=attachment_ids)


def bulk_delete():
    attachment_ids = [int(i) for i in request.form.getlist("attachment_ids")]
    try:
        (
            models.db.session.query(models.Attachment)
            .filter(models.Attachment.id.in_(attachment_ids))
            .delete(synchronize_session='fetch')
        )
        models.db.session.commit()
        flash(f"Successfully deleted the attachments {attachment_ids}.")
    except Exception as e:
        models.db.session.rollback()
        flash(f"An error occurred when deleting the attachments: {str(e)}.", category="danger")

    return redirect(url_for("frontend.attachment_search"))
