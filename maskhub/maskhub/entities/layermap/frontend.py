"""
Endpoints related to working with Layermaps
"""

import io
from flask import send_file, flash, redirect, request
from sqlalchemy.orm.attributes import flag_modified
from maskhub import models
from maskhub.core.frontend import cards, crud, tabs, ModelBlueprints
from maskhub.entities.layermap import forms
from maskhub.entities.layermap.parse import import_xml


class Blueprints(ModelBlueprints):
    def init(bp):
        """Add my URL rules to a blueprint"""
        bp.add_url_rule(
            "/layermaps/<layermap_id>/download",
            endpoint="layermap_download",
            view_func=layermap_download,
        )
        bp.add_crud_class(LayermapCrud)


class LayermapEditCard(cards.FormCard):
    name = "edit"
    form = forms.LayermapSettingsForm
    template = "layermap/edit.html"

    def action(self, obj, form, **kwargs):
        """This code runs if the form validates"""
        form.populate_obj(obj)
        for key in obj.mapping.keys():
            obj.mapping[key]["name"] = request.form.get(f"{key}_name")
            obj.mapping[key]["visible"] = request.form.get(f"{key}_visible") == "on"
            obj.mapping[key]["frame-color"] = request.form.get(f"{key}_frame")
            obj.mapping[key]["fill-color"] = request.form.get(f"{key}_fill")

        flag_modified(obj, "mapping")
        models.db.session.add(obj)
        models.db.session.commit()
        flash(f"Updated {self.model_name}: {obj.name}")
        return redirect(self.crud.url("overview", obj.id))


class EditLayermapTab(tabs.Tab):
    """A tab for editing layermaps"""

    name = "edit"
    title = "Edit"
    icon = "fas fa-edit"
    allow_post = True

    def get_cards(self):
        """Get all the cards"""
        yield LayermapEditCard()


class LayermapCrud(crud.Crud):
    """Define crud for layermap"""

    model = models.Layermap
    form = forms.LayermapSettingsForm
    downloadable = False

    def get_tabs(self):
        """Get all the tabs"""
        yield tabs.OverviewTab(
            templates=["layermap/actions.html", "layermap/table.html"]
        )
        yield tabs.InfiniteScrollTab(models.Mask)
        yield EditLayermapTab()
        yield tabs.DeleteTab()

    def create_populated_object(self, form):
        """Load data from the form"""
        obj = self.model()
        xml_data = form.lyp_file.data
        xml_data = xml_data.read() if xml_data else None
        obj.mapping = import_xml(xml_data) if xml_data else {}
        obj.raw = xml_data
        obj.name = form.name.data
        obj.description = form.name.description
        return obj


def layermap_download(layermap_id):
    """Download the raw layermap"""
    layermap = models.Layermap.query.get_or_404(layermap_id)
    data = io.BytesIO()
    data.write(layermap.raw.encode("utf-8"))
    data.seek(0)
    return send_file(data, download_name="data.lyp", as_attachment=True)
