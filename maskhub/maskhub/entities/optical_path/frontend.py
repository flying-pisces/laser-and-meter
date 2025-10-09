import json

from flask import flash, redirect, request, url_for, render_template
from maskhub import models, counting, forms
from maskhub.core.frontend import cards, crud, tabs, ModelBlueprints
from maskhub.entities.optical_path.forms import (
    AddSegmentForm,
    OpticalPathForm,
)
from maskhub.core.associations import (
    get_object_ids_to_link,
    associate_dependents_to_reference_model
)
from maskhub.entities.run.extra_search_data import get_measurement_info
import sqlalchemy
from sqlalchemy import insert, delete, select, update
from werkzeug.datastructures import MultiDict


class Blueprints(ModelBlueprints):
    def init(bp):
        """Add my URL rules to a blueprint"""
        bp.add_url_rule(
            "/opticalpaths/<int:optical_path_id>/add_segment",
            endpoint="optical_path_add_segment",
            methods=["POST"],
            view_func=optical_path_add_segment,
        )
        bp.add_url_rule(
            "/opticalpaths/<int:optical_path_id>/remove_segment/<int:order>",
            endpoint="optical_path_remove_segment",
            methods=["POST"],
            view_func=optical_path_remove_segment,
        )
        bp.add_url_rule(
            "/opticalpaths/<int:optical_path_id>/clear_segments",
            endpoint="optical_path_clear_segments",
            methods=["POST"],
            view_func=optical_path_clear_segments,
        )
        bp.add_url_rule(
            "/opticalpaths/<int:optical_path_id>/order/<int:order>/<int:up>",
            endpoint="optical_path_segment_increment_order",
            methods=["POST"],
            view_func=optical_path_segment_increment_order,
        )
        bp.add_url_rule(
            "/opticalpaths/expandable/<field_name>",
            endpoint="optical_path_expand_field",
            view_func=_show_expandable_list,
            methods=["GET"],
        )
        bp.add_crud_class(OpticalPathCrud)


class OpticalPathCrud(crud.Crud):
    model = models.OpticalPath

    def get_tabs(self):
        """Generates all the tabs"""
        yield OpticalPathOverviewTab()
        yield OpticalPathMetadataTab()
        yield tabs.InfiniteScrollTab(
            models.SubassemblyDefinition, row_template="subassembly_definition/preview.html"
        )
        yield tabs.InfiniteScrollTab(models.Run, extra_data=get_measurement_info)
        yield tabs.InfiniteScrollTab(models.Measurement)
        yield tabs.EditTab(form=OpticalPathForm)
        yield tabs.DeleteTab()

    def new(self):
        form = self._get_model_form()
        if request.method == "POST" and form.validate():
            obj = self.create_populated_object(form)
            models.db.session.add(obj)
            try:
                models.db.session.commit()
                flash(f"Created {self.model_name} #{obj.id}")
                associate_subassembly_definitions(obj)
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
            models.db.session.commit()
            flash(f"Updated {obj.model_name}: {obj.name}")
            associate_subassembly_definitions(obj)
            return redirect(self.url("overview", obj.id))
        except (LookupError, sqlalchemy.exc.IntegrityError) as e:
            models.db.session.rollback()
            flash(f"Error creating {self.model_name}")
            flash(str(e))
            return redirect(request.referrer)

    def _get_model_form(self):
        model_form_items = {
            key: value
            for key, value in request.form.items()
        }
        model_form = forms.get_form(self.model)
        return model_form(**model_form_items)


class OpticalPathOverviewTab(tabs.OverviewTab):
    def get_cards(self):
        yield cards.Card("optical_path/overview.html", load=self.load_segment_form)
        yield cards.Card(
            "optical_path/segment_list.html", load=self.load_order_sorted_segment_list
        )

    @staticmethod
    def load_segment_form(obj):
        return {"add_form": AddSegmentForm}

    @staticmethod
    def load_order_sorted_segment_list(obj):
        get_statement = (
            select(models.optical_path_segment_association)
            .where(models.optical_path_segment_association.c.optical_path_id == obj.id)
            .order_by(models.optical_path_segment_association.c.order.asc())
        )

        segments = models.db.session.execute(get_statement).fetchall()
        segments = [
            (models.Port.query.get_or_404(s.port_id), s)
            if s.port_id
            else (models.Fiber.query.get_or_404(s.fiber_id), s)
            for s in segments
        ]
        return dict(ordered_segments=segments)


class OpticalPathMetadataTab(tabs.BasicTab):
    """Overview tab"""

    title = "Metadata"
    name = "metadata"
    icon = "fas fa-tags"

    def get_cards(self):
        """Get all the cards"""
        yield cards.Card(template="optical_path/metadata.html")


