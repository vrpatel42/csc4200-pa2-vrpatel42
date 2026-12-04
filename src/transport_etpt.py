"""The transport seam over ETP-T (Specification, Section 9).

CSC 4200/5200 PA2 starter (Python).
This is the ONLY file in your PA2 project
that may use the socket module.
"""

import socket
import time

import etpt

_WINDOW = 8


class ConnectionClosed(Exception):
    """The peer's FIN arrived."""

    def __init__(self, clean):
        super().__init__("connection closed by peer")
        self.clean = clean


class TransportError(ConnectionError):
    """The peer stopped responding."""


class Connection:
    """Maintain the state of an ETP-T connection."""

    def __init__(self, sock, peer):
        self.sock = sock
        self.peer = peer

        # Sender and receiver state
        self.send_seq = 1
        self.recv_seq = 1
        self.window = _WINDOW

        # Timer state
        self.rto = etpt.INIT_RTO
        self.srtt = None
        self.rttvar = None
        self.last_received = time.monotonic()

        # Connection state
        self.peer_fin = False
        self.closed = False

        # Receive buffer
        self.recv_buffer = bytearray()

        # Statistics
        self.counters = {
            "segments_sent": 0,
            "retransmissions": 0,
            "timeouts": 0,
            "acks_sent": 0,
            "rtt_samples": 0,
            "segments_received": 0,
            "duplicates": 0,
            "out_of_order": 0,
            "checksum_failures": 0,
            "invalid": 0,
        }


def set_window(w):
    """The sender's window, in segments (1..1024)."""

    global _WINDOW

    if not 1 <= int(w) <= 1024:
        raise ValueError("window must be 1..1024")

    _WINDOW = int(w)


def _send_segment(conn, flags, seq, ack, payload=b""):
    """Encode and send one ETP-T segment."""

    segment = etpt.encode(flags, seq, ack, payload)

    conn.sock.sendto(segment, conn.peer)

    if flags & (etpt.SYN | etpt.FIN) or payload:
        conn.counters["segments_sent"] += 1

    elif flags & etpt.ACK:
        conn.counters["acks_sent"] += 1


def _receive_segment(conn, deadline):
    """Wait for a valid segment from the connected peer."""

    while True:
        remaining = deadline - time.monotonic()

        if remaining <= 0:
            return None

        conn.sock.settimeout(remaining)

        try:
            datagram, peer = conn.sock.recvfrom(65536)

        except socket.timeout:
            return None

        # Decode before checking the peer address.
        try:
            segment = etpt.decode(datagram)

        except etpt.Invalid as error:

            if error.reason == "checksum":
                conn.counters["checksum_failures"] += 1

            else:
                conn.counters["invalid"] += 1

            continue

        # Ignore valid datagrams from other peers.
        if peer != conn.peer:
            continue

        flags, seq, ack, payload = segment

        # Count only SYN, FIN, and payload-bearing segments.
        if flags & (etpt.SYN | etpt.FIN) or payload:
            conn.counters["segments_received"] += 1

        conn.last_received = time.monotonic()

        return segment


def _update_rtt(conn, sample):
    """Update the estimated RTT and retransmission timeout."""

    if conn.srtt is None:
        conn.srtt = sample
        conn.rttvar = sample / 2

    else:
        conn.rttvar = (
            (1 - etpt.BETA) * conn.rttvar
            + etpt.BETA * abs(conn.srtt - sample)
        )

        conn.srtt = (
            (1 - etpt.ALPHA) * conn.srtt
            + etpt.ALPHA * sample
        )

    conn.rto = conn.srtt + etpt.K * conn.rttvar

    conn.rto = max(
        etpt.MIN_RTO,
        min(etpt.MAX_RTO, conn.rto)
    )

    conn.counters["rtt_samples"] += 1


def listen(addr, port):
    """Bind a UDP socket on addr:port; return a listener."""

    listener = socket.socket(
        socket.AF_INET,
        socket.SOCK_DGRAM
    )

    try:
        listener.bind((addr, port))

    except OSError:
        listener.close()
        raise

    return listener


