"""Reassemble chunked FFT spectra and write them as CSV."""

import csv
import struct
import sys
from pathlib import Path


MAGIC = b"SP"
VERSION = 1
HEADER = struct.Struct("<2sBHHHBH")
PACKET_SIZE = 64
HEADER_SIZE = HEADER.size
CHUNK_DATA_SIZE = PACKET_SIZE - HEADER_SIZE
SAMPLE_RATE = 800
FFT_SIZE = 4096
FIRST_BIN = 3
BIN_COUNT = 510
AXIS_COUNT = 3
SPECTRUM_SIZE = AXIS_COUNT * BIN_COUNT * 2
CHUNK_COUNT = (SPECTRUM_SIZE + CHUNK_DATA_SIZE - 1) // CHUNK_DATA_SIZE


def crc16(data):
    crc = 0xFFFF
    for byte in data:
        crc ^= byte << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) & 0xFFFF if crc & 0x8000 else (crc << 1) & 0xFFFF
    return crc


def load_bytes(path):
    data = Path(path).read_bytes()
    if MAGIC in data:
        return data

    try:
        lines = data.decode("ascii").splitlines()
    except UnicodeDecodeError:
        return data

    decoded = bytearray()
    for line in lines:
        _, separator, payload = line.partition(" ")
        hex_bytes = "".join(payload.split())
        if (
            not separator
            or len(hex_bytes) % 2
            or any(character not in "0123456789abcdefABCDEF" for character in hex_bytes)
        ):
            return data
        decoded.extend(bytes.fromhex(hex_bytes))

    return bytes(decoded)


def parse(data):
    frames = []
    chunks_by_frame = {}
    offset = 0

    while True:
        start = data.find(MAGIC, offset)
        if start < 0 or start + HEADER_SIZE > len(data):
            break

        magic, version, frame_id, chunk_id, chunk_count, payload_size, checksum = (
            HEADER.unpack_from(data, start)
        )
        packet_end = start + HEADER_SIZE + payload_size

        if (
            magic != MAGIC
            or version != VERSION
            or chunk_count != CHUNK_COUNT
            or chunk_id >= chunk_count
            or payload_size > CHUNK_DATA_SIZE
            or packet_end > len(data)
        ):
            offset = start + 1
            continue

        payload = data[start + HEADER_SIZE : packet_end]
        expected_size = min(CHUNK_DATA_SIZE, SPECTRUM_SIZE - chunk_id * CHUNK_DATA_SIZE)
        if (
            payload_size != expected_size
            or crc16(data[start : start + 10] + payload) != checksum
        ):
            offset = start + 1
            continue

        chunks = chunks_by_frame.setdefault(frame_id, {})
        chunks[chunk_id] = payload
        if len(chunks) == chunk_count:
            spectrum = b"".join(chunks[index] for index in range(chunk_count))
            if len(spectrum) == SPECTRUM_SIZE:
                frames.append((frame_id, spectrum))
            del chunks_by_frame[frame_id]

        offset = packet_end

    return frames


def write_csv(frames, output_path):
    with open(output_path, "w", newline="", encoding="utf-8") as output:
        writer = csv.writer(output)
        writer.writerow(("frame", "axis", "bin", "frequency_hz", "amplitude_g"))

        for frame_id, spectrum in frames:
            values = struct.unpack("<" + "H" * (AXIS_COUNT * BIN_COUNT), spectrum)
            for axis, axis_name in enumerate("XYZ"):
                axis_start = axis * BIN_COUNT
                for index in range(BIN_COUNT):
                    bin_number = FIRST_BIN + index
                    magnitude_mg = values[axis_start + index]
                    writer.writerow(
                        (
                            frame_id,
                            axis_name,
                            bin_number,
                            bin_number * SAMPLE_RATE / FFT_SIZE,
                            magnitude_mg / 1000.0,
                        )
                    )


def main():
    if len(sys.argv) not in (2, 3):
        print(f"Usage: {sys.argv[0]} <uart_capture> [output.csv]", file=sys.stderr)
        return 2

    frames = parse(load_bytes(sys.argv[1]))
    if not frames:
        print("No complete, valid spectrum frames found.", file=sys.stderr)
        return 1

    output_path = Path(sys.argv[2]) if len(sys.argv) == 3 else Path(sys.argv[1]).with_suffix(".csv")
    write_csv(frames, output_path)
    print(f"Wrote {len(frames)} spectrum frame(s) to {output_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
