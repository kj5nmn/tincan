"""
tc_stm_constants.py:
	This script is part of Tin~Can Simple Tone Modulation (TC\~STM) project. Tin~Can is a digital communications solution
	designed for extreme weak signal (<= -20 dB SNR) amateur radio HF SSB data communications.

Project repository: https://git.new/tincan

Public Domain Dedication
	This script is dedicated to the public domain under the Creative Commons CC0 1.0 Universal (CC0 1.0) Public Domain
	Dedication. To the extent possible under law, the author(s) have waived all copyright and related or neighboring
	rights to this work. You may copy, modify, distribute, and perform the work, even for commercial purposes, all
	without asking permission. Full legal text: https://creativecommons.org/publicdomain/zero/1.0/

Author: Richard Buckmaster - KJ5NMN
Initial Publication Date: 8-June-2026
Version: 1.0
Status: Released

Description:
	TC~STM Modem Constants and helper functions.

"""

import numpy as NP
import time
from datetime import datetime, timezone

# =============================================================================
# Constants
# =============================================================================
TC_STM_VERSION: int = 0 # Experimental
HEADER_SYMBOL_DURATION_MS: int = 1000
EOT_SYMBOL_DURATION_MS: int = 1000
SAMPLE_RATE: int = 48000 # PCM sample rate of generated audio
TONE_AMP: float = 0.90
FADE_DURATION_MS: int = 3

# Framing tone name constants
#	Low nibble tone names
LN_0: str = 'ln-0'
LN_1: str = 'ln-1'
LN_2: str = 'ln-2'
LN_3: str = 'ln-3'
LN_4: str = 'ln-4'
LN_5: str = 'ln-5'
LN_6: str = 'ln-6'
LN_7: str = 'ln-7'
LN_8: str = 'ln-8'
LN_9: str = 'ln-9'
LN_A: str = 'ln-A'
LN_B: str = 'ln-B'
LN_C: str = 'ln-C'
LN_D: str = 'ln-D'
LN_E: str = 'ln-E'
LN_F: str = 'ln-F'

#	High nibble tone names
HN_0: str = 'hn-0'
HN_1: str = 'hn-1'
HN_2: str = 'hn-2'
HN_3: str = 'hn-3'
HN_4: str = 'hn-4'
HN_5: str = 'hn-5'
HN_6: str = 'hn-6'
HN_7: str = 'hn-7'
HN_8: str = 'hn-8'
HN_9: str = 'hn-9'
HN_A: str = 'hn-A'
HN_B: str = 'hn-B'
HN_C: str = 'hn-C'
HN_D: str = 'hn-D'
HN_E: str = 'hn-E'
HN_F: str = 'hn-F'

#	TC~STM control tone names
SYNC_1: str = 'sync-1'
SYNC_2: str = 'sync-2'
EOT_TONE: str = 'eot'

#	Payload protocol use tone names
PDP_1: str = 'pdp-1'
PDP_2: str = 'pdp-2'
PDP_3: str = 'pdp-3'
PDP_4: str = 'pdp-4'
PDP_5: str = 'pdp-5'

# The mapping of tones to nibble values uses Gray coding order so that any two adjacent tones will map to a value
# that is 1 bit different from the previous and following tone value mapping.
GRAY_CODE_SEQ: list[int] = [0, 1, 5, 4, 6, 7, 3, 2, 10, 11, 15, 14, 12, 13, 9, 8]

# Tone names ordered to match tone frequency assignment. if these change in any way a new TC-ASWM version ***MUST*** be declared
TONE_NAMES: list[str] = [
	'ln-0', 'ln-1', 'ln-5', 'ln-4', 'ln-6', 'ln-7', 'ln-3', 'ln-2',
	'ln-10', 'ln-11', 'ln-15', 'ln-14', 'ln-12', 'ln-13', 'ln-9', 'ln-8',
	'hn-0', 'hn-1', 'hn-5', 'hn-4', 'hn-6', 'hn-7', 'hn-3', 'hn-2',
	'hn-10', 'hn-11', 'hn-15', 'hn-14', 'hn-12', 'hn-13', 'hn-9', 'hn-8',
	'sync-1', 'pdp-1', 'pdp-2', 'eot', 'pdp-3', 'pdp-4', 'pdp-5', 'sync-2',
]

