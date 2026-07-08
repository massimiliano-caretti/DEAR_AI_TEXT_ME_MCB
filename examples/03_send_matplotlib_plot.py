"""Example 03 — Send a rendered plot as an inline image.

The library is plotting-framework agnostic: it only moves bytes. Here we render
a Matplotlib figure to PNG *in memory* and hand those bytes to the messenger.
The same pattern works with Plotly, PIL, or any tool that can emit PNG bytes.

Requires the optional 'examples' extra::

    pip install "dear-ai-text-me[examples]"
    python examples/02_send_matplotlib_plot.py
"""

from __future__ import annotations

import io

import matplotlib

matplotlib.use("Agg")  # headless backend: no display needed
import matplotlib.pyplot as plt  # noqa: E402  (import after backend selection)

from dear_ai_text_me import Messenger  # noqa: E402


def render_demo_plot() -> bytes:
    """Render a small demo figure and return it as PNG bytes."""
    figure, axis = plt.subplots(figsize=(6, 4))
    axis.plot([0, 1, 2, 3, 4], [0, 1, 4, 9, 16], marker="o")
    axis.set_title("Training loss (demo)")
    axis.set_xlabel("epoch")
    axis.set_ylabel("loss")
    axis.grid(True, alpha=0.3)

    buffer = io.BytesIO()
    figure.savefig(buffer, format="png", dpi=120, bbox_inches="tight")
    plt.close(figure)  # free the figure to avoid leaking memory
    return buffer.getvalue()


def main() -> None:
    png_bytes = render_demo_plot()
    with Messenger.from_env() as bot:
        bot.send_image(
            png_bytes,
            caption="Loss after the latest run 📉",
            filename="loss_curve.png",
        )
        print("Plot sent.")


if __name__ == "__main__":
    main()
