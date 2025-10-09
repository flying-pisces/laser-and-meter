import sqlalchemy
from sqlalchemy.sql import func
from flask import flash, redirect, render_template, request, url_for
from flask_wtf import FlaskForm
from werkzeug.datastructures import MultiDict

from maskhub import models, forms
from maskhub.core.auth.startup import get_current_user
from maskhub.core.frontend import cards, crud, tabs, ModelBlueprints
from maskhub.entities.subassembly_definition.forms import (
    SubassemblyDefinitionEditBOMNameForm,
    SubassemblyDefinitionForm,
    SubassemblyDefinitionPreApprovalForm,
    SubassemblyDefinitionPurposeForm,
    SubassemblyDefinitionEditWorkflowNameForm,
    AddDesignerForm,
)
from maskhub.core.associations import (
    associate_dependents_to_reference_model,
    associate_references_to_dependent_model,
    get_object_ids_to_link,
)
from maskhub.entities.subassembly_definition.aggregated_views import get_planning_view, download_aggregated_view_report, save_priority
from maskhub.entities.subassembly_definition.mes import update_subassembly_definition_in_mes
from maskhub.entities.subassembly_definition_standard_test.search import load_por_runfile_flag_data


class Blueprints(ModelBlueprints):
    def init(bp):
        """Add my URL rules to a blueprint"""
        bp.add_url_rule(
            "/subassemblydefinitions/expandable/<field_name>",
            endpoint="subassemblydefinitions_expand_fieldlist",
            view_func=_show_expandable_list,
            methods=["GET"],
        )
        bp.add_url_rule(
            "/subassemblydefinitions/<int:subassembly_definition_id>/approve",
            endpoint="subassemblydefinitions_approve",
            view_func=approve_subassembly_definition,
            methods=["POST"],
        )
        bp.add_url_rule(
            "/subassemblydefinitions/<int:subassembly_definition_id>/reject",
            endpoint="subassemblydefinitions_reject",
            view_func=reject_subassembly_definition,
            methods=["POST"],
        )
        bp.add_url_rule(
            "/subassemblydefinitions/get_planning_view",
            endpoint="subassembly_definition_get_planning_view",
            view_func=get_planning_view,
            methods=["GET", "POST"],
        )
        bp.add_url_rule(
            "/subassemblydefinitions/download_aggregated_view_report",
            endpoint="subassembly_definition_download_aggregated_view_report",
            view_func=download_aggregated_view_report,
            methods=["GET"],
        )
        bp.add_url_rule(
            "/subassemblydefinitions/save_priority",
            endpoint="subassembly_definition_save_priority",
            view_func=save_priority,
            methods=["POST"],
        )
        bp.add_url_rule(
            "/subassemblydefinitions/<int:subassembly_definition_id>/subdie/<int:subdie_id>/update_quantity",
            endpoint="subassembly_definition_update_subdie_quantity",
            view_func=update_subdie_quantity,
            methods=["POST"],
        )
        bp.add_crud_class(SubassemblyDefinitionCrud)


