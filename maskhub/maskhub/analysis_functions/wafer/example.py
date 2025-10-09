import numpy as np
from matplotlib import pyplot as plt
from maskhub.analysis_functions.measurement.utils import matplotlib_fig_to_png
from maskhub.analysis_functions.format import AnalysisFunctionOutput


def wafer_analysis_function_example(wafer_id: int, subdie_name: str = ""):
    random_array = np.random.random((16, 16))
    fig = plt.figure()
    plt.imshow(random_array, cmap='hot', interpolation='nearest')
    plt.close()
    return AnalysisFunctionOutput(
        output=(
            {
                "df": {
                    'die_x': [-2, 1, 0],
                    'die_y': [-2, -2, 1],
                    'ranking_overall': [2, 1, None]
                }
            }
        ),
        wafer_id=wafer_id,
        summary_plot=matplotlib_fig_to_png(fig)
    )
