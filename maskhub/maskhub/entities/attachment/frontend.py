from flask import flash, redirect, request, render_template, url_for, current_app
from maskhub import models
from maskhub.core.frontend import cards, crud, tabs, ModelBlueprints
from maskhub.core.frontend.filters import is_image_format
from maskhub.entities.attachment.forms import AttachmentUploadForm, AttachmentEditForm
from maskhub.entities.attachment.crud import (
    create_attachments,
    edit_attachment,
    delete_attachment,
    download_attachment,
)
from maskhub.entities.attachment.search_delete import search_lookup, bulk_delete
from maskhub.entities.attachment.parse import (
    attempt_to_load_csv_data,
    attempt_to_load_json_data,
    get_attachment_file,
    get_image,
)
from werkzeug.routing import BuildError


MAX_VISIBLE_SIZE = 1024 * 1024 * 5


class Blueprints(ModelBlueprints):
    def init(bp):
        bp.add_url_rule(
            "/attachments/<int:attachment_id>/download_file",
            endpoint="attachment_download_file",
            view_func=download_attachment,
            methods=["GET"],
        )
        bp.add_url_rule(
            "/attachments/<int:attachment_id>/delete",
            endpoint="attachment_delete",
            view_func=delete_attachment,
            methods=["POST"],
        )
        bp.add_url_rule(
            "/attachments/<int:attachment_id>/get_image",
            endpoint="attachment_get_image",
            view_func=get_image,
            methods=["GET"],
        )
        bp.add_url_rule(
            "/attachments/search_lookup",
            endpoint="attachments_search_lookup",
            view_func=search_lookup,
            methods=["GET"],
        )
        bp.add_url_rule(
            "/attachments/bulk_delete",
            endpoint="attachments_bulk_delete",
            view_func=bulk_delete,
            methods=["POST"],
        )
        bp.add_crud_class(AttachmentCrud)


class AttachmentCrud(crud.Crud):
    model = models.Attachment
    downloadable = False
    attachments = False
    button_template = "attachment/buttons.html"
    form = AttachmentUploadForm

    def create_populated_object(self, form):
        attachment = create_attachments()
        return attachment

    def new(self):
        form = self.form()
        if request.method == "POST" and form.validate():
            try:
                obj = self.create_populated_object(form)
                flash(f"Uploaded attachments to {obj[0].target_model_name} # {obj[0].target_model_id}.")
                # If attachment is not created on a model instance (using new link on search), go back to search.
                if not request.args:
                    return redirect(url_for("frontend.attachment_search"))
                # Else, go to the model instance attachments tab.
                else:
                    return redirect(
                        url_for(
                            f"frontend.{obj[0].target_model_name}_attachments",
                            **{f"{obj[0].target_model_name}_id": obj[0].target_model_id},
                        )
                    )
            except Exception as e:
                models.db.session.rollback()
                flash(f"Error uploading attachment(s): {str(e)}")
                return render_template(self.new_template, form=form, crud=self)

        return self.render_form_template_with_hidden_fields(form=form)

    def get_tabs(self):
        yield AttachmentOverviewTab()
        yield tabs.BasicTab("metadata", "Metadata", icon="fas fa-tags")
        yield AnalysesTab()
        yield AttachmentEditTab(form=AttachmentEditForm)


class AttachmentOverviewTab(tabs.OverviewTab):
    template = "attachment/overview.html"

    def get_cards(self):
        yield AttachmentOverviewCard()
        yield cards.Card(template="attachment/size_render_error_alert.html")
        yield AttachmentImageCard()
        yield AttachmentJSONCard()
        yield AttachmentHTMLCard()
        yield AttachmentCSVCard()


class AttachmentOverviewCard(cards.Card):
    template = "attachment/overview.html"

    def load(self, attachment):
        try:
            target_model_name = attachment.target_model_name
            target_model_id = attachment.target_model_id
            model_instance_url = url_for(
                f"frontend.{target_model_name}",
                **{f"{target_model_name}_id": target_model_id},
            )
            model = models.LOOKUP.get(attachment.target_model_name)
            target_object = models.db.session.query(model).get(target_model_id)
            search = current_app.search.get(target_model_name)
            preview_template = search.preview_template
            extra_data = search.load_extra_data([target_object])
        except BuildError:
            model_instance_url = None

        return dict(
            target_object=target_object,
            preview_template=preview_template,
            model_instance_url=model_instance_url,
            **extra_data,
        )


class AttachmentImageCard(cards.Card):
    template = "attachment/image_card.html"

    def is_visible(self, attachment, **kwargs):
        return is_image_format(attachment.extension)


class AttachmentHTMLCard(cards.Card):
    template = "attachment/html_card.html"

    def is_visible(self, attachment, **kwargs):
        return attachment.extension == ".html"

    def load(self, attachment):
        return {"html_data": get_attachment_file(attachment.path).read()}


class AttachmentJSONCard(cards.Card):
    template = "attachment/json_card.html"

    def is_visible(self, attachment, **kwargs):
        return attachment.extension == ".json" and attachment.size <= MAX_VISIBLE_SIZE

    def load(self, attachment):
        return attempt_to_load_json_data(attachment)


class AttachmentCSVCard(cards.Card):
    template = "attachment/csv_card.html"

    def is_visible(self, attachment, **kwargs):
        return attachment.extension == ".csv" and attachment.size <= MAX_VISIBLE_SIZE

    def load(self, attachment):
        return attempt_to_load_csv_data(attachment)


class AttachmentEditTab(tabs.EditTab):
    def get_cards(self):
        yield AttachmentEditCard(form=self.form)


class AttachmentEditCard(cards.EditCard):
    def action(self, attachment, form, *args, **kwargs):
        try:
            edit_attachment(attachment.id)
        except Exception as e:
            models.db.session.rollback()
            flash(f"Failed updating attachment: {str(e)}", category="warning")
            return redirect(request.referrer)

        if request.files.get("file_"):
            flash(f"Successfully updated attachment #{attachment.id} attributes with a file upload.")
        else:
            flash(f"Successfully updated attachment #{attachment.id} attributes. A new file was not uploaded.")
        return redirect(url_for("frontend.attachment", attachment_id=attachment.id))


class AnalysesScrollCard(cards.InfiniteScrollCard):
    name = "Attachment Analyses"

    def query(self, attachment):
        return get_latest_attachment_analysis_query(attachment)


class AnalysesTab(tabs.InfiniteScrollTab):
    target_model = models.Analysis

    def get_cards(self):
        yield AnalysesScrollCard(target_model=self.target_model)

    def count(self, attachment):
        return get_latest_attachment_analysis_query(attachment).count()


def get_latest_attachment_analysis_query(attachment: models.Attachment):
    return models.Analysis.query.filter(models.Analysis.attachment_id == attachment.id).filter(models.Analysis.is_latest.is_(True))