class SubassemblyDefinitionCrud(crud.Crud):
    model = models.SubassemblyDefinition
    form = SubassemblyDefinitionPreApprovalForm
    downloadable = False
    extra_buttons = "subassembly_definition/extra_buttons.html"

    def get_tabs(self):
        yield SubassemblyDefinitionOverviewTab()
        yield tabs.InfiniteScrollTab(models.OpticalPath, row_template="optical_path/preview.html")
        yield tabs.InfiniteScrollTab(models.SubassemblyRequest, row_template=["subassembly_request/preview.html"])
        yield SubassemblyDefinitionsDependentTab(target_model=models.SubassemblyDefinition)
        yield tabs.InfiniteScrollTab(models.Mask)
        yield SubassemblyDefinitionEditTab(form=self.form)

    def new(self):
        form = self._get_model_form()
        if request.method == "POST" and form.validate():
            obj = self.model()
            for key, val in form.data.items():
                if hasattr(obj, key) and val and val != getattr(obj, key):
                    setattr(obj, key, val)
            obj.approval_status = None
            obj.creator_id = get_current_user().id
            models.db.session.add(obj)
            try:
                models.db.session.commit()
                reference_sad_ids = get_object_ids_to_link(models.SubassemblyDefinition, label="reference_subassembly_definition_id")
                association_rows = [{"reference_model": models.SubassemblyDefinition, "reference_ids": reference_sad_ids}]
                associate_references_to_dependent_model(obj, association_rows)

                association_rows = [
                    {"dependent_model": models.Subdie, "dependent_ids": get_object_ids_to_link(models.Subdie)},
                    {"dependent_model": models.OpticalPath, "dependent_ids": get_object_ids_to_link(models.OpticalPath)},
                    {"dependent_model": models.FiberArrayUnit, "dependent_ids": get_object_ids_to_link(models.FiberArrayUnit)},
                ]
                associate_dependents_to_reference_model(obj, association_rows)

                return redirect(self.url("overview", obj.id))
            except (LookupError, sqlalchemy.exc.IntegrityError) as e:
                models.db.session.rollback()
                flash(f"Error creating {self.model_name}")
                flash(str(e))
                return render_template(self.new_template, form=form, crud=self)
        return self.render_form_template_with_hidden_fields(form=form)

    def edit(self, obj, form, *args, **kwargs):
        try:
            for key, val in form.data.items():
                if hasattr(obj, key) and val and val != getattr(obj, key):
                    setattr(obj, key, val)
            models.db.session.add(obj)

            reference_sad_ids = get_object_ids_to_link(models.SubassemblyDefinition, label="reference_subassembly_definition_id")
            association_rows = [{"reference_model": models.SubassemblyDefinition, "reference_ids": reference_sad_ids}]
            associate_references_to_dependent_model(obj, association_rows)

            association_rows = [
                {"dependent_model": models.Subdie, "dependent_ids": get_object_ids_to_link(models.Subdie)},
                {"dependent_model": models.OpticalPath, "dependent_ids": get_object_ids_to_link(models.OpticalPath)},
                {"dependent_model": models.FiberArrayUnit, "dependent_ids": get_object_ids_to_link(models.FiberArrayUnit)},
            ]
            associate_dependents_to_reference_model(obj, association_rows)

            if obj.approval_status is True:
                update_subassembly_definition_in_mes(obj)

            models.db.session.commit()
            flash(f"Updated {obj.model_name}: {obj.name}")
            return redirect(self.url("overview", obj.id))
        except (LookupError, sqlalchemy.exc.IntegrityError) as e:
            models.db.session.rollback()
            flash(f"Error creating {self.model_name}")
            flash(str(e))
            return redirect(request.referrer)

    def _get_model_form(self) -> FlaskForm:
        model_form_items = {
            key: value
            for key, value in request.form.items()
            if (
                not (key.startswith("subdie_id-") and (key.endswith("-subdie_id")))
                and not (key.startswith("reference_subassembly_definition_id-") and (key.endswith("-reference_subassembly_definition_id")))
                and not (key.startswith("optical_path_id-") and (key.endswith("-optical_path_id")))
                and not (key.startswith("fiber_array_unit_id-") and (key.endswith("-fiber_array_unit_id")))
            )
        }
        model_form = self.form
        return model_form(**model_form_items)


class SubassemblyDefinitionsReferenceTab(tabs.InfiniteScrollTab):
    title = "Reference Subassembly Definitions"
    name = "Reference Subassembly Definitions"
    endpoint = "subassembly_definition_reference_tab"
    dependent_model = models.SubassemblyDefinition
    target_model = models.SubassemblyDefinition

    def count(self, subassembly_definition: models.SubassemblyDefinition):
        return len(subassembly_definition.reference_subassembly_definitions)

    def get_cards(self):
        yield SubassemblyDefinitionsReferenceCard(target_model=self.target_model)


