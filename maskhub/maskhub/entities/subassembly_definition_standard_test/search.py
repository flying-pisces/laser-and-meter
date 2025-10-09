from maskhub import models
from maskhub.core.search import Search


class Search(Search):
    model = models.SubassemblyDefinitionStandardTest
    preview_template = "subassembly_definition_standard_test/preview.html"

    def load_extra_data(self, subassembly_definition_standard_tests):
        return load_por_runfile_flag_data(self, subassembly_definition_standard_tests)


def load_por_runfile_flag_data(obj, subassembly_definition_standard_tests: list[models.SubassemblyDefinitionStandardTest]) -> dict:
    por_runfiles_flag = dict()
    subassembly_definition_standard_test_ids = [sadst.id for sadst in subassembly_definition_standard_tests]

    por_runfiles_list = (
        models.SubassemblyDefinitionStandardTest.query.join(
            models.SubassemblyDefinitionStandardTestRunfile,
            models.SubassemblyDefinitionStandardTest.id == models.SubassemblyDefinitionStandardTestRunfile.standard_test_id,
        )
        .filter(models.SubassemblyDefinitionStandardTest.id.in_(subassembly_definition_standard_test_ids))
        .filter(models.SubassemblyDefinitionStandardTestRunfile.is_por.is_(True))
        .with_entities(models.SubassemblyDefinitionStandardTest.id, models.SubassemblyDefinitionStandardTestRunfile.is_por)
    ).all()
    por_runfiles_flag = {item[0]: item[1] for item in por_runfiles_list}

    return dict(por_runfiles_flag=por_runfiles_flag)
