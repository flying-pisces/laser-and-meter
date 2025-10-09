from maskhub import models
from maskhub.core.frontend import cards, crud, tabs, ModelBlueprints
from maskhub.entities.project.forms import NewProjectForm, ProtectedConfirmationForm
from maskhub.core.htmx_toast import add_toast
from maskhub.core.auth.startup import get_current_user
from maskhub.entities.run.extra_search_data import get_measurement_info
from flask import redirect, render_template, request


class Blueprints(ModelBlueprints):
    def init(bp):
        """Add my URL rules to a blueprint"""
        bp.add_crud_class(ProjectCrud)
        bp.add_url_rule(
            "/project/<int:project_id>/favourite",
            endpoint="project_favourite",
            view_func=project_favourite,
            methods=["GET", "POST"],
        )


class ProjectOverviewTab(tabs.OverviewTab):
    """Overview tab for projects"""

    def get_cards(self):
        """Overview cards"""
        yield cards.Card("project/actions.html")
        yield cards.Card("project/legal_badge.html")
        yield cards.Card("project/mask_thumbnails.html", visibility_key="masks")
        yield cards.InfiniteScrollCard(models.Run, extra_data=get_measurement_info)


class ProjectCrud(crud.Crud):
    """
    CRUD for projects
    """

    model = models.Project
    downloadable = False

    def new(self):
        new_form = NewProjectForm()
        if request.method == "POST" and new_form.validate_on_submit():
            return self._new_project_submission()

        return render_template("project/new.html", obj=models.Project, form=new_form)

    def _new_project_submission(self):
        confirm_form = ProtectedConfirmationForm()

        if (
            confirm_form.approved.data or confirm_form.not_approved.data
        ) and confirm_form.validate_on_submit():
            return self._post_and_redirect_to_project(confirm_form.data)

        return render_template("project/legal_confirmation.html", form=confirm_form)

    @staticmethod
    def _post_and_redirect_to_project(form_data: dict):
        is_protected = True if form_data.get("not_approved") else False
        project_args = {
            "name": form_data.get("name"),
            "description": form_data.get("description"),
            "owner_id": form_data.get("owner_id"),
            "is_protected": is_protected,
        }

        project = models.Project(**project_args)
        models.db.session.add(project)
        models.db.session.commit()

        return redirect(f"/projects/{project.id}")

    def get_tabs(self):
        """Loads some extra info for the view"""
        yield ProjectOverviewTab()
        yield tabs.InfiniteScrollTab(models.Mask)
        yield tabs.InfiniteScrollTab(models.Lot)
        yield tabs.InfiniteScrollTab(models.Testsite)
        yield tabs.InfiniteScrollTab(models.DataSet, row_template="data_set/preview.html")
        yield tabs.EditTab()
        yield tabs.DeleteTab()


def project_favourite(project_id: int):
    project = models.Project.query.get_or_404(project_id)
    user = get_current_user()
    if user is None:
        return ""
    query = models.MaskhubUser.query
    query = query.join(models.Project, models.MaskhubUser.favourites)
    query = query.filter(models.MaskhubUser.id == user.id)
    query = query.filter(models.Project.id == project_id)
    is_favourite = query.one_or_none() is not None

    if request.method == "POST" and user:
        if is_favourite:
            user.favourites.remove(project)
            is_favourite = False
        else:
            user.favourites.append(project)
            is_favourite = True
        models.db.session.commit()

    response = render_template(
        "project/favourite.html",
        project=project,
        user=user,
        is_favourite=is_favourite,
    )
    if request.method == "POST":
        msg = (
            f"Added {project.name} to favourites"
            if is_favourite
            else f"Removed {project.name} from favourites"
        )
        response = add_toast(response, msg)

    return response