class SubassemblyDefinitionsDependentTab(tabs.InfiniteScrollTab):
    title = "Dependent Subassembly Definitions"
    name = "Dependent Subassembly Definitions"
    endpoint = "subassembly_definition_dependent_tab"
    dependent_model = models.SubassemblyDefinition
    target_model = models.SubassemblyDefinition

    def count(self, subassembly_definition: models.SubassemblyDefinition):
        return len(subassembly_definition.dependent_subassembly_definitions)

    def get_cards(self):
        yield SubassemblyDefinitionsDependentCard(target_model=self.target_model)


class SubassemblyDefinitionsReferenceCard(cards.InfiniteScrollCard):
    title = "Reference Subassembly Definitions"
    target_model = models.SubassemblyDefinition
    row_template = "subassembly_definition/preview.html"
    name = "reference_subassembly_definitions_card"
    model_name_overwrite = "reference subassembly definitions"

    def query(self, subassembly_definition: models.SubassemblyDefinition):
        query = (
            models.SubassemblyDefinition.query.join(
                models.subassembly_definition_subassembly_definition_association,
                models.subassembly_definition_subassembly_definition_association.c.reference_subassembly_definition_id
                == models.SubassemblyDefinition.id,  # noqa
            ).filter(
                models.subassembly_definition_subassembly_definition_association.c.dependent_subassembly_definition_id
                == subassembly_definition.id
            )  # noqa
        )
        return query


class SubassemblyDefinitionsDependentCard(cards.InfiniteScrollCard):
    title = "Dependent Subassembly Definitions"
    target_model = models.SubassemblyDefinition
    row_template = "subassembly_definition/preview.html"
    name = "dependent_subassembly_definitions_card"
    model_name_overwrite = "dependent subassembly definitions"

    def query(self, subassembly_definition: models.SubassemblyDefinition):
        query = (
            models.SubassemblyDefinition.query.join(
                models.subassembly_definition_subassembly_definition_association,
                models.subassembly_definition_subassembly_definition_association.c.dependent_subassembly_definition_id
                == models.SubassemblyDefinition.id,  # noqa
            ).filter(
                models.subassembly_definition_subassembly_definition_association.c.reference_subassembly_definition_id
                == subassembly_definition.id
            )  # noqa
        )
        return query


class SubassemblyDefinitionOverviewTab(tabs.OverviewTab):
    def get_cards(self):
        yield cards.Card(template="subassembly_definition/status_notification.html")
        yield cards.Card(template="subassembly_definition/bom_notification.html")
        yield cards.Card(template="subassembly_definition/workflow_notification.html")
        yield cards.Card(template="subassembly_definition/overview.html", load=self.load_designer_form)
        yield SubassemblyDefinitionPurposeEditCard()
        yield SubassemblyDefinitionBOMNameEditCard()
        yield SubassemblyDefinitionWorkflowNameEditCard()
        yield cards.InfiniteScrollCard(models.Subdie, extra_data=self.load_subdie_quantity)
        yield cards.InfiniteScrollCard(
            models.FiberArrayUnit, row_template="fiber_array_unit/preview.html", extra_data=self.load_fau_quantity
        )
        yield SubassemblyDefinitionsReferenceCard(target_model=models.SubassemblyDefinition, extra_data=self.load_reference_sad_quantity)
        yield cards.InfiniteScrollCard(
            target_model=models.SubassemblyDefinitionStandardTest,
            row_template="subassembly_definition_standard_test/preview.html",
            extra_data=load_por_runfile_flag_data,
        )

    def load_subdie_quantity(self, obj, rows):
        return self.load_quantity_mapping(obj, models.subdie_subassembly_definition_association, "subdie_id")

    def load_fau_quantity(self, obj, rows):
        return self.load_quantity_mapping(obj, models.fiber_array_unit_subassembly_definition_association, "fiber_array_unit_id")

    def load_reference_sad_quantity(self, obj, rows):
        return self.load_quantity_mapping(
            obj,
            models.subassembly_definition_subassembly_definition_association,
            "reference_subassembly_definition_id",
            "dependent_subassembly_definition_id",
        )

    def load_quantity_mapping(self, obj, table, col_name, obj_col_name="subassembly_definition_id"):
        query = sqlalchemy.select(getattr(table.c, col_name), table.c.quantity).where(getattr(table.c, obj_col_name) == obj.id)
        quantity_mapping = {i[0]: i[1] for i in models.db.session.execute(query)}
        return dict(quantity_mapping=quantity_mapping, subassembly_definition_id=obj.id)

    @staticmethod
    def load_designer_form(obj):
        designer = models.SubassemblyDefinition.query.get(obj.id).designer_id
        if designer:
            return {"designer_form": AddDesignerForm, "designer": designer}
        else:
            return {"designer_form": AddDesignerForm}


