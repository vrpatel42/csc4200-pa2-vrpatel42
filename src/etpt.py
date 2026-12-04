
import struct

VERSION = 1

HEADER = struct.Struct("!BBHIIHH")
HEADER_SIZE = HEADER.size
MAX_PAYLOAD = 1024

# FLAGS bits (Specification, Section 3)
SYN, ACK, FIN = 0x01, 0x02, 0x04

# Timer and protocol constants
INIT_RTO = 0.5
MIN_RTO = 0.1
MAX_RTO = 2.0
ALPHA = 1 / 8
BETA = 1 / 4
K = 4
MAX_RETRIES = 8
LINGER = 2.0
PEER_FIN_WAIT = 10.0
IDLE_TIMEOUT = 30.0


def checksum(data):
    """Calculate the RFC 1071 Internet checksum."""

    # Pad an odd-length input with a zero byte.
    if len(data) % 2 != 0:
        data += b"\x00"

    total = 0

    # Add each 16-bit big-endian word.
    for i in range(0, len(data), 2):
        word = (data[i] << 8) | data[i + 1]
        total += word

    # Fold carry bits back into the lower 16 bits.
    while total >> 16:
        total = (total & 0xFFFF) + (total >> 16)

    # Return the one's complement.
    return (~total) & 0xFFFF


def encode(flags, seq, ack, payload=b""):
    """Return one complete segment with its checksum."""

    length = len(payload)

    if length > MAX_PAYLOAD:
        raise ValueError("Payload exceeds maximum size")

    # Create the header with CHECKSUM initially zero.
    header = HEADER.pack(
        VERSION,
        flags,
        0,
        seq,
        ack,
        length,
        0
    )

    # Calculate checksum over header and payload.
    calculated_checksum = checksum(header + payload)

    # Rebuild the header with the calculated checksum.
    header = HEADER.pack(
        VERSION,
        flags,
        0,
        seq,
        ack,
        length,
        calculated_checksum
    )

    return header + payload


class Invalid(Exception):
    """Raised by decode for an invalid segment."""

    def __init__(self, reason):
        super().__init__(reason)
        self.reason = reason


def decode(datagram):
    """Return (flags, seq, ack, payload) for a valid segment."""

    # Step 1: Check minimum datagram size.
    if len(datagram) < HEADER_SIZE:
        raise Invalid("short")

    # Step 2: Verify checksum.
    if checksum(datagram) != 0:
        raise Invalid("checksum")

    # Step 3: Unpack the header.
    version, flags, reserved, seq, ack, length, received_checksum = (
        HEADER.unpack_from(datagram)
    )

    # Step 4: Validate the protocol version.
    if version != VERSION:
        raise Invalid("header")

    # Reserved fields and unknown flag bits are ignored
    # on receipt, according to the specification.

    # Step 5: Validate maximum payload length.
    if length > MAX_PAYLOAD:
        raise Invalid("header")

    # Step 6: Validate actual datagram length.
    if len(datagram) != HEADER_SIZE + length:
        raise Invalid("header")

    # Step 7: Extract the payload.
    payload = datagram[HEADER_SIZE:]

    return flags, seq, ack, payload

