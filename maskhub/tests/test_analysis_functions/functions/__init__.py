import pytest


def approximate_dictionary_values(data: dict, rel: float) -> dict:
    if isinstance(data, dict):
        for key, value in data.items():
            data[key] = approximate_dictionary_values(value, rel)
    elif isinstance(data, list):
        data = [approximate_dictionary_values(item, rel) for item in data]
    elif isinstance(data, float):
        data = pytest.approx(data, rel, nan_ok=True)
    return data
