# PA2 Design — ETP-T

## 1. Architecture

The segment codec is implemented in `src/etpt.py`, while the reliable UDP transport is implemented in `src/transport_etpt.py`. The `etpt-send` and `etpt-recv` programs call the transport functions, which use the codec to encode and decode segments.

The `_event_loop()` function waits for incoming datagrams or timer expiration. The connection maintains sending state, including `send_seq`, `base`, window size, outstanding segments, and retransmission timer. Receiving state includes `recv_seq`, the receive buffer, and the peer's FIN status. The connection also maintains RTT estimates and transport statistics.

## 2. Segments and the checksum

The `encode()` function constructs the 16-byte ETP-T header and appends the payload. The checksum is initially set to zero, and a 16-bit one's-complement checksum is calculated over the complete segment.

The `decode()` function first checks the minimum segment length, then validates the checksum, and finally checks the version, maximum payload length, and whether the declared length matches the actual payload length. Reserved fields and unknown flag bits are ignored.

Invalid segments are discarded, and checksum failures and other invalid segments are counted separately. We tested checksum handling using the execution tests and verified the checksum of the first captured data segment against its recorded value of `0x781E`.

## 3. The sender: window, timer, Go-Back-N

The sender uses a sliding window to limit the number of outstanding segments. Each reliable segment is assigned a sequence number and stored until acknowledged.

The retransmission timer starts when the first outstanding segment is sent. An advancing cumulative ACK removes acknowledged segments, slides the window forward, and restarts the timer if outstanding segments remain. The timer stops when all outstanding segments are acknowledged.

On a timeout, the sender retransmits all outstanding segments using Go-Back-N and doubles the RTO up to its maximum limit. After eight retransmission attempts without ACK progress, the next timeout causes a transport failure.

Old, repeated, and out-of-range ACKs do not advance the sending window. Corrupted ACKs are discarded during checksum validation.

## 4. The retransmission timeout

The transport begins with an initial RTO of 500 ms. The first RTT sample initializes SRTT to the measured RTT and RTTVAR to half that value.

For subsequent samples, the transport uses:

```
RTTVAR = (1 - 1/4) x RTTVAR + (1/4) x |SRTT - RTT|
SRTT = (1 - 1/8) x SRTT + (1/8) x RTT
RTO = SRTT + 4 x RTTVAR
```

The RTO is limited to a minimum of 100 ms and a maximum of 2000 ms.

For an advancing ACK, the sender considers the segment with sequence number ACK - 1 for RTT sampling. Each outstanding segment stores its transmission time and whether it has been retransmitted.

Following Karn's rule, retransmitted segments are excluded from RTT sampling because their ACK timing is ambiguous. After a timeout, exponential backoff doubles the RTO up to the maximum limit.

## 5. The receiver

The receiver accepts reliable segments only when their sequence number matches `recv_seq`. Accepted payloads are appended to the receive buffer, and the expected sequence number advances.

The receiver sends cumulative ACKs containing the next expected sequence number. Duplicate and out-of-order segments are counted and discarded, and the receiver sends an ACK indicating the sequence number it still expects.

We selected the discard approach because it simplifies receiver state and follows the Go-Back-N design. Missing segments are recovered through sender retransmissions. The `recv_exact()` function delivers the requested number of bytes from the receive buffer.

## 6. Opening and closing

The sender opens a connection by transmitting a SYN with sequence number 0. The receiver accepts the SYN and responds with an ACK of 1. Normal data transmission begins at sequence number 1.

If the SYN or its ACK is lost, the sender retransmits the SYN after a timeout. The receiver recognizes duplicate SYN segments and acknowledges them again.

Closing uses a reliable FIN in each direction. Each FIN consumes a sequence number and must be acknowledged. Lost FIN segments are retransmitted using the same reliability mechanism as data segments.

After its own FIN is acknowledged, the connection waits up to 10 seconds for the peer's FIN. Once both directions have finished, the connection lingers for 2 seconds to acknowledge duplicate FIN segments if the final ACK was lost.

One weakness of always starting at sequence number 0 is that sequence numbers are predictable. An attacker capable of injecting spoofed packets could attempt to interfere with a connection using forged segments or ACKs. Random initial sequence numbers would make this more difficult.

## 7. Toward the project

The transport supports reliable, ordered byte delivery in both directions. Incoming segments are processed while the sender waits for acknowledgments, allowing data and control messages to travel in either direction.

The PA1 ETP/1 client and server could use `send_all()` and `recv_exact()` to exchange application messages over ETP-T. We would need to replace TCP connection setup, socket operations, and connection-closing logic with the corresponding ETP-T transport functions.

One difference is that TCP automatically provides reliable byte-stream communication through the operating system. ETP-T uses UDP, so our implementation must explicitly handle sequence numbers, acknowledgments, retransmissions, checksums, and connection state.

The existing ETP/1 application message format could remain unchanged.

## 8. Testing

In addition to `make check`, we performed 72 measurement runs using eight window sizes and three loss rates. These experiments tested throughput, retransmissions, queue overflow, and adaptive timeout behavior.

We also transferred a 65,536-byte file through the relay using window 8 and zero configured loss. The transfer completed with zero retransmissions and zero timeouts. Matching SHA256 hashes confirmed that the received file was identical to the original.

We captured the transfer using `tcpdump` and examined the SYN, ACK, and first data segment. We also verified the first data segment's checksum.

One issue encountered during development was that the self-check script could not import `etp_selfcheck`. We identified the missing module through the terminal error and fixed the testing environment by adding the PA1 course directory to `PYTHONPATH`.

We also corrected the decoder's handling of reserved fields and unknown flag bits so that they are ignored rather than treated as invalid, as required by the specification.