"""
	Tone frequencies. If these change in any way a new TC~STM version ***MUST*** be declared.
	These frequencies were selected so that there is an ***approximate*** integer number of samples in a full second using 
	48000 Hz sample rate. This allows the PCM audio segments to be "phase aligned" during tone detection.
"""
TONES: list[float] = [
	500.0, 533.0, 565.0, 600.0, 632.0, 667.0, 696.0, 727.0, # 'ln-0', 'ln-1', 'ln-5', 'ln-4', 'ln-6', 'ln-7', 'ln-3', 'ln-2'
	762.0, 800.0, 842.0, 873.0, 906.0, 941.0, 980.0, 1021.0, # 'ln-10', 'ln-11', 'ln-15', 'ln-14', 'ln-12', 'ln-13', 'ln-9', 'ln-8'

	1067.0, 1116.0, 1171.0, 1200.0, 1231.0, 1263.0, 1297.0, 1333.0, # 'hn-0', 'hn-1', 'hn-5', 'hn-4', 'hn-6', 'hn-7', 'hn-3', 'hn-2'
	1371.0, 1412.0, 1455.0, 1500.0, 1548.0, 1600.0, 1655.0, 1714.0, # 'hn-10', 'hn-11', 'hn-15', 'hn-14', 'hn-12', 'hn-13', 'hn-9', 'hn-8'

	1778.0, 1846.0, 1920.0, 2000.0, 2087.0, 2182.0, 2286.0, 2400.0 # 'sync-1', 'pdp-1', 'pdp-2', 'eot', 'pdp-3', 'pdp-4', 'pdp-5', 'sync-2'
]

# Dictionary mapping of nibble values to tone freq. and tone freq. to nibble value
TONE_VALUE_MAP: dict = {
	"ln2tone": { # low nibble value to tone Hz
		0x00: TONES[0], 0x01: TONES[1], 0x05: TONES[2], 0x04: TONES[3],
		0x06: TONES[4], 0x07: TONES[5], 0x03: TONES[6], 0x02: TONES[7],
		0x0A: TONES[8], 0x0B: TONES[9], 0x0F: TONES[10], 0x0E: TONES[11],
		0x0C: TONES[12], 0x0D: TONES[13], 0x09: TONES[14], 0x08: TONES[15]
	},
	"hn2tone": { # high nibble value to tone Hz
		0x00: TONES[0], 0x10: TONES[1], 0x50: TONES[2], 0x40: TONES[3],
		0x60: TONES[4], 0x70: TONES[5], 0x30: TONES[6], 0x20: TONES[7],
		0xA0: TONES[8], 0xB0: TONES[9], 0xF0: TONES[10], 0xE0: TONES[11],
		0xC0: TONES[12], 0xD0: TONES[13], 0x90: TONES[14], 0x80: TONES[15]
	},
	"hz2val": { # tone Hz to nibble value
		500.0: 0x00, 533.0: 0x01, 565.0: 0x05, 600.0: 0x04, 632.0: 0x06, 667.0: 0x07, 696.0: 0x03, 727.0: 0x02,
		762.0: 0x0A, 800.0: 0x0B, 842.0: 0x0F, 873.0: 0x0E, 906.0: 0x0C, 941.0: 0x0D, 980.0: 0x09, 1021.0: 0x08,
		1067.0: 0x00, 1116.0: 0x10, 1171.0: 0x50, 1200.0: 0x40, 1231.0: 0x60, 1263.0: 0x70, 1297.0: 0x30, 1333.0: 0x20,
		1371.0: 0xA0, 1412.0: 0xB0, 1455.0: 0xF0, 1500.0: 0xE0, 1548.0: 0xC0, 1600.0: 0xD0, 1655.0: 0x90, 1714.0: 0x80
	}
}

# Tone index groups
LOW_NIBBLE_TONE_IDS: list[int] = list(range(0,16))
HIGH_NIBBLE_TONE_IDS: list[int] = list(range(16,32))
DATA_TONE_IDS: list[int] = list(range(0,32))
CONTROL_TONE_IDS: list[int] = list(range(32,40))
ALL_TONE_IDS: list[int] = list(range(0,40))

# tone frequency groups
CONTROL_TONES: list[float] = TONES[32:40]
LOW_NIBBLE_TONES: list[float] = TONES[0:16]
HIGH_NIBBLE_TONES: list[float] = TONES[16:32]
DATA_TONES: list[float] = TONES[0:32]

