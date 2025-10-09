from botocore.exceptions import ClientError
from flask import flash, render_template, request, send_file, url_for
from werkzeug.utils import redirect

from maskhub import models
from maskhub import minimap
from maskhub.core.frontend import crud, tabs, ModelBlueprints, cards
from maskhub.entities.testsite.forms import TestsiteForm
from maskhub.models import Testsite
from maskhub.storage import get_wafer_map, store_wafer_map


class Blueprints(ModelBlueprints):
    def init(bp):
        """Create user-related stuff"""
        bp.add_crud_class(TestsiteCrud)
        bp.add_url_rule(
            "/testsites/<testsite_id>/wafer_map",
            view_func=download_wafer_map,
            methods=["GET"],
        )
        bp.add_url_rule(
            "/testsites/<testsite_id>/wafer_map",
            view_func=upload_wafer_map,
            methods=["POST"],
        )
        bp.add_url_rule(
            "/testsites/<int:testsite_id>/minimap",
            endpoint="testsite_minimap",
            view_func=testsite_minimap,
        )
        bp.add_url_rule(
            "/testsites/<int:testsite_id>/copy",
            endpoint="testsite_copy",
            view_func=testsite_copy,
            methods=["GET", "POST"]
        )


def download_wafer_map(testsite_id):
    testsite = Testsite.query.get_or_404(testsite_id)

    try:
        return send_file(
            get_wafer_map(testsite),
            mimetype="application/octet-stream",
            as_attachment=True,
            download_name=f"{testsite.name}_wafer_map.png",
        )
    except (FileNotFoundError, ClientError):
        flash("No Wafer Map Found")
        return redirect(url_for("frontend.testsite", testsite_id=testsite_id))


def upload_wafer_map(testsite_id):
    testsite = Testsite.query.get_or_404(testsite_id)

    store_wafer_map(testsite, request.files["wafermap"])
    testsite.has_wafer_map = True
    models.db.session.add(testsite)
    models.db.session.commit()

    flash("Uploaded Wafer Map")
    return redirect(url_for("frontend.testsite", testsite_id=testsite_id))


def testsite_minimap(testsite_id):
    """Generates a minimap of a testsite as SVG"""
    scale = int(request.args.get("width", 100))
    testsite = models.Testsite.query.get_or_404(testsite_id)
    color = (0.2, 0.2, 0.2)
    response = minimap.render_wafer_map(
        width=scale, testsite=testsite, testsite_color=color
    )
    return response


def testsite_copy(testsite_id: int):
    testsite = models.Testsite.query.get_or_404(testsite_id)
    form = TestsiteForm(request.form, obj=testsite)

    if request.method == "GET" and testsite.wafer_dies:
        form.wafer_dies.data = TestsiteForm._prepopulate_wafer_dies(testsite.wafer_dies)

    form.name.data = request.form.get("name", "")
    if form.validate_on_submit():
        try:
            _map_wafer_dies_to_valid_value(form=form)
            _normalize_die_offsets(form=form)
            _assign_default_die_selection_presets_if_needed(form=form)
            return _create_and_redirect_to_testsite(form)
        except Exception as e:
            flash(str(e), category="danger")
            return redirect(request.referrer)

    return render_template("testsite/new.html", form=form, crud=testsite)


def _create_and_redirect_to_testsite(form):
    testsite_columns = [column.name for column in models.Testsite.__table__.columns]
    testsite_data = {k: v for k, v in form.data.items() if k in testsite_columns}
    testsite = models.Testsite(**testsite_data)
    models.db.session.add(testsite)
    models.db.session.commit()

    return redirect(url_for("frontend.testsite", testsite_id=testsite.id))


