from maskhub import models
from maskhub.core.search import Search


class Search(Search):
    model = models.WaferReceiveRequest
    preview_template = "wafer_receive_request/preview.html"
    placeholder = 'e.g. tracking_id=NA maskhubuser.name: "Brennan" mask.id=1284 mask.name:"CaptainAmerica" validationlot.name="LPDN2.UCUT.lot3" received_date!=null lot.name: "8XYA26533.013" wafer.name:"7B2U2149SOF3"'  # noqa
    suggested_searches = {"Received": "received_date!=null", "Not-received": "received_date=null"}