# =============================================================================
# General helper functions
# =============================================================================
def bit_diff(a: int, b: int) -> int:
	"""Return how many bits differ between two byte values (0-8)"""
	return bin(a ^ b).count('1')


# =============================================================================
def hz2value(tone_hz:float)-> int:
	"""Returns a tone value given a tone frequency in Hz"""
	return TONE_VALUE_MAP["hz2val"][tone_hz]


# =============================================================================
def hz2idx(tone_hz: float) -> int:
	"""Returns a tone index given a tone frequency"""
	return TONES.index(tone_hz)


# =============================================================================
def hz2name(tone_hz: float) -> str:
	"""Returns a tone name given a tone frequency"""
	return TONE_NAMES[hz2idx(tone_hz)]


# =============================================================================
def tone2hz(tone_name: str) -> float:
	"""Returns a tone frequency given a tone name"""
	tidx = TONE_NAMES.index(tone_name)
	return TONES[tidx]


# =============================================================================
def tone2idx(tone_name: str) -> int:
	"""Returns a tone index given a tone name"""
	return TONE_NAMES.index(tone_name)


# =============================================================================
def crc16_ccitt(data: bytes) -> int:
	"""
	CRC-16-CCITT (poly 0x1021, init 0xFFFF, no final XOR)
	Used to calculate payload protocol ID from payload protocol official name. Name string **MUST** be UTF-8 encoded.
	"""
	crc: int = 0xFFFF
	poly: int = 0x1021
	for byte in data:
		crc ^= (byte << 8)
		for _ in range(8):
			if crc & 0x8000:
				crc = (crc << 1) ^ poly
			else:
				crc <<= 1
			crc &= 0xFFFF
	return crc


# =============================================================================
def crc8(data: bytes) -> int:
	"""Returns a CRC-8 checksum value for an array of bytes"""
	crc: int = 0x00
	poly: int = 0x07

	for byte in data:
		crc ^= byte
		for _ in range(8):
			if crc & 0x80:
				crc = (crc << 1) ^ poly
			else:
				crc <<= 1
			crc &= 0xFF  # keep 8 bits

	return crc


# =============================================================================
def timestamp() -> str:
	"""Returns the current date & time formatted as YYYY-MM-DD HH:MM:SS.nnnnnnnnn"""
	nst = time.time_ns()

	seconds = nst // 1_000_000_000
	nanos = nst % 1_000_000_000

	# Convert seconds since epoch → datetime (UTC)
	dt = datetime.fromtimestamp(seconds, tz=timezone.utc)

	# Format with 9-digit nanosecond part
	tstr = f"{dt:%Y-%m-%d %H:%M:%S}.{nanos:09d}"
	return tstr


# =============================================================================
def ms2sam(ms: int) -> int:
	# Converts milliseconds to audio sample count
	samples: int = int((ms * SAMPLE_RATE) / 1000)
	return samples


# =============================================================================
def sam2ms(sample_cnt: int) -> int:
	# Converts audio sample count to milliseconds.
	if sample_cnt < 0:
		return -1
	return int((sample_cnt / SAMPLE_RATE) * 1000)


# =============================================================================
def pcm_bytes_to_float(pcm_bytes: bytes):
	"""
	Convert modulator output (16-bit signed LE PCM bytes) to float32 array in the range -1 to 1
	Handles partial/incomplete buffers gracefully.
	"""
	if len(pcm_bytes) % 2 != 0:
		pcm_bytes = pcm_bytes[:-1]  # drop incomplete sample if odd length

	# Interpret as int16 (little-endian by default on most platforms)
	samples_int = NP.frombuffer(pcm_bytes, dtype=NP.int16)

	# Scale to [-1.0, 1.0]
	samples_float = samples_int.astype(NP.float32) / 32768.0

	return samples_float


# =============================================================================
def get_payload_protocol_id(payload_protocol_name: str) -> int:
	"""Returns a TC~STM compatible payload protocol ID given a TC~STM protocol name"""
	return crc16_ccitt(payload_protocol_name.encode('utf-8')) & 0xffff


# =============================================================================
def logit(log_file_name: str, message: str):
	"""Helper function for logging messages."""
	lfile = open(log_file_name, 'a')
	lfile.write(f'{message}\n')
	lfile.flush()
	lfile.close()

	return