class TestsiteCrud(crud.Crud):
    model = models.Testsite
    form = TestsiteForm
    new_template = "testsite/new.html"
    extra_buttons = "testsite/extra_buttons.html"
    downloadable = False

    def get_tabs(self):
        """Get the tabs"""
        yield tabs.OverviewTab(
            templates=[
                "testsite/mes_submission_notification.html",
                "testsite/description.html",
                "testsite/map_card.html",
            ]
        )
        yield tabs.InfiniteScrollTab(models.Mask)
        yield WaferMapTab()
        yield TestSiteEditTab()
        yield TestsiteDeleteTab()

    def new(self):
        form = self.form()
        if request.method == "POST" and form.validate():
            _map_wafer_dies_to_valid_value(form=form)
            _normalize_die_offsets(form=form)
            _assign_default_die_selection_presets_if_needed(form=form)
            try:
                obj = self.create_populated_object(form)
                models.db.session.add(obj)
                models.db.session.commit()
                flash(f"Created new testsite #{obj.id}.")
                return redirect(url_for(f"frontend.{obj.model_name}", **{f"{obj.model_name}_id": obj.id}))
            except Exception as e:
                models.db.session.rollback()
                flash(f"Error creating testsite: {str(e)}")
                return render_template(self.new_template, form=form, crud=self)

        return self.render_form_template_with_hidden_fields(form=form)

    def edit(self, obj, form, *args, **kwargs):
        obj_name = obj.name if hasattr(obj, "name") else obj.id
        _map_wafer_dies_to_valid_value(form=form)
        _normalize_die_offsets(form=form)
        _assign_default_die_selection_presets_if_needed(form=form)
        form.populate_obj(obj)
        models.db.session.add(obj)
        models.db.session.commit()
        flash(f"Updated {obj.model_name}: {obj_name}")
        return redirect(self.url("overview", obj.id))


class WaferMapTab(tabs.Tab):
    title = "Wafer Map"
    name = "get_wafer_map"
    icon = "fas fa-th-large"

    def get_cards(self):
        yield cards.Card(template="testsite/wafer_map_image.html")

    def is_visible(self, testsite):
        return testsite.has_wafer_map


class TestSiteEditTab(tabs.EditTab):
    def get_cards(self):
        yield TestSiteEditCard(form=self.form)


class TestSiteEditCard(cards.EditCard):
    template = "testsite/edit.html"
    form = TestsiteForm

    def get_form(self, obj):
        return self.form(obj=obj)


class TestsiteDeleteTab(tabs.DeleteTab):
    def is_visible(self, testsite):
        return not testsite.wafer_map_submitted_to_mes


def _map_wafer_dies_to_valid_value(form):
    if form.wafer_dies.data == [""]:
        form.wafer_dies.data = []
    else:
        if isinstance(form.wafer_dies.data, str):
            data = form.wafer_dies.data.split(',')
            parsed_data = [{"x": int(data[i]), "y": int(data[i+1])} for i in range(0, len(data), 2)]
            sorted_data = sorted(parsed_data, key=lambda d: (d["y"], d["x"]))

            for idx, die in enumerate(sorted_data, start=1):
                die["mes_id"] = idx

            form.wafer_dies.data = sorted_data
        else:
            return


def _normalize_die_offsets(form):
    if form.die_offset_x.data and form.die_size_x.data and abs(form.die_offset_x.data) > 1:
        form.die_offset_x.data = form.die_offset_x.data / form.die_size_x.data
    if form.die_offset_y.data and form.die_size_y.data and abs(form.die_offset_y.data) > 1:
        form.die_offset_y.data = form.die_offset_y.data / form.die_size_y.data


def _assign_default_die_selection_presets_if_needed(form):
    if form.die_selection_presets.data and len(form.die_selection_presets.data) > 1:
        return

    if not form.wafer_dies.data:
        return

    die_coordinates = [[die["x"], die["y"]] for die in form.wafer_dies.data]

    default_presets = [
        {
            "name": f"All Dies ({len(die_coordinates)} Dies)",
            "value": die_coordinates
        }
    ]
    form.die_selection_presets.data = default_presets
