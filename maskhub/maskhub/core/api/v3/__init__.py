from abc import abstractmethod


class ModelAPIv3:
    """
    Basic class for models to inherit and add their api endpoints
    """

    def __init__(self, api):
        self.init(api)

    @abstractmethod
    def init(self, api):
        """Add relevant namespaces to the API"""
        pass
