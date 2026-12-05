# PA2 Analysis

## Our profile and how we measured

profile for vrpatel42: one-way delay 15 ms, bottleneck rate 2000 kbit/s, queue 100 datagrams, seed 253260388

Measurement commit: 355355447b961297f52a4ac91e3b7fa73d4b1a6c

We used `make measure` to test eight window sizes (1, 2, 4, 8, 16, 32, 64 and 128) at three loss rates (0%, 1% and 5%). Each combination was tested three times with a 262,144-byte file, giving a total of 72 runs. We used median goodput to compare the results. The CSV recorded a clean working tree (`dirty=0`).

One unusual result was that window 128 experienced queue drops even with zero configured random loss. At window 1, one loss-free run also experienced a retransmission.

For the separate packet capture, we transferred a 65,536-byte file through the relay with window 8 and zero configured loss. The sender reported 1460.7 kbit/s, zero retransmissions and zero timeouts. The SHA256 hashes of the original and received files matched, confirming that the file was transferred correctly.

## Facts

```etpt-facts
profile_delay_ms: 15
profile_rate_kbps: 2000
d_trans_ms: 4.16
sw_predicted_kbps: 239.81
w_fill_segments: 8.21
sw_measured_kbps: 192.60
plateau_kbps: 1906.10
plateau_window: 32
```

## Q1. Your segments on the wire

The packet capture contains both sides of the relay. Frame 1 is the sender's SYN, frame 4 is the ACK forwarded back to the sender, and frame 5 is the first data segment. Frames 2 and 3 contain the forwarded SYN and the receiver's original ACK, respectively.

| Header field | SYN (Frame 1) | ACK (Frame 4) | Data (Frame 5) |
|---|---|---|---|
| VERSION | 1 | 1 | 1 |
| FLAGS | 0x01 (SYN) | 0x02 (ACK) | 0x02 (ACK) |
| RESERVED | 0 | 0 | 0 |
| SEQ | 0 | 1 | 1 |
| ACK | 0 (ignored) | 1 | 1 |
| LENGTH | 0 | 0 | 1024 |
| CHECKSUM | 0xFEFE | 0xFEFB | 0x781E |

For frame 5, the eight 16-bit header words with CHECKSUM set to zero are:

```
0102 0000 0000 0001 0000 0001 0400 0000
```

The one's-complement sum of the header words is:

```
0x0102 + 0x0000 + 0x0000 + 0x0001
       + 0x0000 + 0x0001 + 0x0400 + 0x0000
       = 0x0504
```

A Python calculation performed with AI assistance on the captured hexadecimal payload produced the folded payload sum of `0x82DD`.

Combining the header and payload sums:

```
0x0504 + 0x82DD = 0x87E1
```

Taking the one's complement:

```
~0x87E1 & 0xFFFF = 0x781E
```

Adding the checksum back:

```
0x87E1 + 0x781E = 0xFFFF
```

The calculated checksum matches the captured checksum of `0x781E`, confirming that the segment passes checksum validation.

UDP checksums protect individual UDP datagrams. However, the relay receives a datagram and sends a new datagram, potentially after corrupting its contents. The new UDP checksum can therefore be valid even when the original ETP-T contents have changed. ETP-T needs its own end-to-end checksum to detect this corruption.

## Q2. The window and the bandwidth-delay product

The transmission delay of a full segment is:

```
d_trans = (1040 x 8) / 2000
        = 4.16 ms
```

The propagation round-trip time is:

```
RTT = 2 x 15
    = 30 ms
```

The predicted window needed to fill the link is:

```
W_fill = (30 + 4.16) / 4.16
       = 8.21 segments
```

Therefore, approximately 9 whole segments are needed to fill the link under the simplified model.

The theoretical capacity for file data is:

```
Capacity = 2000 x (1024 / 1040)
         = 1969.23 kbit/s
```

Using the predicted stop-and-wait goodput of 239.81 kbit/s, the comparison between predicted and measured goodput is:

| Window | Predicted goodput (kbit/s) | Measured median (kbit/s) |
|---:|---:|---:|
| 1 | 239.81 | 192.60 |
| 2 | 479.63 | 381.70 |
| 4 | 959.25 | 767.10 |
| 8 | 1918.50 | 1506.80 |
| 16 | 1969.23 | 1899.60 |
| 32 | 1969.23 | 1906.10 |
| 64 | 1969.23 | 1895.80 |
| 128 | 1969.23 | 740.70 |

Goodput increases almost proportionally from window 1 to window 8. It levels off between windows 16 and 64, with the highest median goodput occurring at window 32. This approximately agrees with the predicted fill window of 8.21 segments because window 16 is the first tested window above that value.

