"""
Hashing methods which handle analysis deduplication
"""
import io
import ujson
from hashlib import md5


def hash_input(function_name: str, parameters: dict) -> str:
    parameters_encoded = _encode_dictionary(parameters)
    function_encoded = _encode_dictionary(dict(function_name=function_name))

    return md5(parameters_encoded + function_encoded).hexdigest()


def hash_output(
    output: dict, meta: dict, supplementary_plots: dict, summary_plot: io.BytesIO
) -> str:
    output_encoded = _encode_dictionary(output)
    meta_encoded = _encode_dictionary(meta)
    summary_plot_encoded = str(_reset_and_read(summary_plot)).encode()

    if supplementary_plots:
        supplementary_plots_encoded = _encode_dictionary(
            {
                k: str(_reset_and_read(v)).encode()
                for k, v in supplementary_plots.items()
            }
        )
    else:
        supplementary_plots_encoded = b""

    return md5(
        output_encoded
        + meta_encoded
        + summary_plot_encoded
        + supplementary_plots_encoded
    ).hexdigest()


def _encode_dictionary(content_dic: dict) -> bytes:
    return ujson.dumps(
        content_dic, sort_keys=True, default=str, reject_bytes=False
    ).encode("utf-8")


def _reset_and_read(buffer: io.BytesIO) -> bytes:
    data = buffer.read()
    buffer.seek(0)
    return data
