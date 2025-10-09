import numpy as np
from matplotlib import pyplot as plt
from maskhub import models
from maskhub.analysis_functions.measurement.utils import matplotlib_fig_to_png
from maskhub.analysis_functions.format import AnalysisFunctionOutput


def device_analysis_function_example(device_id: int, title: str = ""):
    x = np.linspace(-5, 5, 300)
    y = np.exp(-(x**2))

    fig, ax = plt.subplots()
    ax.plot(x, y, color="#FF6F61", linewidth=2, label="Gaussian Curve")
    ax.fill_between(x, y, color="#FF6F61", alpha=0.3)
    ax.set_title(title or "Cool Gaussian Plot")
    ax.set_xlabel("x")
    ax.set_ylabel("y = exp(-x²)")
    ax.grid(True)
    ax.legend()

    plt.close(fig)

    return AnalysisFunctionOutput(
        output={"x": str(x), "y": str(y)},
        device_id=device_id,
        summary_plot=matplotlib_fig_to_png(fig),
        meta={"measurement_ids": [models.Device.query.get(device_id).measurements[0].id]},
    )
