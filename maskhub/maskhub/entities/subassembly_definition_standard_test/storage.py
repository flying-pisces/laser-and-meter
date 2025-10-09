from maskhub.storage import get_file, store_file, delete_file


def _get_subassembly_definition_standard_test_runfile_filepath(subassembly_definition_standard_test, basename):
    return (
        f"subassembly_definition_standard_tests/{subassembly_definition_standard_test.id}/runfile/{basename}"
    )


def get_subassembly_definition_standard_test_runfile_file(subassembly_definition_standard_test, basename):
    filepath = _get_subassembly_definition_standard_test_runfile_filepath(subassembly_definition_standard_test, basename)

    return get_file(filepath)


def store_subassembly_definition_standard_test_runfile_file(subassembly_definition_standard_test, basename, content):
    filepath = _get_subassembly_definition_standard_test_runfile_filepath(subassembly_definition_standard_test, basename)

    return store_file(filepath, content)


def delete_subassembly_definition_standard_test_runfile_file(subassembly_definition_standard_test, basename):
    filepath = _get_subassembly_definition_standard_test_runfile_filepath(subassembly_definition_standard_test, basename)

    return delete_file(filepath)
