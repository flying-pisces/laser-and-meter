import numpy as np
import json


def validate_json_serializable(obj: dict):
    for key, value in obj.items():
        try:
            _ = json.dumps(value)  # Attempt to serialize, discard result
            print(f"key {key} is {type(value)}")
        except Exception:
            print(f"key {key} is not JSON serializable, is {type(value)}")


def ensure_json_serializable(obj: dict):
    if isinstance(obj, dict):
        return {k: ensure_json_serializable(v) for k, v in obj.items()}
    elif isinstance(obj, list):
        return [ensure_json_serializable(i) for i in obj]
    elif isinstance(obj, (np.integer, np.int64, np.int32)):
        return int(obj)
    elif isinstance(obj, (np.floating, np.float64, np.float32)):
        return float(obj)
    elif isinstance(obj, np.ndarray):
        return ensure_json_serializable(obj.tolist())
    else:
        return obj