class SubassemblyDefinitionPurposeEditCard(cards.FormCard):
    form = SubassemblyDefinitionPurposeForm
    allow_post = True
    has_endpoint = True
    name = "subassembly_definition_purpose_edit_card"
    template = "subassembly_definition/purpose_edit_form.html"

    def action(self, subassembly_definition: models.SubassemblyDefinition, form, **kwargs):
        try:
            subassembly_definition.purpose = form.purpose.data
            models.db.session.add(subassembly_definition)
            models.db.session.commit()
            update_subassembly_definition_in_mes(subassembly_definition)
            flash("Updated subassembly definition purpose.")
        except Exception as e:
            flash(f"Error updating subassembly definition purpose: {str(e)}.")
        return redirect(url_for("frontend.subassemblydefinition", subassemblydefinition_id=subassembly_definition.id))


class SubassemblyDefinitionBOMNameEditCard(cards.FormCard):
    form = SubassemblyDefinitionEditBOMNameForm
    allow_post = True
    has_endpoint = True
    name = "subassembly_definition_bom_name_edit_card"
    template = "subassembly_definition/bom_name_edit_form.html"

    def get_form(self, subassembly_definition):
        return self.form(bom_name=subassembly_definition.bom_name)

    def action(self, subassembly_definition: models.SubassemblyDefinition, form, **kwargs):
        subassembly_definition.bom_name = form.bom_name.data or None
        try:
            if subassembly_definition.approval_status is True:
                update_subassembly_definition_in_mes(subassembly_definition)
                models.db.session.add(subassembly_definition)
                models.db.session.commit()
                flash(f"Assigned BOM {form.bom_name.data} to subassembly definition.")
            else:
                flash("Could not assign BOM because subassembly definition has not been approved.", category="warning")
        except (LookupError, sqlalchemy.exc.IntegrityError) as e:
            models.db.session.rollback()
            flash(str(e), category="warning")
        return redirect(url_for("frontend.subassemblydefinition", subassemblydefinition_id=subassembly_definition.id))


class SubassemblyDefinitionWorkflowNameEditCard(cards.FormCard):
    form = SubassemblyDefinitionEditWorkflowNameForm
    allow_post = True
    has_endpoint = True
    name = "subassembly_definition_workflow_edit_card"
    template = "subassembly_definition/workflow_edit_form.html"

    def get_form(self, subassembly_definition):
        return self.form(workflow_name=subassembly_definition.workflow_name)

    def action(self, subassembly_definition: models.SubassemblyDefinition, form, **kwargs):
        subassembly_definition.workflow_name = form.workflow_name.data or None
        try:
            if subassembly_definition.approval_status is True:
                update_subassembly_definition_in_mes(subassembly_definition)
                models.db.session.add(subassembly_definition)
                models.db.session.commit()
                flash(f"Assigned workflow {form.workflow_name.data} to subassembly definition.")
            else:
                flash("Could not assign workflow because subassembly definition has not been approved.", category="warning")  # noqa
        except (LookupError, sqlalchemy.exc.IntegrityError) as e:
            models.db.session.rollback()
            flash(str(e), category="warning")
        return redirect(url_for("frontend.subassemblydefinition", subassemblydefinition_id=subassembly_definition.id))


class SubassemblyDefinitionEditTab(tabs.EditTab):
    def get_cards(self):
        """Just one card"""
        yield SubassemblyDefinitionEditCard(form=self.form)


