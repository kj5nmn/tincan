## Tin\~Can Simple Tone Modulation (TC\~STM)<br>Proof-of-Concept 🥫📻

**Public Domain Dedication**<br>
This document, all associated documents, reference implementations, and all accompanying materials are dedicated to the public domain under the Creative Commons CC0 1.0 Universal (CC0 1.0) Public Domain Dedication.

To the extent possible under law, the author(s) have waived all copyright and related or neighboring rights to this work. You may copy, modify, distribute, and perform the work, even for commercial purposes, all without asking permission.

Full legal text: https://creativecommons.org/publicdomain/zero/1.0/

---

**Author:** Richard Buckmaster - KJ5NMN<br>
**Initial Publication Date:** 8-June-2026<br>
**Document Version:** 1.0<br>
**Revision Date:** 8-June-2026<br>
**Status:** Released<br>

**Official Repository:** This repository (https://github.com/kj5nmn/tincan) is the only official source for Tin\~Can related documents. Short URL: [https://git.new/tincan](https://git.new/tincan) 

---

### Introduction
This document describes the Proof-of-Concept (POC) testing used during design and development of Tin~Can Simple Tone Modulation and Protocol (TC\~STM) (See [TC\~STM Specification](tc_stm_specification.md)). This sub-folder contains the proof-of-concept scripts and associated files. The goal of the POC testing was to refine the TC\~STM design and estimate, to the extent possible using software simulation, the extreme weak signal performance of TC\~STM.

### POC Scripts & Files
This folder contains the following scripts written in Python.

**tc_stm_contants.py:** Constants used by the remaining scripts. Includes tone frequencies and mapping of tones to roles/values. There are also a number of helper functions needed by the TC\~STM protocol.

**tc_modem.py:** Implementation of TC\~STM modulation and demodulation logic. Note that this script contains extensive debug and logging logic that may or may not be useful in a production TC\~STM modem implementation.

**tc_demod_poc.py:** Primary testing script. The script runs 10 demodulation test passes using random Gaussian white noise to simulate weak signal conditions. The total suite of tests include symbol durations of 50, 100, 200, 400, 800, and 1000 milliseconds. Both single-tone (TPS-1) and dual-tone (TPS-2) encoding is tested. Simulated SNR spans -10 dB to -40 dB depending on the duration value. Testing of a given duration and TPS mode combination is aborted when 5 consecutive SNR level tests fail completely ("hard fail").

Each script execution produces four output files:
- A timestamped \_log.txt file containing detailed logging of the test run.
- A timestamped \_res.txt file containing the results of each test pass.
- A .csv file generated from all existing \_res.txt files, containing the accumulated results from the current and prior test runs.
- An .md file generated from all existing \_res.txt files, containing the accumulated results from the current and prior test runs. This file is used by the **tc_build_html_table.py** script.

- In addition to the above, the script generates WAV format files containing the TC\~STM modulated signal. These files are removed at the completion of each symbol duration test series.

**tc_build_html_table.py:** Script that generates an HTML table containing consolidated weak signal reliability statistics. The generated table is included in this document below.

The **[test_data](./test_data)** sub-folder contains test run output files.

### Proof-of-Concept Testing Results
POC testing involved several different strategies, most of which are not documented here. Included below are the results of testing  full demodulation using various combinations of payload symbol durations, TPS encoding modes, and simulated noise levels.

The POC scripts use a pseudo payload protocol.

**TC\~STM PoC Protocol V1.0:** Payload protocol for proof of concept testing.

- **Payload Protocol Name:** TC\~STM PoC Protocol V1.0

- **Payload Protocol ID:** 0x4E22

- **Signal Structure:**
	```
	TC~STM Header → TPS-Mode Ind. → Symb. Dur. → Frame Cnt. → Data Byte Cnt. → Payload Data → EOT
	```

**Signal Format:**

- TC\~STM Header (See [TC\~STM Specification](tc_stm_specification.md))

- POC Preamble
	- TPS Mode Indicator: Single 1000 ms control tone identifying the payload data symbol TPS mode:
		- pdp-2 (1920 Hz) = TPS-1
		- pdp-4 (2182 Hz) = TPS-2

	- Payload Data Symbol Duration ("DSD") Indicator: Value mapped 1000 ms low-nibble tone
		- Value Map: 1 = 50 ms, 2 = 100 ms, 3 = 200 ms, 4 = 400 ms, 5 = 800 ms, 6 = 1000ms

	- Payload Frame Count: A 1 byte unsigned integer value containing the number of 12-byte frames (8 data bytes + 4 Reed-Solomon parity bytes)
		- Payload symbol duration
		- Valid range 0 - 255
		- TPS-1: 2 symbols containing high-nibble then low-nibble, respectively
		- TPS-2: 1 symbol containing high and low nibble tones
	
	- Payload Data Byte Count: A 1 byte unsigned integer value containing the number of payload data bytes, excluding this field.
		- Payload symbol duration
		- Valid range 0 - 255
		- TPS-1: 2 symbols containing high-nibble tone then low-nibble tone, respectively
		- TPS-2: 1 symbol containing high-nibble and low-nibble tones

- Payload Data:
	- Payload symbol duration
	- TPS-1: separate high-nibble tone then low-nibble tone, respectively
	- TPS-2: simultaneous high-nibble and low-nibble tones

- TC\~STM EOT tone (See [TC\~STM specification](tc_stm_specification.md))

**Example POC Payload Text:** ```KJ5NMN  Tin~Can Test https://git.new/tincan```

### Demodulation Test Results
The **tc_demod_poc.py** script was run 10 times resulting in a total of 100 passes of each Symbol Duration, TPS-mode, and SNR level combination. Test run output files can be found in the [test_data folder](./test_data). The table below shows the consolidated results of the test runs.

<table>
	<tr>
		<th rowspan="2" style="text-align: center; vertical-align: bottom">Duration</th>
		<th colspan="3" style="text-align: center">TPS-2</th>
		<th colspan="3" style="text-align: center">TPS-1</th>
	</tr>
	<tr>
		<th style="text-align: center; vertical-align: bottom">bps</th>
		<th style="text-align: center">>= 90%<br>(Success Pct)</th>
		<th style="text-align: center">Best Single<br>(Success Pct)</th>
		<th style="text-align: center; vertical-align: bottom">bps</th>
		<th style="text-align: center">>= 90%<br>(Success Pct)</th>
		<th style="text-align: center">Best Single<br>(Success Pct)</th>
	<tr>
		<td style="text-align: center">50 ms</td>
		<td style="text-align: center">160.0</td>
		<td style="text-align: center">>= -13 dB (94%)</td>
		<td style="text-align: center">-15 dB (5%)</td>
		<td style="text-align: center">80.0</td>
		<td style="text-align: center">>= -18 dB (94%)</td>
		<td style="text-align: center">-20 dB (6%)</td>
	</tr>
	<tr>
		<td style="text-align: center">100 ms</td>
		<td style="text-align: center">80.0</td>
		<td style="text-align: center">>= -16 dB (100%)</td>
		<td style="text-align: center">-18 dB (30%)</td>
		<td style="text-align: center">40.0</td>
		<td style="text-align: center">>= -21 dB (98%)</td>
		<td style="text-align: center">-23 dB (17%)</td>
	</tr>
	<tr>
		<td style="text-align: center">200 ms</td>
		<td style="text-align: center">40.0</td>
		<td style="text-align: center">>= -20 dB (95%)</td>
		<td style="text-align: center">-22 dB (11%)</td>
		<td style="text-align: center">20.0</td>
		<td style="text-align: center">>= -24 dB (99%)</td>
		<td style="text-align: center">-26 dB (12%)</td>
	</tr>
	<tr>
		<td style="text-align: center">400 ms</td>
		<td style="text-align: center">20.0</td>
		<td style="text-align: center">>= -23 dB (99%)</td>
		<td style="text-align: center">-25 dB (19%)</td>
		<td style="text-align: center">10.0</td>
		<td style="text-align: center">>= -27 dB (96%)</td>
		<td style="text-align: center">-29 dB (11%)</td>
	</tr>
	<tr>
		<td style="text-align: center">800 ms</td>
		<td style="text-align: center">10.0</td>
		<td style="text-align: center">>= -26 dB (99%)</td>
		<td style="text-align: center">-29 dB (2%)</td>
		<td style="text-align: center">5.0</td>
		<td style="text-align: center">>= -30 dB (97%)</td>
		<td style="text-align: center">-32 dB (16%)</td>
	</tr>
	<tr>
		<td style="text-align: center">1000 ms</td>
		<td style="text-align: center">8.0</td>
		<td style="text-align: center">>= -28 dB (91%)</td>
		<td style="text-align: center">-30 dB (3%)</td>
		<td style="text-align: center">4.0</td>
		<td style="text-align: center">>= -30 dB (96%)</td>
		<td style="text-align: center">-33 dB (7%)</td>
	</tr>
</table>

>**NOTES:**
>- The POC tests use random Gaussian white noise to simulate weak signal conditions. They **do not** include real world operating conditions such as frequency drift, signal fade, Doppler effects, or multi-path conditions. Therefore, the results shown here should be interpreted only as what is possible, not what is expected. On-air testing will provide a much better measure of TC\~STM weak signal performance.
>
>- The POC test script aborts further testing of a duration and TPS-mode combination when there are 5 consecutive "hard fails" (no successful demodulation in 10 passes). These instances can be seen in the individual test run output files.
>
>- The ***bps*** column shows the bits-per-second throughput rate at the duration and TPS mode.
>
>- The ***90% Success*** column indicates the lowest SNR where at least 90% of the passes were successful. ***Success Pct*** shows the percentage of successful passes at that SNR out of 100 passes.
>
>- ***Best Single*** indicates the lowest SNR where at least 1 test pass out of 100 succeeded. ***Success Pct*** shows the percentage of successful passes at that SNR out of 100 passes.
>

### Proof-of-Concept Testing - Analysis Conclusions

- **TC\~STM is not a good choice for relatively strong signal conditions of greater than -20 db SNR.** Under these conditions there are far better modulation methods such as VARA, PACTOR, and ARDOP that offer superior data throughput.

- **TC\~STM may be an option for extreme weak signal conditions (less than -20 dB SNR)**.

- TPS-1 mode provides 2 - 3 dB gain compared to TPS-2 mode with approximately 50% reduction in data throughput.

- Longer symbol durations produce better reliability at the cost of increased transmission time. Doubling the duration provides 2 - 3 dB gain with approximately 50% reduction in data throughput.

- Robust forward error correction should be built into higher level protocols.

- Tests showed that symbol durations greater than 1000 ms provide little to no improvement in extreme weak signal performance.

- The POC tests use the Goertzel algorithm for tone detection. Close examination of the Goertzel output across the entire set of TC\~STM defined frequencies revealed measurable adjacent frequency leakage (-13.5 dB at +/-50 Hz) on a "clean" single tone sample. Purer sine wave tone generation on the modulation end, and a higher precision Goertzel implementation will likely provide some extreme weak signal performance improvement.

- The POC tests use Reed-Solomon 12/8 (8 data bytes, 4 parity bytes) FEC. Using tone-presence confidence values to build erasures fed to Reed-Solomon could improve error correction. **This was not tested.**

- Extreme weak signal performance can likely be improved using more advanced signal processing techniques.

- The POC tests use a WAV sample rate of 48 kHz which takes considerable time to process. A lower sample rate can reduce demodulation processing time. However, testing showed reduced reliability using a lower sample rate. For example, a 24 kHz rate resulted in an average 2 dB reduction in reliable demodulation.