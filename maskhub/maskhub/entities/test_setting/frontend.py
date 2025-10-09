import sqlalchemy
from maskhub import models, forms
from maskhub.core.frontend import cards, crud, tabs, ModelBlueprints
from flask import render_template, redirect, flash, url_for, request, Response
from wtforms.validators import ValidationError


class Blueprints(ModelBlueprints):
    def init(bp):
        bp.add_url_rule(
            "/testsettings/<int:test_setting_id>/copy",
            endpoint="testsetting_copy",
            view_func=copy_test_setting,
            methods=["GET", "POST"],
        )
        bp.add_crud_class(TestSettingCrud)


class TestSettingOverviewTab(tabs.OverviewTab):
    def get_cards(self):
        yield cards.Card(template="test_setting/overview.html")


class TestSettingCrud(crud.Crud):
    model = models.TestSetting
    button_template = "test_setting/buttons.html"

    def get_tabs(self):
        """Define tabs"""
        yield TestSettingOverviewTab()
        yield tabs.InfiniteScrollTab(models.DeviceGroup, row_template="device_group/preview.html")
        yield tabs.EditTab()
        yield tabs.DeleteTab()

    def new(self):
        if request.method == "POST":
            return self._post_new()

        return self._get_new()

    def edit(self, obj, form, **kwargs):
        """Code which runs on success"""
        obj_name = obj.name if hasattr(obj, "name") else obj.id
        if not form.validate(
            extra_validators={"test_setting": [_validate_test_setting_structure]}
        ):
            flash(f"Failed to update {obj.name}: {form.errors}")
            return redirect(f"/testsettings/{obj.id}/edit")
        form.populate_obj(obj)
        models.db.session.add(obj)
        models.db.session.commit()
        flash(f"Updated {obj.model_name}: {obj_name}")
        self.after_edit(obj)
        return redirect(self.url("overview", obj.id))

    def _get_new(self):
        form_class = forms.get_form(models.TestSetting)
        form = form_class()

        return render_template(
            "test_setting/new.html", form=form, action="/testsettings/new"
        )

    def _post_new(self):
        form_class = forms.get_form(models.TestSetting)
        form = form_class(**request.form)
        test_setting = models.TestSetting()
        form.populate_obj(test_setting)

        if not form.validate(extra_validators={"test_setting": [_validate_test_setting_structure]}):
            return render_template("test_setting/new.html", form=form, obj=test_setting)
        return _create_and_redirect_to_test_setting(test_setting)


def copy_test_setting(test_setting_id):
    test_setting = models.TestSetting.query.get_or_404(test_setting_id)
    form_class = forms.get_form(models.TestSetting)
    form = form_class(obj=test_setting)

    if form.validate_on_submit(extra_validators={"test_setting": [_validate_test_setting_structure]}):
        new_test_setting = models.TestSetting()
        form.populate_obj(new_test_setting)
        return _create_and_redirect_to_test_setting(new_test_setting)

    return render_template("test_setting/new.html", form=form, obj=test_setting)


def _create_and_redirect_to_test_setting(test_setting: models.TestSetting) -> Response | str:
    models.db.session.add(test_setting)
    try:
        models.db.session.commit()
        flash(f"Created {test_setting.model_name} {test_setting.name}")
        return redirect(url_for("frontend.testsetting", testsetting_id=test_setting.id))
    except sqlalchemy.exc.IntegrityError as e:
        models.db.session.rollback()
        flash(f"Error creating Test Setting {str(e)}")
        return render_template("test_setting/new.html", form=forms.get_form(models.TestSetting), obj=test_setting)


def _validate_test_setting_structure(form, field):
    if not isinstance(field.data, dict):
        raise ValidationError(
            "Test setting is not in a proper key-value dictionary, please re-enter settings. "
            "i.e. {'parameter name':{'value': val, 'units': 'units name'}}"
        )
    for key in field.data.keys():
        if isinstance(field.data[key], dict):
            if field.data[key].get("value") is not None and field.data[key].get(
                "units"
            ):
                if not isinstance(field.data[key].get("units"), str):
                    raise ValidationError(
                        f"The units for '{key}' were inputted as {field.data[key].get('units')}. Units must be a string"
                    )
                if len(field.data[key].keys()) > 2:
                    raise ValidationError(
                        f"The '{key}' parameter cannot have more keys than just units and value. "
                        "Keys = {field.data[key].keys()}"
                    )
            else:
                raise ValidationError(
                    f"The '{key}' parameter needs both 'value' and 'units' keys. It should only have these keys. i.e "
                    + "{'parameter name':{'value': val, 'units': 'units name'}}"
                )
        else:
            raise ValidationError(
                f"The {key} parameters value must be a valid dictionary not {field.data[key]}"
            )
