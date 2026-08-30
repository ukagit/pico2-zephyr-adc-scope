#!/usr/bin/env python3

import argparse
import struct
import time

import matplotlib.pyplot as plt
import numpy as np
import serial


MAGIC = b"ADC1"
HEADER = struct.Struct("<IIIHHI")

ADC_REFERENCE = 3.3
ADC_MAX = 4095


def read_exact(port, size):
    data = bytearray()

    while len(data) < size:
        chunk = port.read(size - len(data))

        if not chunk:
            raise TimeoutError(f"USB timeout: {len(data)} von {size} Bytes")

        data.extend(chunk)

    return bytes(data)


def find_magic(port):
    window = bytearray()

    while True:
        window.extend(read_exact(port, 1))

        if len(window) > 4:
            del window[0]

        if bytes(window) == MAGIC:
            return


def capture_one_block(port):
    port.reset_input_buffer()

    port.write(b"adc start 1\r\n")
    port.flush()

    find_magic(port)

    header_rest = read_exact(
        port,
        HEADER.size - len(MAGIC),
    )

    (
        magic,
        sequence,
        sample_rate,
        sample_count,
        flags,
        dropped,
    ) = HEADER.unpack(MAGIC + header_rest)

    if magic != 0x31434441:
        raise RuntimeError("Ungültiger Header")

    sample_bytes = read_exact(
        port,
        sample_count * 2,
    )

    samples = np.frombuffer(
        sample_bytes,
        dtype="<u2",
    ).copy()

    samples &= 0x0FFF

    return (
        samples,
        sample_rate,
        sequence,
        dropped,
    )


def calculate_fft(voltage, sample_rate):
    signal = voltage - voltage.mean()
    window = np.hanning(len(signal))

    spectrum = np.fft.rfft(signal * window)

    frequency = np.fft.rfftfreq(
        len(signal),
        d=1.0 / sample_rate,
    )

    amplitude = 2.0 * np.abs(spectrum) / window.sum()

    amplitude[0] = 0

    peak = np.argmax(amplitude)
    interpolated_peak = float(peak)

    if 1 <= peak < len(amplitude) - 1:
        left = amplitude[peak - 1]
        center = amplitude[peak]
        right = amplitude[peak + 1]

        denominator = left - 2 * center + right

        if denominator != 0:
            correction = 0.5 * (left - right) / denominator
            interpolated_peak += correction

    peak_frequency = interpolated_peak * sample_rate / len(signal)

    return frequency, amplitude, peak_frequency


def trigger_signal(
    voltage,
    sample_rate,
    time_us,
):
    display_samples = int(sample_rate * time_us / 1e6)

    display_samples = max(
        10,
        min(display_samples, len(voltage)),
    )

    # Trigger ungefähr in der Signalmitte
    trigger_level = (voltage.min() + voltage.max()) / 2.0

    # Steigende Flanke suchen
    crossings = (
        np.where((voltage[:-1] < trigger_level) & (voltage[1:] >= trigger_level))[0] + 1
    )

    trigger_index = 0

    for crossing in crossings:
        if crossing + display_samples <= len(voltage):
            trigger_index = crossing
            break

    end_index = trigger_index + display_samples

    triggered_voltage = voltage[trigger_index:end_index]

    triggered_time = np.arange(len(triggered_voltage)) / sample_rate * 1e6

    return (
        triggered_time,
        triggered_voltage,
        trigger_level,
    )


def main():
    parser = argparse.ArgumentParser(description="Pico 2 W ADC Live Scope")

    parser.add_argument(
        "--port",
        default="/dev/ttyACM0",
    )

    parser.add_argument(
        "--fps",
        type=float,
        default=5.0,
        help="Aktualisierungen pro Sekunde",
    )

    parser.add_argument(
        "--time-us",
        type=float,
        default=500.0,
    )

    parser.add_argument(
        "--freq-max",
        type=float,
        default=100_000.0,
    )

    args = parser.parse_args()

    update_period = 1.0 / args.fps

    port = serial.Serial(
        args.port,
        baudrate=115200,
        timeout=5,
    )

    try:
        # USB CDC und Shell initialisieren
        time.sleep(1.0)

        port.write(b"\r\n")
        port.flush()
        time.sleep(0.2)

        port.reset_input_buffer()

        figure, axes = plt.subplots(
            2,
            1,
            figsize=(11, 8),
        )

        (scope_line,) = axes[0].plot(
            [],
            [],
            linewidth=1.2,
        )

        trigger_line = axes[0].axhline(
            0,
            color="orange",
            linestyle=":",
            linewidth=1,
        )

        (fft_line,) = axes[1].plot(
            [],
            [],
            linewidth=1.2,
        )

        peak_line = axes[1].axvline(
            0,
            color="red",
            linestyle="--",
            linewidth=1,
        )

        axes[0].set_xlabel("Zeit [µs]")
        axes[0].set_ylabel("Spannung [V]")
        axes[0].set_xlim(0, args.time_us)
        axes[0].grid(True)

        axes[1].set_xlabel("Frequenz [kHz]")
        axes[1].set_ylabel("Amplitude [V]")
        axes[1].set_xlim(
            0,
            args.freq_max / 1000,
        )
        axes[1].grid(True)

        figure.tight_layout()
        plt.show(block=False)

        while plt.fignum_exists(figure.number):
            start_time = time.monotonic()

            try:
                (
                    samples,
                    sample_rate,
                    sequence,
                    dropped,
                ) = capture_one_block(port)

            except TimeoutError as error:
                print(error)
                time.sleep(1)
                continue

            voltage = samples.astype(np.float64) * ADC_REFERENCE / ADC_MAX

            (
                time_axis,
                scope_voltage,
                trigger_level,
            ) = trigger_signal(
                voltage,
                sample_rate,
                args.time_us,
            )

            (
                frequency,
                amplitude,
                peak_frequency,
            ) = calculate_fft(
                voltage,
                sample_rate,
            )

            voltage_min = voltage.min()
            voltage_max = voltage.max()
            voltage_mean = voltage.mean()
            voltage_pp = np.ptp(voltage)

            scope_line.set_data(
                time_axis,
                scope_voltage,
            )

            trigger_line.set_ydata([trigger_level, trigger_level])

            margin = max(
                voltage_pp * 0.1,
                0.05,
            )

            axes[0].set_ylim(
                voltage_min - margin,
                voltage_max + margin,
            )

            axes[0].set_title(
                f"Live Scope | "
                f"{peak_frequency:.1f} Hz | "
                f"{voltage_pp:.3f} Vpp | "
                f"Offset {voltage_mean:.3f} V"
            )

            fft_line.set_data(
                frequency / 1000,
                amplitude,
            )

            visible = frequency <= args.freq_max

            fft_max = amplitude[visible].max()

            axes[1].set_ylim(
                0,
                max(fft_max * 1.15, 0.01),
            )

            peak_line.set_xdata(
                [
                    peak_frequency / 1000,
                    peak_frequency / 1000,
                ]
            )

            axes[1].set_title(f"FFT | Sequence {sequence} | Dropped {dropped}")

            figure.canvas.draw_idle()
            plt.pause(0.001)

            elapsed = time.monotonic() - start_time

            remaining = update_period - elapsed

            if remaining > 0:
                time.sleep(remaining)

    except KeyboardInterrupt:
        pass

    finally:
        port.close()
        plt.close("all")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