def optical_path_add_segment(optical_path_id: int):
    order = int(request.form.get("order"))

    meta = request.form.get("meta") or "{}"

    try:
        meta = json.loads(meta)

    except json.JSONDecodeError as e:
        flash(f"Could not parse segment metadata as JSON: {str(e)}")
        return redirect(url_for("frontend.opticalpath", opticalpath_id=optical_path_id))

    segment_id, is_port = tuple(
        [int(s) for s in request.form.get("optical_path_segment_id")[1:-1].split(",")]
    )

    optical_path = models.OpticalPath.query.get_or_404(optical_path_id)
    insert_row = dict(optical_path_id=optical_path.id, order=order, meta=meta)
    if is_port:
        insert_row["port_id"] = segment_id
        counting_model = models.Port
        name = models.Port.query.get_or_404(segment_id).name
    else:
        insert_row["fiber_id"] = segment_id
        counting_model = models.Fiber
        name = models.Fiber.query.get_or_404(segment_id).name

    insert_statement = insert(models.optical_path_segment_association).values(
        [insert_row]
    )
    try:
        models.db.session.execute(insert_statement)
        counting.delete_cached(models.OpticalPath, optical_path.id, counting_model)
        models.db.session.commit()
        flash(
            f"Added the '{name}' optical path segment to the optical path '{optical_path.name}'"
        )
    except Exception as e:
        flash(f"Could not add segment to path: {str(e)}", category="danger")

    return redirect(url_for("frontend.opticalpath", opticalpath_id=optical_path_id))


def optical_path_clear_segments(optical_path_id: int):
    try:
        models.db.session.execute(
            delete(models.optical_path_segment_association).where(
                models.optical_path_segment_association.c.optical_path_id
                == optical_path_id
            )
        )
        models.db.session.commit()
        counting.delete_cached(models.OpticalPath, optical_path_id, None)
        flash("Removed all optical path segments from optical path.")
    except Exception as e:
        flash(f"Could not clean all segments from the optical path: {str(e)}")
    return redirect(url_for("frontend.opticalpath", opticalpath_id=optical_path_id))


def optical_path_remove_segment(optical_path_id: int, order: int):
    try:
        models.db.session.execute(
            delete(models.optical_path_segment_association)
            .where(models.optical_path_segment_association.c.order == order)
            .where(
                models.optical_path_segment_association.c.optical_path_id
                == optical_path_id
            )
        )
        models.db.session.commit()
        counting.delete_cached(models.OpticalPath, optical_path_id, None)
        flash("Removed optical path segment from optical path.")
    except Exception as e:
        flash(f"Could not delete the segment from the optical path: {str(e)}")
    return redirect(url_for("frontend.opticalpath", opticalpath_id=optical_path_id))


def optical_path_segment_increment_order(optical_path_id: int, order: int, up: bool):
    delta = 1 if up else -1
    conflict_select_statement = select(models.optical_path_segment_association).where(
        models.optical_path_segment_association.c.order == order + delta
    ).where(models.optical_path_segment_association.c.optical_path_id == optical_path_id)
    order_conflict = models.db.session.execute(conflict_select_statement).fetchall()

    if order_conflict:
        """Delete the conflict"""
        models.db.session.execute(
            delete(models.optical_path_segment_association).where(
                models.optical_path_segment_association.c.order == order + delta
            ).where(models.optical_path_segment_association.c.optical_path_id == optical_path_id)
        )
        models.db.session.flush()

    """Increment the order for selected segment"""
    update_statement = (
        update(models.optical_path_segment_association)
        .where(
            models.optical_path_segment_association.c.optical_path_id == optical_path_id
        )
        .where(models.optical_path_segment_association.c.order == order)
        .values(dict(order=order + delta))
    )
    models.db.session.execute(update_statement)

    if order_conflict:
        """Re-add the conflict with changed order"""
        order_conflict_dict = dict(
            optical_path_id=order_conflict[0][0],
            port_id=order_conflict[0][1],
            fiber_id=order_conflict[0][2],
            order=order,
            meta=order_conflict[0][4]
        )
        insert_conflict_statement = insert(
            models.optical_path_segment_association
        ).values(order_conflict_dict)
        models.db.session.execute(insert_conflict_statement)

    models.db.session.commit()
    flash("Pull segment further up the path for optical path.")
    return redirect(url_for("frontend.opticalpath", opticalpath_id=optical_path_id))


def _show_expandable_list(field_name):
    target_index = request.args.get("target_index")
    expandable_list = _get_dynamic_field(field_name, target_index)

    return expandable_list.resize_and_render(request.args.get("action", None))


def _get_dynamic_field(field_name, index):
    form = _build_optical_path_form(request.args, index=index)
    return getattr(form, field_name)


def _build_optical_path_form(form_data, index):
    if isinstance(form_data, MultiDict):
        return OpticalPathForm(formdata=form_data, index=index)
    return OpticalPathForm(formdata=None, index=index, **form_data)


def associate_subassembly_definitions(obj) -> None:
    association_rows = [
        {"dependent_model": models.SubassemblyDefinition, "dependent_ids": get_object_ids_to_link(models.SubassemblyDefinition)}
    ]
    associate_dependents_to_reference_model(obj, association_rows)
