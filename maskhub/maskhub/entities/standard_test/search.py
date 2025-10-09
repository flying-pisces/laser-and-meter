from maskhub import models
from maskhub.core.search import Search


class Search(Search):
    model = models.StandardTest
    preview_template = "standard_test/preview.html"

    def load_extra_data(self, standard_tests):
        return load_por_runfile_flag_data(self, standard_tests)


def load_por_runfile_flag_data(self, standard_tests: list[models.StandardTest]) -> dict:
    por_runfiles_flag = dict()
    standardtest_ids = [standard_test.id for standard_test in standard_tests]

    por_runfiles_list = (
        models.StandardTest.query.join(
            models.StandardTestRunFile,
            models.StandardTest.id == models.StandardTestRunFile.standardtest_id,
        )
        .filter(models.StandardTest.id.in_(standardtest_ids))
        .filter(models.StandardTestRunFile.is_por.is_(True))
        .with_entities(models.StandardTest.id, models.StandardTestRunFile.is_por)
    ).all()
    por_runfiles_flag = {item[0]: item[1] for item in por_runfiles_list}

    return dict(por_runfiles_flag=por_runfiles_flag)
