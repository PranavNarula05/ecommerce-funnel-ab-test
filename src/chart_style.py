"""Shared chart style so every PNG looks consistent (thin marks, light grid, grey text)."""
import matplotlib

matplotlib.use("Agg")          # draw to files, no window needed
import matplotlib.pyplot as plt

BLUE = "#2a78d6"      # main series
ORANGE = "#eb6834"    # second series / highlight
GREY = "#b9b8b3"      # baseline / context
TEXT = "#0b0b0b"
TEXT2 = "#52514e"


def apply():
    plt.rcParams.update({
        "figure.dpi": 110, "savefig.dpi": 150, "savefig.bbox": "tight",
        "figure.facecolor": "#fcfcfb", "axes.facecolor": "#fcfcfb",
        "font.size": 10, "axes.titlesize": 12, "axes.titleweight": "bold",
        "axes.titlelocation": "left", "axes.edgecolor": "#d6d5d0",
        "axes.labelcolor": TEXT2, "xtick.color": TEXT2, "ytick.color": TEXT2,
        "text.color": TEXT, "axes.spines.top": False, "axes.spines.right": False,
        "axes.grid": True, "grid.color": "#ebeae6", "grid.linewidth": 0.8,
        "axes.axisbelow": True,
    })
