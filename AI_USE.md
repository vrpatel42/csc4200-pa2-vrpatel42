# AI Use Disclosure — PA2

## 1. Did you use generative AI on this assignment?

- [ ] No. None of us used any generative AI tool for any part of PA2.
- [x] Yes, as described below.

## 2. Statement (the syllabus form)

> The author acknowledges the utilization of ChatGPT, a language model
> developed by OpenAI, in the preparation of this assignment. ChatGPT
> was employed to explain the ETP-T specification, generate and review
> Python implementation code, assist with debugging, suggest testing
> procedures, interpret measurement results, verify checksum calculations,
> and draft and revise project documentation.

## 3. Log

| # | Who | What was asked (summary) | What was used from the answer | What was changed or rejected | How it was checked |
|---|---|---|---|---|---|
| 1 | vrpatel42 | Explain the PA2 requirements and implementation stages. | Implementation plan and explanations of reliable UDP transport. | Adapted the plan to the provided starter files. | Compared with the PA2 specification. |
| 2 | vrpatel42 | Help implement the ETP-T segment codec. | AI-generated checksum, encoding, and decoding code. | Corrected handling of reserved fields and unknown flag bits. | Compared with the specification and ran execution tests. |
| 3 | vrpatel42 | Help implement connection setup and the SYN handshake. | AI-generated connection setup, ACK handling, and SYN retransmission code. | Integrated the implementation into the starter transport. | Ran handshake tests and the course self-check. |
| 4 | vrpatel42 | Implement the sliding window and Go-Back-N reliability. | AI-generated window management, cumulative ACK processing, and retransmission code. | Integrated the code with the existing connection state. | Ran sender and receiver execution tests. |
| 5 | vrpatel42 | Implement adaptive retransmission timers. | SRTT, RTTVAR, RTO, Karn's rule, and exponential backoff code. | Retained the implementation after repeated testing. | Ran the timer and RTT estimation tests. |
| 6 | vrpatel42 | Implement receiving, FIN handling, and connection closing. | AI-generated receive buffering, event loop, FIN processing, and linger logic. | Integrated the functions with the transport implementation. | Ran receiver and connection-closing tests. |
| 7 | vrpatel42 | Resolve the missing etp_selfcheck module error. | Suggested locating the module and updating PYTHONPATH. | Used the existing PA1 course directory without modifying the professor's scripts. | Successfully ran the self-check afterward. |
| 8 | vrpatel42 | Investigate an intermittent S11 RTT test failure. | Suggested repeating the isolated test to investigate inconsistent timing. | Avoided making an unsupported change to the RTT algorithm. | Repeated S11 and ran the full self-check again. |
| 9 | vrpatel42 | Run and interpret the performance measurements. | Commands, theoretical calculations, and interpretation of goodput and loss results. | Used the actual measurement results instead of estimated experimental values. | Compared calculations with measurements.csv and throughput.svg. |
| 10 | vrpatel42 | Capture and examine an ETP-T transfer. | Relay commands, tcpdump commands, packet header interpretation, and checksum calculations. | Used the actual packet capture and assigned relay profile. | Compared SHA256 hashes and examined captured packets. |
| 11 | vrpatel42 | Complete and review ANALYSIS.md. | AI-generated analysis, tables, calculations, and explanations for Q1 through Q5. | Used the measured values and preserved the required etpt-facts block. | Compared with measurement output, packet capture output, and git diff. |
| 12 | vrpatel42 | Complete DESIGN.md. | AI-generated descriptions of the transport architecture and implementation. | Used descriptions based on the implemented transport. | Compared with the implementation and previous testing results. |
| 13 | vrpatel42 | Prepare the AI use disclosure. | AI-generated disclosure statement, interaction log, and material inventory. | Included substantial code and documentation generation rather than describing AI use only as tutoring. | Reviewed against the assignment interactions. |

## 4. Where AI-produced material remains

AI-generated or AI-assisted material remains in the following files.

### src/etpt.py

- Checksum calculation.
- Segment encoding.
- Segment decoding.
- Header validation and invalid-segment handling.

### src/transport_etpt.py

AI-generated material remains in substantial portions of the transport
implementation, including the following classes and functions:

- Connection
- ConnectionClosed
- TransportError
- set_window()
- _send_segment()
- _receive_segment()
- _update_rtt()
- _send_ack()
- _send_reliable()
- _process_segment()
- _handle_timeout()
- _event_loop()
- listen()
- accept()
- connect()
- send_all()
- recv_exact()
- close()
- stats()

These portions include connection state, handshake processing, sliding
window management, cumulative acknowledgments, Go-Back-N retransmission,
adaptive RTO calculation, receive buffering, and connection termination.

### evidence/ANALYSIS.md

AI-generated material remains in the following sections:

- Our profile and how we measured.
- Facts and theoretical calculations.
- Q1: Segment header interpretation and checksum verification.
- Q2: Window size and bandwidth-delay product analysis.
- Q3: Stop-and-wait performance analysis.
- Q4: Loss, Go-Back-N, and queue analysis.
- Q5: Retransmission timer analysis.

The experimental values were obtained from the actual measurement runs
and packet capture.

### DESIGN.md

AI-generated text remains in all eight sections:

1. Architecture.
2. Segments and the checksum.
3. The sender: window, timer, Go-Back-N.
4. The retransmission timeout.
5. The receiver.
6. Opening and closing.
7. Toward the project.
8. Testing.

### AI_USE.md

ChatGPT assisted with drafting this disclosure, including the statement,
interaction log, and inventory of AI-generated material.

### Experimental evidence

The following files were generated by running the measurement and packet
capture tools, not by generative AI:

- evidence/measurements.csv
- evidence/throughput.svg
- evidence/pa2-capture.pcap

AI assisted with the commands used to generate and interpret these files.

## 5. One thing the AI got wrong — or how you checked it

One issue with the initial AI-generated segment decoder was its handling
of reserved header fields and unknown flag bits. The initial approach
treated these values as reasons to reject a segment.

After comparing this behavior with the ETP-T specification, we identified
that reserved fields and unknown flag bits must be ignored when receiving
segments. The decoder was corrected to follow this requirement.

We also checked the implementation using the course self-check, repeated
RTT estimation tests, performance measurements, packet capture analysis,
and SHA256 file comparisons.

The packet capture transfer completed with matching file hashes, zero
retransmissions, and zero timeouts. These checks provided evidence that
the implementation worked correctly under the tested conditions.