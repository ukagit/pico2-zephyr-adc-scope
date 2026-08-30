#!/usr/bin/env python3

import argparse
import struct
import sys
import time
import serial


MAGIC = b"ADC1"

# uint32 magic
# uint32 sequence
# uint32 sample_rate
# uint16 sample_count
# uint16 flags
# uint32 dropped_blocks
HEADER = struct.Struct("<IIIHHI")


def read_exact(port, size):
    """Genau size Bytes vom USB-Port lesen."""

    data = bytearray()

    while len(data) < size:
        chunk = port.read(size - len(data))

        if not chunk:
            raise TimeoutError(f"USB timeout: {len(data)} von {size} Bytes empfangen")

        data.extend(chunk)

    return bytes(data)


def find_magic(port):
    """Im Datenstrom nach der Frame-Kennung ADC1 suchen."""

    window = bytearray()

    while True:
        window.extend(read_exact(port, 1))

        if len(window) > len(MAGIC):
            del window[0]

        if bytes(window) == MAGIC:
            return


def main():
    parser = argparse.ArgumentParser(description="Pico 2 W ADC-DMA Reader")

    parser.add_argument(
        "--port",
        default="/dev/ttyACM0",
        help="CDC-ACM-Port, Standard: /dev/ttyACM0",
    )

    parser.add_argument(
        "--blocks",
        type=int,
        default=100,
        help="Anzahl der DMA-Blöcke",
    )

    parser.add_argument(
        "--output",
        default="capture.raw",
        help="Ausgabedatei für uint16-Samples",
    )

    args = parser.parse_args()

    if args.blocks <= 0:
        parser.error("--blocks muss größer als 0 sein")

    try:
        port = serial.Serial(
            args.port,
            baudrate=115200,
            timeout=5,
        )
    except serial.SerialException as error:
        print(
            f"Port konnte nicht geöffnet werden: {error}",
            file=sys.stderr,
        )
        return 1

    try:
        with port, open(args.output, "wb") as output:
            time.sleep(1.0)

            port.write(b"\r\n")
            port.flush()
            time.sleep(0.2)

            port.reset_input_buffer()

            command = f"adc start {args.blocks}\r"
            port.write(command.encode("ascii"))
            port.flush()

            total_samples = 0

            for expected_block in range(args.blocks):
                find_magic(port)

                header_rest = read_exact(
                    port,
                    HEADER.size - len(MAGIC),
                )

                header_data = MAGIC + header_rest

                (
                    magic,
                    sequence,
                    sample_rate,
                    sample_count,
                    flags,
                    dropped_blocks,
                ) = HEADER.unpack(header_data)

                if magic != 0x31434441:
                    raise RuntimeError("Ungültige Frame-Kennung")

                sample_data = read_exact(
                    port,
                    sample_count * 2,
                )

                output.write(sample_data)
                total_samples += sample_count

                print(
                    f"\rBlock {expected_block + 1:4d}/"
                    f"{args.blocks}  "
                    f"Sequence={sequence:6d}  "
                    f"Rate={sample_rate:6d}  "
                    f"Samples={sample_count:4d}  "
                    f"Dropped={dropped_blocks}",
                    end="",
                    file=sys.stderr,
                    flush=True,
                )

            print(file=sys.stderr)

            duration = total_samples / sample_rate

            print(f"Datei       : {args.output}")
            print(f"Blöcke      : {args.blocks}")
            print(f"Samples     : {total_samples}")
            print(f"Samplerate  : {sample_rate} Samples/s")
            print(f"Dauer       : {duration:.6f} s")
            print(f"Dateigröße  : {total_samples * 2} Bytes")

    except (
        TimeoutError,
        RuntimeError,
        OSError,
        serial.SerialException,
    ) as error:
        print(f"\nFehler: {error}", file=sys.stderr)
        return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
