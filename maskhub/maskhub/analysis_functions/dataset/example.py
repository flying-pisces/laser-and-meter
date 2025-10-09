import numpy as np
from maskhub import models
from maskhub.analysis_functions.measurement.utils import matplotlib_fig_to_png
from maskhub.analysis_functions.format import AnalysisFunctionOutput
from matplotlib import pyplot as plt
from matplotlib.collections import EllipseCollection


def dataset_analysis_function_example(dataset_id: int, title_name: str = ""):
    x = np.arange(10)
    y = np.arange(15)
    X, Y = np.meshgrid(x, y)

    XY = np.column_stack((X.ravel(), Y.ravel()))

    ww = X / 10.0
    hh = Y / 15.0
    aa = X * 9

    fig, ax = plt.subplots()

    ec = EllipseCollection(
        ww, hh, aa, units="x", offsets=XY, offset_transform=ax.transData
    )
    ec.set_array((X + Y).ravel())
    ax.add_collection(ec)
    ax.autoscale_view()
    ax.set_xlabel("X")
    ax.set_ylabel("y")
    cbar = plt.colorbar(ec)
    cbar.set_label("X+Y")
    plt.title(title_name)
    plt.close()

    meta = {
        "analysis_ids": [a.id for a in models.Analysis.query.order_by(models.Analysis.id.desc()).limit(100).all()],
        "execution_flags": ["Initial value condition failed to optimize", "One screening analysis failed"],
    }
    return AnalysisFunctionOutput(
        output=({"success": 200}),
        dataset_id=dataset_id,
        summary_plot=matplotlib_fig_to_png(fig),
        meta=meta,
    )
