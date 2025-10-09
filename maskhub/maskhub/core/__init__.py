import builtins
import platform
from pathlib import Path


def import_classes_from_folder_submodules(folder_name: str, module_name: str, class_name: str):
    """
    Searches for files matching `module_name` in `folder_name` that are exactly two levels deep,
    then imports the specified class (`class_name`) from those files.
    """
    if platform.system() == 'Windows':
        folder_slash = "\\"
    else:
        folder_slash = "/"
    fs = [
        str(f.with_suffix("")).replace(folder_slash, ".")
        for f in Path(folder_name).rglob(module_name)
        if _get_depth(f, folder_name) == 2
    ]
    for f in fs:
        statement = f"from {f} import {class_name} as __{f.replace('.', '_')}"
        builtins.exec(statement)


def _get_depth(path: Path, base: Path):
    return len(path.relative_to(base).parts)
