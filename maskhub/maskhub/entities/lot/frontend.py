from flask import send_file
from maskhub import (
    models,
    links,
    joins,
)
from maskhub.core import qrlabel
from maskhub.core.frontend import cards, crud, tabs, ModelBlueprints
from maskhub.entities.measurement.frontend import load_analysis_data


class Blueprints(ModelBlueprints):
    def init(bp):
        """Add my URL rules to a blueprint"""
        bp.add_url_rule("/lots/<int:lot_id>/qrlabel", endpoint="lot_qrlabel", view_func=lot_qrlabel)
        bp.add_crud_class(LotCrud)


def lot_qrlabel(lot_id):
    """Render a QR code PDF"""
    lot = models.Lot.query.get(lot_id)
    data = dict(Project=lot.project.name)
    url = "https://maskhub.psiquantum.com" + links.link_url(lot)
    pdf = qrlabel.render_pdf(lot.name, lot.id, data, url)
    filename = f"lot_{lot.id}.pdf"
    return send_file(pdf, as_attachment=True, download_name=filename, mimetype="document/pdf")


class LotOverviewTab(tabs.OverviewTab):
    """An overview tab for lots"""

    def get_cards(self):
        """Get the cards"""
        yield cards.Card(template="lot/actions.html", load=self.load)
        yield cards.InfiniteScrollCard(models.Wafer)

    def load(self, obj, **kwargs):
        """Figure out if there is a mask connected via measurements"""
        query = joins.query(models.Mask, self.model)
        query = query.filter(models.Lot.id == obj.id)
        masks = query.all()
        return dict(masks=masks)


class LotCrud(crud.Crud):
    """
    CRUD for lots
    """

    model = models.Lot
    extra_buttons = "lot/buttons.html"
    downloadable = False

    def get_tabs(self):
        """Define tabs"""
        yield LotOverviewTab()
        yield tabs.InfiniteScrollTab(models.Die)
        yield tabs.InfiniteScrollTab(models.Measurement, load_analysis_data)
        yield tabs.EditTab(form=self.form)
        yield tabs.DeleteTab()
