from maskhub import models
from maskhub.core.auth.startup import get_current_user
from maskhub.core.frontend import cards, crud, ModelBlueprints, tabs
from maskhub.core.frontend.filters import VALIDATION_LOT_ADMIN_LIST
from maskhub.entities.validation_lot.enums import Statuses
from maskhub.entities.validation_lot.forms import ValidationLotForm, ValidationLotStatusForm
from maskhub.entities.validation_lot.status_update import update_validation_lot_status


class Blueprints(ModelBlueprints):
    def init(bp):
        bp.add_crud_class(ValidationLotCrud)


class ValidationLotCrud(crud.Crud):
    model = models.ValidationLot
    form = ValidationLotForm

    def get_tabs(self):
        yield OverviewTab()
        yield ValidationLotStatusChangeInfiniteScrollTab()
        yield tabs.InfiniteScrollTab(models.Lot)
        yield tabs.InfiniteScrollTab(models.Wafer)
        yield EditTab(form=ValidationLotForm)
        yield DeleteTab()


class OverviewTab(tabs.OverviewTab):
    def get_cards(self):
        yield cards.Card(template="validation_lot/production_notification.html")
        yield cards.Card(template="validation_lot/overview.html")
        yield ValidationLotStatusEditCard()
        yield cards.InfiniteScrollCard(models.WaferReceiveRequest, row_template="wafer_receive_request/preview.html")


class EditTab(tabs.EditTab):
    def is_visible(self, validation_lot: models.ValidationLot):
        if get_current_user().name in VALIDATION_LOT_ADMIN_LIST:
            return True
        return False


class DeleteTab(tabs.DeleteTab):
    def is_visible(self, validation_lot: models.ValidationLot):
        if get_current_user().name in VALIDATION_LOT_ADMIN_LIST:
            return True
        return False


class ValidationLotStatusChangeInfiniteScrollTab(tabs.InfiniteScrollTab):
    title = "Status Changes"
    target_model = models.ValidationLotStatusChange
    row_template = "validation_lot/status_changes.html"


class ValidationLotStatusEditCard(cards.FormCard):
    form = ValidationLotStatusForm
    allow_post = True
    has_endpoint = True
    name = "validation_lot_status_edit_card"
    template = "validation_lot/status_edit_form.html"

    def get_form(self, validation_lot: models.ValidationLot):
        if validation_lot.status == Statuses.gating.value:
            gated_reason = validation_lot.status_changes[-1].gated_reason
        else:
            gated_reason = None
        return self.form(status=validation_lot.status, gated_reason=gated_reason)

    def action(self, validation_lot: models.ValidationLot, form, **kwargs):
        return update_validation_lot_status(validation_lot, form.status.data, form.gated_reason.data)
