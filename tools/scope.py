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
            raise TimeoutError(f"USB timeout: {len(data)} von {size} Bytes empfangen")

        data.extend(chunk)

    return bytes(data)


def find_magic(port):
    window = bytearray()

    while True:
        window.extend(read_exact(port, 1))

        if len(window) > len(MAGIC):
            del window[0]

        if bytes(window) == MAGIC:
            return


def capture(port_name):
    with serial.Serial(
        port_name,
        baudrate=115200,
        timeout=5,
    ) as port:
        # CDC und Shell Zeit zum Starten geben
        time.sleep(1.0)

        port.write(b"\r\n")
        port.flush()
        time.sleep(0.2)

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
            raise RuntimeError("Ungültiger Frame-Header")

        raw_data = read_exact(
            port,
            sample_count * 2,
        )

    samples = np.frombuffer(
        raw_data,
        dtype="<u2",
    ).copy()

    samples &= 0x0FFF

    return samples, sample_rate, sequence, dropped


def calculate_fft(voltage, sample_rate):
    signal = voltage - voltage.mean()

    window = np.hanning(len(signal))
    windowed = signal * window

    spectrum = np.fft.rfft(windowed)
    frequency = np.fft.rfftfreq(
        len(signal),
        d=1.0 / sample_rate,
    )

    # Amplitude als Scheitelwert in Volt
    amplitude = 2.0 * np.abs(spectrum) / window.sum()

    amplitude[0] = 0

    peak_index = np.argmax(amplitude)

    # Parabolische Interpolation zwischen FFT-Bins
    interpolated_index = float(peak_index)

    if 1 <= peak_index < len(amplitude) - 1:
        left = amplitude[peak_index - 1]
        center = amplitude[peak_index]
        right = amplitude[peak_index + 1]

        denominator = left - 2.0 * center + right

        if denominator != 0:
            correction = 0.5 * (left - right) / denominator

            interpolated_index += correction

    frequency_resolution = sample_rate / len(signal)

    peak_frequency = interpolated_index * frequency_resolution

    return (
        frequency,
        amplitude,
        peak_frequency,
        peak_index,
    )


def main():
    parser = argparse.ArgumentParser(description="Pico 2 W USB ADC Scope")

    parser.add_argument(
        "--port",
        default="/dev/ttyACM0",
        help="CDC-Port",
    )

    parser.add_argument(
        "--time-us",
        type=float,
        default=500,
        help="Angezeigte Zeit in Mikrosekunden",
    )

    parser.add_argument(
        "--freq-max",
        type=float,
        default=100_000,
        help="Maximale FFT-Frequenz in Hz",
    )

    parser.add_argument(
        "--save",
        help="Grafik zusätzlich als PNG speichern",
    )

    args = parser.parse_args()

    try:
        (
            samples,
            sample_rate,
            sequence,
            dropped,
        ) = capture(args.port)

    except (
        OSError,
        RuntimeError,
        TimeoutError,
        serial.SerialException,
    ) as error:
        print(f"Fehler: {error}")
        return 1

    voltage = samples.astype(np.float64) * ADC_REFERENCE / ADC_MAX

    time_axis_us = np.arange(len(voltage)) / sample_rate * 1e6

    (
        frequency,
        amplitude,
        peak_frequency,
        peak_index,
    ) = calculate_fft(
        voltage,
        sample_rate,
    )

    voltage_min = voltage.min()
    voltage_max = voltage.max()
    voltage_mean = voltage.mean()
    voltage_pp = np.ptp(voltage)
    voltage_rms_ac = np.sqrt(np.mean((voltage - voltage_mean) ** 2))

    print()
    print("Pico ADC Scope")
    print("==============================")
    print(f"Samplerate   : {sample_rate} S/s")
    print(f"Samples      : {len(samples)}")
    print(f"Messdauer    : {len(samples) / sample_rate * 1000:.3f} ms")
    print(f"Frequenz     : {peak_frequency:.2f} Hz")
    print(f"Minimum      : {voltage_min:.4f} V")
    print(f"Maximum      : {voltage_max:.4f} V")
    print(f"Mittelwert   : {voltage_mean:.4f} V")
    print(f"Spitze-Spitze: {voltage_pp:.4f} V")
    print(f"AC RMS       : {voltage_rms_ac:.4f} V")
    print(f"Dropped      : {dropped}")
    print()

    figure, axes = plt.subplots(
        2,
        1,
        figsize=(11, 8),
    )

    axes[0].plot(
        time_axis_us,
        voltage,
        linewidth=1.2,
    )

    axes[0].set_xlim(
        0,
        min(args.time_us, time_axis_us[-1]),
    )

    margin = max(voltage_pp * 0.1, 0.05)

    axes[0].set_ylim(
        voltage_min - margin,
        voltage_max + margin,
    )

    axes[0].set_title(f"ADC Scope – {peak_frequency:.2f} Hz, {voltage_pp:.3f} Vpp")

    axes[0].set_xlabel("Zeit [µs]")
    axes[0].set_ylabel("Spannung [V]")
    axes[0].grid(True)

    axes[1].plot(
        frequency / 1000,
        amplitude,
        linewidth=1.2,
    )

    axes[1].set_xlim(
        0,
        args.freq_max / 1000,
    )

    axes[1].set_title(f"FFT – Maximum bei {peak_frequency:.2f} Hz")

    axes[1].set_xlabel("Frequenz [kHz]")
    axes[1].set_ylabel("Scheitelamplitude [V]")
    axes[1].grid(True)

    axes[1].axvline(
        peak_frequency / 1000,
        color="red",
        linestyle="--",
        linewidth=1,
    )

    figure.tight_layout()

    if args.save:
        figure.savefig(
            args.save,
            dpi=150,
        )
        print(f"Grafik gespeichert: {args.save}")

    plt.show()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
