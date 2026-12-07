# ==============================================================================
# || NAME     : examples/02_send_plot_and_file.py
# || FUNCTION : Send an in-memory Matplotlib figure as an inline image and the
# ||            underlying data as a CSV document.
# ==============================================================================
"""Example 02: images and files.

The library moves bytes and does not depend on any plotting framework: any tool
that produces PNG bytes (Matplotlib, Plotly, Pillow, ...) works the same way.

Requires the ``examples`` extra::

    pip install "dear-ai-text-me[examples]"
    DEAR_AI_CHANNEL=memory python examples/02_send_plot_and_file.py
"""

from __future__ import annotations

import io
import math

import matplotlib

matplotlib.use("Agg")  # headless backend: no display needed
import matplotlib.pyplot as plt

from dear_ai_text_me import Messenger


# ******************************************************************************
# * DATA AND FIGURE
# * A synthetic loss curve rendered to PNG bytes, never touching the disk.
# ******************************************************************************
def loss_curve(epochs: int = 50) -> list[tuple[int, float]]:
    return [(e, 2.3 * math.exp(-e / 12) + 0.15) for e in range(1, epochs + 1)]


def render_png(points: list[tuple[int, float]]) -> bytes:
    figure, axis = plt.subplots(figsize=(6, 3.5))
    axis.plot([p[0] for p in points], [p[1] for p in points], linewidth=2)
    axis.set(xlabel="epoch", ylabel="loss", title="Training loss")
    axis.grid(alpha=0.3)
    buffer = io.BytesIO()
    figure.savefig(buffer, format="png", dpi=120, bbox_inches="tight")
    plt.close(figure)
    return buffer.getvalue()


def to_csv(points: list[tuple[int, float]]) -> bytes:
    rows = ["epoch,loss", *(f"{e},{loss:.5f}" for e, loss in points)]
    return ("\n".join(rows) + "\n").encode()


# ******************************************************************************
# * MAIN
# * send_image: compressed inline preview. send_file: exact bytes, any type.
# ******************************************************************************
def main() -> None:
    points = loss_curve()
    with Messenger.from_env() as bot:
        bot.send_image(render_png(points), "Loss after 50 epochs", filename="loss.png")
        bot.send_file(to_csv(points), "Raw values", filename="loss.csv")
        # A path works too, e.g. bot.send_file("results/report.pdf").
    print("Plot and CSV sent.")


if __name__ == "__main__":
    main()