Window 128 performs much worse because of queue overflow and retransmissions, which are not included in the simple capacity model.

The percentage of theoretical file-data capacity achieved at the plateau is:

```
(1906.10 / 1969.23) x 100 = 96.79%
```

The remaining 3.21% may be explained by processing, operating-system scheduling, control segments, file-length metadata, and startup and shutdown overhead. The 16-byte ETP-T header is already accounted for in the theoretical capacity calculation.

## Q3. Stop-and-wait

The predicted stop-and-wait goodput is:

```
SW_predicted = (1024 x 8) / (30 + 4.16)
             = 239.81 kbit/s
```

The measured median stop-and-wait goodput was 192.60 kbit/s.

The percentage difference is:

```
((239.81 - 192.60) / 239.81) x 100
= 19.69%
```

The measured goodput was approximately 19.69% lower than the predicted goodput.

With window 1, the sender must wait for an ACK before sending the next segment. The simplified formula does not include ACK transmission time, relay processing, operating-system scheduling, socket processing, or the overhead of starting and finishing a transfer.

These factors can increase the actual time between segments and reduce goodput. The measurements do not isolate the individual contribution of each factor.

## Q4. Loss, Go-Back-N and the queue

The following table shows the measured median goodput at each window size and loss rate.

| Window | 0% loss (kbit/s) | 1% loss (kbit/s) | 5% loss (kbit/s) |
|---:|---:|---:|---:|
| 1 | 192.6 | 179.7 | 131.0 |
| 2 | 381.7 | 350.8 | 310.2 |
| 4 | 767.1 | 725.8 | 547.6 |
| 8 | 1506.8 | 1230.8 | 560.3 |
| 16 | 1899.6 | 1081.5 | 504.8 |
| 32 | 1906.1 | 1173.1 | 119.4 |
| 64 | 1895.8 | 696.3 | 185.8 |
| 128 | 740.7 | 425.2 | 75.4 |

Loss reduces goodput at both small and large window sizes. However, larger windows can experience a much greater reduction in performance. For example, window 32 drops from 1906.1 kbit/s at zero loss to only 119.4 kbit/s at 5% loss.

Go-Back-N discards out-of-order segments and retransmits all outstanding segments after a timeout. Therefore, a single missing segment can cause many otherwise correctly transmitted segments to be sent again. Larger windows increase the amount of data that may need to be retransmitted.

At window 128 and zero configured random loss, the recorded results were:

| Run | Forward queue drops | Retransmissions |
|---:|---:|---:|
| 1 | 41 | 171 |
| 2 | 40 | 165 |
| 3 | 42 | 169 |
| Median | 41 | 169 |

The relay queue can hold only 100 datagrams. A large burst of segments can overflow the queue even when the configured random loss rate is zero. This explains why window 128 achieved significantly lower goodput than windows 16, 32 and 64.

A sender could reduce this problem by limiting the number of outstanding segments, pacing transmissions, or implementing congestion control that reduces the sending rate when congestion is detected.

## Q5. The timer

For the zero-loss experiments, the median SRTT and RTO values were:

| Window | Median SRTT (ms) | Median RTO (ms) |
|---:|---:|---:|
| 1 | 40.52 | 100.00 |
| 64 | 237.99 | 472.06 |

At small window sizes, segments experience relatively little queuing delay. The minimum RTO of 100 ms keeps the retransmission timer above the estimated round-trip time.

At window 64, more segments wait in the relay queue, increasing the round-trip time and its variation. The adaptive retransmission timeout responds to these changes using SRTT and RTTVAR.

The RTO is calculated using:

```
RTO = SRTT + 4 x RTTVAR
```

The calculated value is limited to the minimum and maximum RTO values defined in the ETP-T specification.

Karn's rule prevents ambiguous RTT measurements by excluding retransmitted segments from RTT sampling. When an ACK arrives after a retransmission, the sender cannot reliably determine whether the ACK belongs to the original transmission or the retransmission. Using such a measurement could produce an incorrect RTT estimate.

A fixed RTO of 20 ms would be shorter than the 30 ms propagation round-trip time alone. This would cause premature timeouts and unnecessary retransmissions, even when segments were not lost. Repeated premature timeouts could also exhaust the retry limit.

A fixed RTO of 2 seconds would avoid most premature timeouts in our profile. However, when a segment is actually lost, the sender would have to wait much longer before retransmitting it. This would increase recovery time and reduce goodput.

An adaptive RTO provides a better balance between avoiding unnecessary retransmissions and recovering quickly from actual packet loss.