import numpy as np
from matplotlib import pyplot as plt
from maskhub.analysis_functions.measurement.utils import matplotlib_fig_to_png
from maskhub.analysis_functions.format import AnalysisFunctionOutput


def attachment_analysis_example_function(attachment_id: int, title: str = ""):
    categories = ["Speed", "Precision", "Scalability", "Stability", "Efficiency"]
    values = [4.5, 3.8, 4.2, 4.0, 3.6]

    values += values[:1]
    num_vars = len(categories)
    angles = np.linspace(0, 2 * np.pi, num_vars, endpoint=False).tolist()
    angles += angles[:1]

    fig, ax = plt.subplots(figsize=(6, 6), subplot_kw=dict(polar=True))

    ax.plot(angles, values, color="#6A5ACD", linewidth=2)
    ax.fill(angles, values, color="#6A5ACD", alpha=0.25)

    ax.set_theta_offset(np.pi / 2)
    ax.set_theta_direction(-1)

    ax.set_thetagrids(np.degrees(angles[:-1]), categories)
    ax.set_rlabel_position(0)
    ax.set_title(title or "Cool Spiderweb Plot", y=1.1)
    ax.grid(True)

    plt.close(fig)

    return AnalysisFunctionOutput(
        output={"categories": categories, "values": values},
        attachment_id=attachment_id,
        summary_plot=matplotlib_fig_to_png(fig),
    )