def accept(listener):
    """Wait for a SYN, acknowledge it, and return
    (conn, peer_address).
    """

    listener.settimeout(None)

    # Preserve counters before accepting a connection.
    invalid = 0
    checksum_failures = 0

    while True:

        datagram, peer = listener.recvfrom(65536)

        try:
            flags, seq, ack, payload = etpt.decode(datagram)

        except etpt.Invalid as error:

            if error.reason == "checksum":
                checksum_failures += 1

            else:
                invalid += 1

            continue

        # Accept only a valid SYN segment.
        if flags != etpt.SYN:
            continue

        if payload:
            continue

        if seq != 0 or ack != 0:
            continue

        # Create the connection.
        conn = Connection(listener, peer)

        # Preserve accumulated statistics.
        conn.counters["invalid"] = invalid
        conn.counters["checksum_failures"] = checksum_failures
        conn.counters["segments_received"] += 1

        conn.send_seq = 1
        conn.recv_seq = seq + 1

        # Acknowledge the SYN.
        _send_segment(
            conn,
            etpt.ACK,
            conn.send_seq,
            conn.recv_seq
        )

        return conn, peer


def connect(host, port):
    """Send a SYN until it is acknowledged; return conn.
    Raise TransportError if the peer never answers.
    """

    sock = socket.socket(
        socket.AF_INET,
        socket.SOCK_DGRAM
    )

    try:
        peer = (socket.gethostbyname(host), port)

        conn = Connection(sock, peer)

        syn_seq = 0
        expected_ack = syn_seq + 1

        retries = 0

        # One initial transmission plus MAX_RETRIES
        # retransmissions.
        while retries <= etpt.MAX_RETRIES:

            if retries > 0:
                conn.counters["retransmissions"] += 1

            sent_time = time.monotonic()

            # Send SYN.
            _send_segment(
                conn,
                etpt.SYN,
                syn_seq,
                0
            )

            deadline = sent_time + conn.rto

            # Wait for the acknowledgment.
            while True:

                segment = _receive_segment(conn, deadline)

                if segment is None:
                    break

                flags, seq, ack, payload = segment

                # Check the ACK bit and acknowledgment number.
                if (
                    flags & etpt.ACK
                    and ack == expected_ack
                    and not payload
                ):

                    # Karn's algorithm: do not measure RTT
                    # for retransmitted segments.
                    if retries == 0:
                        sample = time.monotonic() - sent_time
                        _update_rtt(conn, sample)

                    conn.send_seq = expected_ack
                    conn.recv_seq = 1

                    sock.settimeout(None)

                    return conn

            # No acknowledgment before the timeout.
            conn.counters["timeouts"] += 1

            # Stop after the ninth timeout without
            # increasing the RTO again.
            if retries == etpt.MAX_RETRIES:
                break

            retries += 1

            # Exponential timeout backoff.
            conn.rto = min(
                conn.rto * 2,
                etpt.MAX_RTO
            )

        raise TransportError(
            "Connection failed: maximum retries reached"
        )

    except Exception:
        sock.close()
        raise


def send_all(conn, data):
    """Return once every byte of data has been acknowledged."""

    # TODO: Implement in the next stage.
    raise NotImplementedError


def recv_exact(conn, n):
    """Return exactly n bytes.

    Raise ConnectionClosed(clean=...) if the peer's
    FIN arrives first.
    """

    # TODO: Implement in the next stage.
    raise NotImplementedError


def close(conn):
    """Send FIN until it is acknowledged, wait for the
    peer's FIN, linger, and release.
    """

    # TODO: Implement in a later stage.
    raise NotImplementedError


def stats(conn):
    """Return the counters of Specification Section 10."""

    result = dict(conn.counters)

    result["srtt_ms"] = (
        conn.srtt * 1000
        if conn.srtt is not None
        else 0.0
    )

    result["rto_ms"] = conn.rto * 1000

    return result