class SubassemblyDefinitionEditCard(cards.EditCard):
    approved_form = SubassemblyDefinitionForm

    def get_form(self, obj):
        if obj.approval_status and obj.bom_name and obj.workflow_name:
            return self.approved_form(obj=obj)
        else:
            return self.form(obj=obj) if self.form else forms.get_form(obj.__class__)(obj=obj)


def update_subdie_quantity(subassembly_definition_id: int, subdie_id: int):
    try:
        quantity = int(request.form.get("quantity"))
        query = (
            sqlalchemy.update(models.subdie_subassembly_definition_association)
            .where(models.subdie_subassembly_definition_association.c.subassembly_definition_id == subassembly_definition_id)
            .where(models.subdie_subassembly_definition_association.c.subdie_id == subdie_id)
            .values(quantity=quantity)
        )
        models.db.session.execute(query)
        models.db.session.commit()
        flash(f"Updated subassembly definition quantity for subdie #{subdie_id} to {quantity}.")
    except Exception as e:
        flash(f"Error updating subassembly definition quantity for subdie #{subdie_id}: {str(e)}", category="danger")
    return redirect(url_for("frontend.subassemblydefinition", subassemblydefinition_id=subassembly_definition_id))


def get_subassembly_definition_reviewer_whitelist():
    """Let me know who needs to be here"""
    return [
        "Davide Tamborini",
        "Faraz Najafi",
        "Thomas Schwartz",
        "Ibrahim Bekar",
        "Hossein Hodaei",
        "Pete Shadbolt",
        "Mayank Bansal",
        "Hongyu Deng",
        "Enrique Alameda-Basora",
        "Garrett Ross",
        "Fake User",
    ]


def _show_expandable_list(field_name):
    target_index = request.args.get("target_index")
    expandable_list = _get_dynamic_field(field_name, target_index)

    return expandable_list.resize_and_render(request.args.get("action", None))


def _get_dynamic_field(field_name, index):
    form = _build_definition_form(request.args, index=index)
    return getattr(form, field_name)


def _build_definition_form(form_data, index):
    if isinstance(form_data, MultiDict):
        return SubassemblyDefinitionPreApprovalForm(formdata=form_data, index=index)
    return SubassemblyDefinitionPreApprovalForm(formdata=None, index=index, **form_data)


def approve_subassembly_definition(subassembly_definition_id: int):
    form = request.form

    subassembly_definition = models.SubassemblyDefinition.query.get(subassembly_definition_id)
    subassembly_definition.designer_id = form.get("designer")
    subassembly_definition.approval_status = True
    subassembly_definition.reviewer_id = get_current_user().id
    subassembly_definition.review_timestamp = func.now()
    try:
        models.db.session.add(subassembly_definition)
        models.db.session.commit()
        update_subassembly_definition_in_mes(subassembly_definition)
        flash(f"Approved Subassembly Definition (#{subassembly_definition_id}).")
    except sqlalchemy.exc.IntegrityError as e:
        flash(f"Error approving the subassembly definition: {str(e)}")
        models.db.session.rollback()
    return redirect(url_for("frontend.subassemblydefinition", subassemblydefinition_id=subassembly_definition.id))


def reject_subassembly_definition(subassembly_definition_id: int):
    subassembly_definition = models.SubassemblyDefinition.query.get(subassembly_definition_id)
    subassembly_definition.approval_status = False
    subassembly_definition.reviewer_id = get_current_user().id
    subassembly_definition.review_timestamp = func.now()
    try:
        models.db.session.add(subassembly_definition)
        models.db.session.commit()
    except sqlalchemy.exc.IntegrityError as e:
        flash(f"Error rejecting the subassembly definition: {str(e)}")
        models.db.session.rollback()
    flash(f"Rejected Subassembly Definition (#{subassembly_definition_id}).")
    return redirect(url_for("frontend.subassemblydefinition", subassemblydefinition_id=subassembly_definition.id))
