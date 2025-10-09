from maskhub import models
from maskhub.core.search import Search


class Search(Search):
    model = models.SubassemblyDefinitionStandardTestStatusChange
    include_new_link = False
