import numpy as np
from maskhub import models
from maskhub.analysis_functions.utils.plotting import matplotlib_fig_to_png
from maskhub.analysis_functions.format import AnalysisFunctionOutput
from matplotlib import pyplot as plt


def device_group_analysis_function_example(device_group_id: int, title: str = ""):
    Y, X = np.mgrid[-3:3:100j, -3:3:100j]
    U = -1 - X**2 + Y
    V = 1 + X - Y**2

    fig, ax = plt.subplots(figsize=(6, 6))
    ax.streamplot(X, Y, U, V, color=U, linewidth=1.5, cmap="cool")
    ax.set_title(title or "Cool Vector Stream Plot")
    plt.close(fig)

    return AnalysisFunctionOutput(
        output={"shape_X": str(X.shape), "shape_Y": str(Y.shape)},
        device_group_id=device_group_id,
        summary_plot=matplotlib_fig_to_png(fig),
        meta={"measurement_ids": [models.Measurement.query.first().id]},
    )
