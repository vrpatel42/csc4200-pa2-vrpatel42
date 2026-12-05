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
        self.base = 1
        self.window = _WINDOW

        # Outstanding reliable segments
        self.outstanding = {}

        # Timer state
        self.rto = etpt.INIT_RTO
        self.srtt = None
        self.rttvar = None
        self.timer_deadline = None
        self.consecutive_timeouts = 0
        self.last_received = time.monotonic()

        # Connection state
        self.peer_fin = False
        self.local_fin = False
        self.closed = False
        self.failed = False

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


def _send_ack(conn):
    """Send a pure cumulative acknowledgment."""

    _send_segment(
        conn,
        etpt.ACK,
        conn.send_seq,
        conn.recv_seq
    )


def _send_reliable(conn, flags, payload=b""):
    """Send a new reliable segment and track it."""

    if len(conn.outstanding) >= conn.window:
        raise TransportError("Sender window is full")

    seq = conn.send_seq
    sent_time = time.monotonic()

    ack = conn.recv_seq if flags & etpt.ACK else 0

    _send_segment(
        conn,
        flags,
        seq,
        ack,
        payload
    )

    conn.outstanding[seq] = {
        "flags": flags,
        "payload": payload,
        "sent_time": sent_time,
        "retransmitted": False,
    }

    conn.send_seq += 1

    # Start the timer only if it is not already running.
    if conn.timer_deadline is None:
        conn.timer_deadline = sent_time + conn.rto


def _process_segment(conn, segment):
    """Process incoming ACKs, data, SYNs and FINs."""

    flags, seq, ack, payload = segment

    now = conn.last_received

    # ----------------------------------------
    # Process the acknowledgment independently.
    # ----------------------------------------

    if flags & etpt.ACK:

        if conn.base < ack <= conn.send_seq:

            # Take one RTT sample from segment ACK - 1.
            acknowledged = conn.outstanding.get(ack - 1)

            if acknowledged is not None:

                if not acknowledged["retransmitted"]:

                    sample = now - acknowledged["sent_time"]

                    _update_rtt(conn, sample)

            # Remove all cumulatively acknowledged segments.
            for outstanding_seq in list(conn.outstanding):

                if outstanding_seq < ack:
                    del conn.outstanding[outstanding_seq]

            conn.base = ack

            # An advancing ACK resets the retry counter.
            conn.consecutive_timeouts = 0

            # Restart or stop the retransmission timer.
            if conn.outstanding:
                conn.timer_deadline = now + conn.rto

            else:
                conn.timer_deadline = None

    # ----------------------------------------
    # Process reliable incoming segments.
    # ----------------------------------------

    reliable = bool(
        flags & (etpt.SYN | etpt.FIN) or payload
    )

    if not reliable:
        return

    if seq == conn.recv_seq:

        # Deliver payload exactly once and in order.
        if payload:
            conn.recv_buffer.extend(payload)

        conn.recv_seq += 1

        if flags & etpt.FIN:
            conn.peer_fin = True

    elif seq < conn.recv_seq:

        # Includes duplicate SYNs, data and FINs.
        conn.counters["duplicates"] += 1

    else:

        # Go-Back-N: discard out-of-order segments.
        conn.counters["out_of_order"] += 1

    # Always acknowledge a valid reliable segment.
    _send_ack(conn)


def _handle_timeout(conn):
    """Retransmit outstanding segments using Go-Back-N."""

    if not conn.outstanding:
        conn.timer_deadline = None
        return

    conn.counters["timeouts"] += 1

    conn.consecutive_timeouts += 1

    # Allow eight retransmissions after the initial send.
    if conn.consecutive_timeouts > etpt.MAX_RETRIES:

        conn.failed = True

        raise TransportError(
            "Maximum retransmission retries reached"
        )

    # Retransmit every outstanding segment in sequence order.
    for seq in sorted(conn.outstanding):

        segment = conn.outstanding[seq]

        flags = segment["flags"]
        payload = segment["payload"]

        ack = conn.recv_seq if flags & etpt.ACK else 0

        _send_segment(
            conn,
            flags,
            seq,
            ack,
            payload
        )

        segment["retransmitted"] = True

        conn.counters["retransmissions"] += 1

    # Exponential backoff.
    conn.rto = min(
        conn.rto * 2,
        etpt.MAX_RTO
    )

    # Restart the single retransmission timer.
    conn.timer_deadline = time.monotonic() + conn.rto


