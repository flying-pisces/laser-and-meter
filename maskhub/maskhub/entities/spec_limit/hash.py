import ujson
from hashlib import md5


def hash_spec_limit(spec_limit) -> str:
    includes = {'spec_id', 'analysis_function', 'analysis_key', 'bin_limits', 'criteria', 'bin_list_strategy'}
    hash_dict = {k: v for k, v in spec_limit.__dict__.items() if k in includes}
    return md5(_encode_dictionary(hash_dict)).hexdigest()


def _encode_dictionary(content_dic: dict) -> bytes:
    return ujson.dumps(
        content_dic, sort_keys=True, default=str, reject_bytes=False
    ).encode("utf-8")
