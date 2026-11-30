"""Plot mean FFT spectra for each axis over a selected frame range."""

import argparse
import csv
from collections import defaultdict
from pathlib import Path


AXES = ("X", "Y", "Z")
REQUIRED_COLUMNS = {"frame", "axis", "bin", "frequency_hz", "amplitude_g"}


def load_average_spectra(csv_path, start_frame, end_frame):
    sums = defaultdict(float)
    counts = defaultdict(int)
    frequencies = {}
    frames = set()

    with open(csv_path, newline="", encoding="utf-8") as source:
        reader = csv.DictReader(source)
        if reader.fieldnames is None or not REQUIRED_COLUMNS.issubset(reader.fieldnames):
            raise ValueError(f"{csv_path} is missing required spectrum columns")

        for line_number, row in enumerate(reader, start=2):
            try:
                frame = int(row["frame"])
                axis = row["axis"]
                bin_number = int(row["bin"])
                frequency = float(row["frequency_hz"])
                amplitude = float(row["amplitude_g"])
            except (TypeError, ValueError) as error:
                raise ValueError(f"{csv_path}:{line_number}: invalid spectrum row") from error

            if start_frame is not None and frame < start_frame:
                continue
            if end_frame is not None and frame > end_frame:
                continue
            if axis not in AXES:
                raise ValueError(f"{csv_path}:{line_number}: unknown axis {axis!r}")

            key = (axis, bin_number)
            sums[key] += amplitude
            counts[key] += 1
            frequencies[key] = frequency
            frames.add(frame)

    if not frames:
        raise ValueError("No spectrum rows found in the selected frame range")

    averages = {}
    for axis in AXES:
        points = [
            (frequencies[key], sums[key] / counts[key])
            for key in sums
            if key[0] == axis
        ]
        averages[axis] = sorted(points)

    return frames, averages


def find_prominent_peaks(points, count):
    amplitudes = [amplitude for _, amplitude in points]
    peaks = []

    for index in range(1, len(points) - 1):
        amplitude = amplitudes[index]
        if amplitude < amplitudes[index - 1] or amplitude <= amplitudes[index + 1]:
            continue

        left_min = amplitude
        left = index - 1
        while left >= 0 and amplitudes[left] <= amplitude:
            left_min = min(left_min, amplitudes[left])
            left -= 1

        right_min = amplitude
        right = index + 1
        while right < len(points) and amplitudes[right] <= amplitude:
            right_min = min(right_min, amplitudes[right])
            right += 1

        prominence = amplitude - max(left_min, right_min)
        peaks.append((prominence, amplitude, points[index][0]))

    peaks.sort(reverse=True)
    return [(frequency, amplitude) for _, amplitude, frequency in peaks[:count]]


def main():
    argument_parser = argparse.ArgumentParser(
        description="Plot mean FFT amplitude per axis over a selected frame range."
    )
    argument_parser.add_argument(
        "csv_files",
        nargs="+",
        type=Path,
        help="one or more spectrum CSV files written by utils/parser.py",
    )
    argument_parser.add_argument("--start-frame", type=int, help="first included frame ID")
    argument_parser.add_argument("--end-frame", type=int, help="last included frame ID")
    argument_parser.add_argument(
        "--peaks",
        type=int,
        default=5,
        help="number of most prominent local peaks to mark per file and axis (default: 5)",
    )
    argument_parser.add_argument(
        "-o", "--output", type=Path, help="save the plot instead of displaying it"
    )
    args = argument_parser.parse_args()

    if (
        args.start_frame is not None
        and args.end_frame is not None
        and args.start_frame > args.end_frame
    ):
        argument_parser.error("--start-frame must not exceed --end-frame")
    if args.peaks < 0:
        argument_parser.error("--peaks must be zero or greater")

    datasets = []
    for csv_file in args.csv_files:
        try:
            frames, averages = load_average_spectra(
                csv_file, args.start_frame, args.end_frame
            )
        except (OSError, ValueError) as error:
            argument_parser.error(str(error))
        datasets.append((csv_file, frames, averages))

    import matplotlib.pyplot as plt

    figure, axes = plt.subplots(3, 1, sharex=True, figsize=(10, 8))
    for axis, axis_name in zip(axes, AXES):
        for csv_file, frames, averages in datasets:
            points = averages[axis_name]
            if not points:
                continue

            frequencies, amplitudes = zip(*points)
            (line,) = axis.plot(
                frequencies,
                amplitudes,
                linewidth=1,
                label=f"{csv_file.name} (n={len(frames)})",
            )
            for frequency, amplitude in find_prominent_peaks(points, args.peaks):
                axis.vlines(
                    frequency,
                    0,
                    amplitude,
                    color=line.get_color(),
                    linestyle="--",
                    linewidth=0.8,
                    alpha=0.7,
                )
                axis.annotate(
                    f"{frequency:.2f} Hz",
                    (frequency, amplitude),
                    xytext=(3, 5),
                    textcoords="offset points",
                    color=line.get_color(),
                    fontsize=8,
                    rotation=90,
                    va="bottom",
                    ha="left",
                )

        axis.set_title(f"{axis_name} axis")
        axis.set_ylabel("Amplitude (g)")
        axis.set_xlabel("Frequency (Hz)")
        axis.grid(True, alpha=0.3)
        axis.tick_params(axis="x", labelbottom=True)
        if axis.lines:
            axis.legend()

    figure.tight_layout()

    if args.output is not None:
        figure.savefig(args.output, dpi=150, bbox_inches="tight")
        print(f"Saved plot to {args.output}")
    else:
        plt.show()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