def _event_loop(conn, deadline=None, check_idle=False):
    """Process an incoming segment or an expired timer."""

    if conn.closed:
        raise TransportError("Connection is closed")

    if conn.failed:
        raise TransportError("Connection has failed")

    now = time.monotonic()

    # Handle an already-expired retransmission timer.
    if conn.timer_deadline is not None:

        if now >= conn.timer_deadline:
            _handle_timeout(conn)
            return

    deadlines = []

    if deadline is not None:
        deadlines.append(deadline)

    if conn.timer_deadline is not None:
        deadlines.append(conn.timer_deadline)

    if check_idle:

        idle_deadline = (
            conn.last_received + etpt.IDLE_TIMEOUT
        )

        deadlines.append(idle_deadline)

        if now >= idle_deadline:

            conn.failed = True

            raise TransportError(
                "Connection idle timeout"
            )

    if not deadlines:
        deadlines.append(now + etpt.IDLE_TIMEOUT)

    wait_until = min(deadlines)

    segment = _receive_segment(conn, wait_until)

    if segment is not None:

        _process_segment(conn, segment)

        return

    now = time.monotonic()

    # Handle retransmission timer expiration.
    if conn.timer_deadline is not None:

        if now >= conn.timer_deadline:

            _handle_timeout(conn)

            return

    # Handle receiver idle timeout.
    if check_idle:

        if now - conn.last_received >= etpt.IDLE_TIMEOUT:

            conn.failed = True

            raise TransportError(
                "Connection idle timeout"
            )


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

        # Ignore unknown flag bits.
        known_flags = flags & (
            etpt.SYN | etpt.ACK | etpt.FIN
        )

        if known_flags != etpt.SYN:
            continue

        if payload:
            continue

        if seq != 0 or ack != 0:
            continue

        conn = Connection(listener, peer)

        conn.counters["invalid"] = invalid

        conn.counters["checksum_failures"] = (
            checksum_failures
        )

        conn.counters["segments_received"] += 1

        conn.send_seq = 1
        conn.base = 1
        conn.recv_seq = seq + 1

        _send_ack(conn)

        return conn, peer


def connect(host, port):
    """Send a SYN until it is acknowledged."""

    sock = socket.socket(
        socket.AF_INET,
        socket.SOCK_DGRAM
    )

    try:

        peer = (socket.gethostbyname(host), port)

        conn = Connection(sock, peer)

        # SYN consumes sequence number zero.
        conn.send_seq = 0
        conn.base = 0

        _send_reliable(conn, etpt.SYN)

        # Use the shared event loop for the handshake.
        while conn.outstanding:

            _event_loop(conn)

        sock.settimeout(None)

        return conn

    except Exception:

        sock.close()

        raise


def send_all(conn, data):
    """Return once every byte of data has been acknowledged."""

    if conn.closed or conn.local_fin or conn.failed:

        raise TransportError(
            "Cannot send on this connection"
        )

    data = bytes(data)

    offset = 0

    total_length = len(data)

    while offset < total_length or conn.outstanding:

        # Fill the sender's sliding window.
        while (
            offset < total_length
            and len(conn.outstanding) < conn.window
        ):

            payload = data[
                offset:offset + etpt.MAX_PAYLOAD
            ]

            _send_reliable(
                conn,
                etpt.ACK,
                payload
            )

            offset += len(payload)

        # Process ACKs, incoming data and timer expirations.
        if conn.outstanding:

            _event_loop(conn)


def recv_exact(conn, n):
    """Return exactly n bytes.

    Raise ConnectionClosed(clean=...) if the peer's
    FIN arrives first.
    """

    if n < 0:
        raise ValueError("Read length cannot be negative")

    if n == 0:
        return b""

    if conn.closed or conn.failed:

        raise TransportError(
            "Cannot receive on this connection"
        )

    while len(conn.recv_buffer) < n:

        if conn.peer_fin:

            clean = len(conn.recv_buffer) == 0

            conn.recv_buffer.clear()

            raise ConnectionClosed(clean=clean)

        _event_loop(
            conn,
            check_idle=True
        )

    # Return exactly the requested number of bytes.
    result = bytes(conn.recv_buffer[:n])

    # Preserve remaining bytes for future reads.
    del conn.recv_buffer[:n]

    return result


def close(conn):
    """Send FIN until acknowledged, wait for peer FIN,
    linger, and release the connection.
    """

    if conn.closed:
        return

    try:

        if conn.failed:
            return

        # Finish any outstanding data transmissions.
        while conn.outstanding:

            _event_loop(conn)

        # Send our FIN as a reliable segment.
        if not conn.local_fin:

            _send_reliable(
                conn,
                etpt.FIN | etpt.ACK
            )

            conn.local_fin = True

        # Wait until our FIN has been acknowledged.
        while conn.outstanding:

            _event_loop(conn)

        # Wait up to PEER_FIN_WAIT for the peer's FIN.
        peer_deadline = (
            time.monotonic() + etpt.PEER_FIN_WAIT
        )

        while not conn.peer_fin:

            if time.monotonic() >= peer_deadline:
                break

            _event_loop(
                conn,
                deadline=peer_deadline
            )

        # Linger after both FINs have been exchanged.
        # Continue acknowledging duplicate segments.
        if conn.peer_fin:

            linger_deadline = (
                time.monotonic() + etpt.LINGER
            )

            while time.monotonic() < linger_deadline:

                _event_loop(
                    conn,
                    deadline=linger_deadline
                )

    except (TransportError, OSError):

        # close() must not report transport errors.
        pass

    finally:

        conn.closed = True

        conn.timer_deadline = None

        conn.outstanding.clear()

        conn.sock.close()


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