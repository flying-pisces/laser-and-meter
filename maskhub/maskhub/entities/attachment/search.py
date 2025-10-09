from maskhub import models
from maskhub.core import search


class Search(search.Search):
    model = models.Attachment
    preview_template = "attachment/preview.html"
    placeholder = 'e.g. name:Plot_1 target_model_name="wafer" target_model_id=3'
    include_new_link = True
    extra_buttons = "attachment/preview_buttons.html"
