from markupsafe import Markup


class SimpleSubmitButton:
    def __call__(self, *args, **kwargs):
        return Markup('<input class="btn btn-primary" type="submit" value="Submit">')
