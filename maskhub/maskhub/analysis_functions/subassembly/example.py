import numpy as np
from matplotlib import pyplot as plt
from maskhub import models
from maskhub.analysis_functions.utils.queries import measurement_query
from maskhub.analysis_functions.utils.plotting import matplotlib_fig_to_png
from maskhub.analysis_functions.format import AnalysisFunctionOutput


def subassembly_analysis_lower_order_function_example(subassembly_id: int, subassembly_name: str = ""):
    subassembly_measurement_ids = [m.id for m in measurement_query(subassembly_id=subassembly_id).all()]

    # Generate data
    x = np.linspace(-5, 5, 100)
    y = np.exp(-(x**2))
    fig = plt.figure()
    plt.plot(x, y)
    plt.close()

    return AnalysisFunctionOutput(
        output=({"x": str(x), "y": str(y)}),
        subassembly_id=subassembly_id,
        meta={"measurement_ids": subassembly_measurement_ids},
        summary_plot=matplotlib_fig_to_png(fig),
    )


def subassembly_analysis_higher_order_function_example(subassembly_id: int, subassembly_name: str = ""):
    subassembly_analyses = (
        models.Analysis.query.join(
            models.measurement_analysis_association,
            models.Analysis.id == models.measurement_analysis_association.c.analysis_id,
        )
        .join(
            models.Measurement,
            models.measurement_analysis_association.c.measurement_id
            == models.Measurement.id,
        )
        .filter(models.Measurement.subassembly_id == subassembly_id)
        .all()
    )

    subassembly_analysis_ids = [a.id for a in subassembly_analyses]

    # Generate data
    x = np.linspace(-5, 5, 100)
    y = np.exp(-(x**2))
    fig = plt.figure()
    plt.plot(x, y)
    plt.close()

    return AnalysisFunctionOutput(
        output=({"x": str(x), "y": str(y)}),
        subassembly_id=subassembly_id,
        meta={"analysis_ids": subassembly_analysis_ids},
        summary_plot=matplotlib_fig_to_png(fig),
    )
