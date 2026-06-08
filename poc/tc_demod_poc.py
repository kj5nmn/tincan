"""
tc_demod_poc.py:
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
	This script attempts to establish reliability statistics of TC_STM for a range of payload data durations and SNR
	levels. The data durations range from 50 milliseconds to 1000 ms. The SNR levels range from -10 to -40.

	This script tests symbol durations of 50 ms, 100 ms, 200 ms, 400 ms, 800 ms, and 1000 ms. There is nothing special about
	these values. They were chosen to cover a wide range of possible durations. It should be noted that each of these divide
	evenly into the 48,000 WAV sample rate. There is a possibility these will perform better than a duration that does not
	divide evenly since symbols will generally have a integer number of samples per full cycle. Your milage may vary...

	WARNING: >>> This test script will take several hours to run. <<<

Specification:
	TC~STM PoC Protocol V1.0: Payload protocol for proof of concept testing.
	Payload Protocol Name: TC~STM PoC Protocol V1.0
	Payload Protocol ID: 0x4E22

	Signal Structure:

	> TC~STM Header -> TPS-Mode Indicator -> Symbol Duration Indicator -> Frame Cnt -> Data Byte Cnt -> Payload Data -> EOT

	Signal format:

		- TC~STM Header

		- POC Preamble
			- TPS Mode Indicator: Single 1000 ms control tone identifying the payload data symbol TPS mode
				- pdp-2 = TPS-1
				- pdp-4 = TPS-2

			- Payload Data Symbol Duration Indicator: Value mapped 1000 ms low-nibble tone
				- Value Map: 1 = 50 ms, 2 = 100 ms, 3 = 200 ms, 4 = 400 ms, 5 = 800 ms, 6 = 1000ms

			- Payload Frame Count: A 1 byte unsigned integer value containing the number of 12-byte frames
					(8 data bytes + 4 Reed-Solomon parity bytes)
				- Valid range 0 - 255
				- TPS-2: 1 symbol, payload symbol duration, high and low nibble tones
				- TPS-1: 2 symbols, payload symbol duration, high-nibble -> low-nibble

			- Payload Data Byte Count: A 1 byte unsigned integer value containing the number of payload data bytes,
					excluding this field.
				- Valid range 0 - 255
				- TPS-2: 1 symbol, payload symbol duration, high and low nibble tones
				- TPS-1: 2 symbols, payload symbol duration, high-nibble -> low-nibble

		- Payload Data (payload symbol duration):
			- TPS-1: high-nibble -> low-nibble
			- TPS-2: high-nibble & low-nibble

		- EOT tone

"""

import math
import glob
import time
import wave
import numpy as NP
import shutil as SHU

from pathlib import Path
from datetime import datetime, timezone
from natsort import os_sorted
from reedsolo import RSCodec, ReedSolomonError

import tc_stm_constants as TC
import tc_modem as TCM

DEMOD_TEST_PAYLOAD_PROTOCOL: str = "TC~STM PoC Protocol V1.0"
DEMOD_TEST_PAYLOAD: str = 'KJ5NMN  Tin~Can Test https://git.new/tincan/poc'

log_file: str
res_file: str

DATA_FRAME_LENGTH: int = 8
ECC_BYTES:int = int(DATA_FRAME_LENGTH / 2)
EC_FRAME_LENGTH: int = DATA_FRAME_LENGTH + ECC_BYTES

rs = RSCodec(ECC_BYTES)


# =============================================================================
class FrameDecRes:
	frame_number: int
	decoded: bytearray
	errata_pos_all: bytearray
	rs_exception: Exception | None

	def __init__(self, frame_number:int, decoded: bytearray, errata_pos_all: bytearray, rs_exception: Exception | None = None):
		self.frame_number = frame_number
		self.decoded = decoded
		self.errata_pos_all = errata_pos_all
		self.rs_exception = rs_exception


# =============================================================================
class DemodResults(TCM.DemodResults):
	preamble_success: bool
	frame_cnt: int
	payload_byte_cnt: int
	symbol_duration: int
	poc_payload_start_ms: int
	ec_frame_res: FrameDecRes
	ec_count:int

# =============================================================================
def logres(tps_mode: int, duration: int, noise_db: int, fail_cnt: int, ecc_fixes: int):
	global res_file
	success_cnt = 10 - fail_cnt
	with_ecc_fixes = "No" if ecc_fixes == 0 else "Yes"
	logit(f'\n\t>>> Success Cnt: {success_cnt} with ECC fixes: {with_ecc_fixes}\n')
	rf = open(res_file, 'a')

	# Format: <tps-mode>:<symbol-duration>:<pass-success-count>:<avg-ecc-fixes-per-pass>
	rf.write(f'{tps_mode}:{duration}:{noise_db}:{success_cnt}:{ecc_fixes/10.0}\n')
	rf.flush()
	rf.close()
	return


# =============================================================================
def logit(message):
	global log_file

	print(message)

	lf = open(log_file, 'a')
	lf.write(f'{message}\n')
	lf.flush()
	lf.close()
	return


# =============================================================================
def add_noise(pcm_bytes: bytes, snr_db: float | None = None) -> bytes:
	"""
	Add Gaussian white noise to 16-bit signed PCM audio at a specified SNR.

	Notes:
		The generated white noise is non-deterministic. The output will change
		across multiple calls even if the input values are the same.

		This function DOES NOT simulate signal fade, frequency drift, or multi-path conditions.

	Args:
		pcm_bytes: Raw 16-bit signed PCM data (little-endian, mono assumed)
		snr_db: Desired Signal-to-Noise Ratio in dB.
				Higher = cleaner signal (e.g. 40 dB = excellent, 20 dB = noisy but usable)
				Use None or -inf for no noise.

	Returns:
		bytes: Noisy 16-bit signed PCM data
	"""
	if not pcm_bytes:
		return b''

	# Load samples as float for accurate RMS calculation
	samples = NP.frombuffer(pcm_bytes, dtype=NP.int16).astype(NP.float64)

	if snr_db is None or NP.isinf(snr_db) and snr_db < 0 or snr_db > 100:
		return pcm_bytes  # no noise

	# Compute signal power (RMS)
	signal_rms = NP.sqrt(NP.mean(samples ** 2))

	if signal_rms == 0:
		return pcm_bytes  # silence → nothing to noise

	# Convert desired SNR to linear noise scale
	# noise_std should be such that SNR = 20 * log10(signal_rms / noise_std)
	noise_std = signal_rms / (10 ** (snr_db / 20.0))

	# Generate zero-mean Gaussian noise
	noise = NP.random.normal(loc=0.0, scale=noise_std, size=samples.shape)

	# Add and reduce to prevent clipping
	noisy_samples = samples + noise
	noisy_samples = NP.clip(noisy_samples, -32768, 32767)  # hard clip instead

	return noisy_samples.astype(NP.int16).tobytes()


# =============================================================================
def rs_encode(payload_data: bytes) -> bytes:
	"""
	Given a buffer containing data bytes, build Reed-Solomon (12,8) error correction frames.
	Note: If the data byte count is not an exact multiple of 8, an appropriate number of 0x00
	bytes are added to the final frame.

	:param frame_bytes: The number of data bytes per frame
	:param data: Frame data bytes
	:return: The encoded frame
	"""

	# pad the data bytes to be an exact multiple of 8
	padded_len = math.ceil(len(payload_data)/DATA_FRAME_LENGTH) * DATA_FRAME_LENGTH
	padded_data = payload_data.ljust(padded_len, b'\x00')

	# loop through the data encoding 8 bytes at a time
	encoded: bytearray = bytearray()
	for idx in range(0, len(padded_data), DATA_FRAME_LENGTH):

		dfrm = padded_data[idx:idx + 8]
		ec_frm = rs.encode(dfrm)
		encoded.extend(ec_frm)
		continue

	return encoded


# =============================================================================
def rs_decode(payload_bytes: bytes, payload_byte_cnt:int) -> tuple[bool, bytearray, list]:
	"""
	Decodes a 12-byte frames
	Returns (success, recovered_data)

	:param payload_bytes: Payload bytes containing 12 byte frames
	:param payload_byte_cnt: The number of payload bytes to decode. Excludes any 0x00 byte padding in the last frame
	:returns: (success, recovered_data, errata_pos_all)
	"""
	frame_res: list[FrameDecRes] = []
	success:bool = True # Assume success
	payload_data: bytearray = bytearray()
	ecc_correction_cnt = 0
	frame_number: int = 0
	for frame_start in range(0, len(payload_bytes), EC_FRAME_LENGTH):
		frame = payload_bytes[frame_start:frame_start + EC_FRAME_LENGTH]
		rs_exception = None
		frame_data = bytearray()
		errata_pos_all = bytearray()
		try:
			frame_bytes, _, errata_pos_all = rs.decode(frame)  # dec, dec_full, errata_pos_all
			frame_data = frame_bytes[:EC_FRAME_LENGTH].rstrip(b'\x00')
			payload_data.extend(frame_data)

			ecc_correction_cnt += len(errata_pos_all)

		except ReedSolomonError as rs_err:
			# Too many errors to correct
			logit(f'\t\t\t\t*** ReedSolomonError: {rs_err}')
			rs_exception = rs_err
			success = False

		except Exception as e:
			logit(f"\t\t\t\t*** Unexpected error during decoding: {e}")
			rs_exception = e
			success = False

		frame_res.append(FrameDecRes(frame_number, frame_data, errata_pos_all, rs_exception))
		frame_number += 1

	return success, payload_data, frame_res


# =============================================================================
def gen_modulated_file(tps_mode:int, duration:int, payload_data:bytes):

	# Maps payload data duration to payload-data-duration-indicator
	psd_map: dict = {50: 1, 100: 2, 200: 3, 400: 4, 800: 5, 1000: 6}

	modres: TCM.ModResults = TCM.ModResults()

	# Generate clean audio file that is needed to run noisy tests
	logit('\t>>> Gen clean audio file')
	clean_pcm: bytes
	clean_file_name = f'test_data/tc_demod_test/@{duration}ms_tps{tps_mode}_clean.wav'
	if Path(clean_file_name).is_file():
		# reuse existing clean file
		with wave.open(clean_file_name, 'rb') as wav:
			if wav.getnchannels() != 1 or \
					wav.getsampwidth() != 2 or \
					wav.getframerate() != TC.SAMPLE_RATE:
				raise ValueError(f"Existing file {clean_file_name} has wrong format!")
			clean_pcm = wav.readframes(wav.getnframes())

			modres.modulated_audio = clean_pcm
			return modres

	# Encode the header block
	pcm, modres.payload_protocol_id = TCM.gen_header(DEMOD_TEST_PAYLOAD_PROTOCOL)

	# Generate the Preamble: TPS mode indicator, symbol duration, frame count, data byte count
	# Encode TPS mode indicator
	tps_tone_name = TC.PDP_2 if tps_mode == 1 else TC.PDP_4
	tps_tone = TC.tone2hz(tps_tone_name)
	pcm.append(TCM.gen_tone(1000, tps_tone, 0.90))

	# Encode payload symbol duration indicator
	psd_ind = psd_map[duration]
	pcm.append(TCM.gen_tone(1000, TC.LOW_NIBBLE_TONES[psd_ind], 0.90))

	# Calculate and encode frame count
	frame_length:int = 8 # 8 data bytes
	frame_cnt:int = math.ceil(len(payload_data)/frame_length)
	fc_hn = (frame_cnt >> 4) & 0X0F
	fc_ln = frame_cnt & 0x0F
	if tps_mode == 2:
		fc_pcm = TCM.gen_tone(duration, TC.HIGH_NIBBLE_TONES[fc_hn], 0.45) # 1/2 amp in TPS-2 mode
		fc_pcm += TCM.gen_tone(duration, TC.LOW_NIBBLE_TONES[fc_ln], 0.45)
		pcm.append(fc_pcm)
	else:
		pcm.append(TCM.gen_tone(duration, TC.HIGH_NIBBLE_TONES[fc_hn], 0.90))
		pcm.append(TCM.gen_tone(duration, TC.LOW_NIBBLE_TONES[fc_ln], 0.90))

	# Encode payload data byte count
	bc_hn = (len(payload_data) >> 4) & 0X0F
	bc_ln = len(payload_data) & 0x0F
	if tps_mode == 2:
		bc_pcm = TCM.gen_tone(duration, TC.HIGH_NIBBLE_TONES[bc_hn], 0.45)  # 1/2 amp in TPS-2 mode
		bc_pcm += TCM.gen_tone(duration, TC.LOW_NIBBLE_TONES[bc_ln], 0.45)
		pcm.append(fc_pcm)
	else:
		pcm.append(TCM.gen_tone(duration, TC.HIGH_NIBBLE_TONES[bc_hn], 0.90))
		pcm.append(TCM.gen_tone(duration, TC.LOW_NIBBLE_TONES[bc_ln], 0.90))

	# End of preamble, apply RS(12,8) to payload data
	ec_data = rs_encode(payload_data)

	# Encode the EC encoded data
	scnt = 0
	for dbyte in ec_data:
		db_hn = (dbyte >> 4) & 0X0F
		db_ln = dbyte & 0x0F
		if tps_mode == 2:
			db_pcm = TCM.gen_tone(duration, TC.HIGH_NIBBLE_TONES[db_hn], 0.45)
			db_pcm += TCM.gen_tone(duration, TC.LOW_NIBBLE_TONES[db_ln], 0.45)
			pcm.append(db_pcm)
			scnt += 1
		else:
			pcm.append(TCM.gen_tone(duration, TC.HIGH_NIBBLE_TONES[db_hn], 0.90))
			pcm.append(TCM.gen_tone(duration, TC.LOW_NIBBLE_TONES[db_ln], 0.90))
			scnt += 2

	# Add EOT tone
	pcm.append(TCM.gen_tone(TC.EOT_SYMBOL_DURATION_MS, TC.tone2hz(TC.EOT_TONE), 0.90))

	signal = NP.concatenate(pcm)
	signal = NP.clip(signal, -0.90, 0.90) # NOTE: In TPS-2 mode this results in peak clipping which introduces minimal distortion
	signal = NP.int16(signal * 32767)

	modres.modulated_audio = signal.tobytes()
	modres.audio_length = len(modres.modulated_audio)
	modres.payload_symbol_count = scnt

	# Save the modulated file
	with wave.open(clean_file_name, 'wb') as wav:
		wav.setnchannels(1)
		wav.setsampwidth(2)
		wav.setframerate(TC.SAMPLE_RATE)
		wav.writeframes(modres.modulated_audio)

	logit(f'\t>>> Clean audio file estimated transmit time is {len(modres.modulated_audio)/TC.SAMPLE_RATE} seconds.')

	return modres


# =============================================================================
def extract_preamble(modulated_audio) -> DemodResults:
	"""
	Demodulates a TC~STM PoC Protocol V1.0 modulated audio stream

	:param modulated_audio: PCM bytes
	:return: Demodulation results

	"""
	audio = TC.pcm_bytes_to_float(modulated_audio)

	# Attempt to extract the TC~STM header
	demod_res: DemodResults = TCM.extract_header_block(audio)
	if not demod_res.sync_success:
		# Failed to synchronize
		demod_res.demod_success = False
		return demod_res

	# Extract PoC preamble TPS indicator - 1000 ms
	seg_start_ms = demod_res.payload_start_ms
	anal = TCM.AudioAnalysis(audio, seg_start_ms, seg_start_ms + 1000, 0.90, 0.1, TC.CONTROL_TONE_IDS)
	demod_res.last_audio_anal = anal
	if anal.error:
		demod_res.preamble_success = False
		demod_res.message = 'DEMOD FAILURE extraing PoC TPS indicator.'
		return demod_res

	# determine the TPS mode based on the presence of pdp-2 (TPS-1) or pdp-4 (TPS-2)
	if anal.get_tone_flag(TC.PDP_2):
		demod_res.tps_mode = 1
	elif anal.get_tone_flag(TC.PDP_4):
		demod_res.tps_mode = 2
	else:
		demod_res.preamble_success = False
		demod_res.message = 'DEMOD FAILURE: Could not detect TPS mode indicator.'
		return demod_res

	# Get the payload symbol duration indicator
	seg_start_ms += 1000
	anal = TCM.AudioAnalysis(audio, seg_start_ms, seg_start_ms + 1000, 0.90, 0.1, TC.LOW_NIBBLE_TONE_IDS)
	demod_res.last_audio_anal = anal
	if anal.error:
		demod_res.preamble_success = False
		demod_res.message = 'DEMOD FAILURE extracting PoC symbol duration indicator.'
		return demod_res

	if not anal.low_nibble in [1, 2, 3, 4, 5, 6]:
		demod_res.preamble_success = False
		demod_res.message = f'DEMOD FAILURE: Invalid PoC TPS indocator {anal.low_nibble}.'
		return demod_res

	# set payload data symbol duration
	match anal.low_nibble:
		case 1:
			demod_res.symbol_duration = 50
		case 2:
			demod_res.symbol_duration = 100
		case 3:
			demod_res.symbol_duration = 200
		case 4:
			demod_res.symbol_duration = 400
		case 5:
			demod_res.symbol_duration = 800
		case 6:
			demod_res.symbol_duration = 1000
		case _:
			demod_res.message = f'DEMOD FAILURE: Invalid PoC TPS indocator {anal.low_nibble}.'
			return demod_res

	seg_start_ms += 1000

	# get payload frame count using data symbol duration and TPS mode
	if demod_res.tps_mode == 1:
		anal = TCM.AudioAnalysis(audio, seg_start_ms, seg_start_ms + demod_res.symbol_duration, 0.90, 0.1, TC.HIGH_NIBBLE_TONE_IDS)
		demod_res.last_audio_anal = anal
		if anal.error:
			demod_res.preamble_success = False
			demod_res.message = 'DEMOD FAILURE extracting PoC payload frame count high nibble.'
			return demod_res

		fcnt_hn = anal.high_nibble
		seg_start_ms += demod_res.symbol_duration

		anal = TCM.AudioAnalysis(audio, seg_start_ms, seg_start_ms + demod_res.symbol_duration, 0.90, 0.1, TC.LOW_NIBBLE_TONE_IDS)
		demod_res.last_audio_anal = anal
		if anal.error:
			demod_res.preamble_success = False
			demod_res.message = 'DEMOD FAILURE extracting PoC payload frame count low nibble.'
			return demod_res

		fcnt_ln = anal.low_nibble
		seg_start_ms += demod_res.symbol_duration

	else:
		anal = TCM.AudioAnalysis(audio, seg_start_ms, seg_start_ms + demod_res.symbol_duration, 0.90, 0.1, TC.DATA_TONE_IDS)
		demod_res.last_audio_anal = anal
		if anal.error:
			demod_res.preamble_success = False
			demod_res.message = 'DEMOD FAILURE extracting PoC payload frame count high nibble.'
			return demod_res

		fcnt_hn = anal.high_nibble
		fcnt_ln = anal.low_nibble
		seg_start_ms += demod_res.symbol_duration

	if fcnt_hn is None or fcnt_ln is None:
		demod_res.preamble_success = False
		demod_res.message = f'DEMOD FAILURE extracting PoC payload frame count: High {fcnt_hn}, Low {fcnt_ln}.'
		return demod_res

	demod_res.frame_cnt = (fcnt_hn << 4) | fcnt_ln

	# Get payload byte count
	if demod_res.tps_mode == 1:
		anal = TCM.AudioAnalysis(audio, seg_start_ms, seg_start_ms + demod_res.symbol_duration, 0.90, 0.1, TC.HIGH_NIBBLE_TONE_IDS)
		demod_res.last_audio_anal = anal
		if anal.error:
			demod_res.preamble_success = False
			demod_res.message = 'DEMOD FAILURE extracting PoC payload byte count high nibble.'
			return demod_res

		bcnt_hn = anal.high_nibble
		seg_start_ms += demod_res.symbol_duration

		anal = TCM.AudioAnalysis(audio, seg_start_ms, seg_start_ms + demod_res.symbol_duration, 0.90, 0.1, TC.LOW_NIBBLE_TONE_IDS)
		demod_res.last_audio_anal = anal
		if anal.error:
			demod_res.preamble_success = False
			demod_res.message = 'DEMOD FAILURE extracting PoC payload byte count low nibble.'
			return demod_res

		bcnt_ln = anal.low_nibble
		seg_start_ms += demod_res.symbol_duration
	else:
		anal = TCM.AudioAnalysis(audio, seg_start_ms, seg_start_ms + demod_res.symbol_duration, 0.90, 0.1, TC.DATA_TONE_IDS)
		demod_res.last_audio_anal = anal
		if anal.error:
			demod_res.preamble_success = False
			demod_res.message = 'DEMOD FAILURE extracting PoC payload frame count high nibble.'
			return demod_res

		bcnt_hn = anal.high_nibble
		bcnt_ln = anal.low_nibble
		seg_start_ms += demod_res.symbol_duration

	if bcnt_hn is None or bcnt_ln is None:
		demod_res.preamble_success = False
		demod_res.message = f'DEMOD FAILURE extracting PoC payload frame count: High {fcnt_hn}, Low {fcnt_ln}.'
		return demod_res

	demod_res.payload_byte_cnt = (bcnt_hn << 4) | bcnt_ln
	demod_res.poc_payload_start_ms = seg_start_ms
	demod_res.preamble_success = True
	return demod_res


# =============================================================================
def demodulate(modulated_audio) -> DemodResults:
	# Extract the preamble containing TPS mode, symbol duration, frame count, and data byte count
	demod_res: DemodResults = extract_preamble(modulated_audio)
	if not demod_res.preamble_success:
		demod_res.demod_success = False
		return demod_res

	audio = TC.pcm_bytes_to_float(modulated_audio)

	# Decode data bytes
	frame_byte_cnt = demod_res.frame_cnt * 12 # Frames are always 12 symbols
	frame_bytes: bytearray = bytearray()
	seg_start_ms: int = demod_res.poc_payload_start_ms

	for fbyte_cnt in range(0, frame_byte_cnt):
		if demod_res.tps_mode == 1:
			anal = TCM.AudioAnalysis(audio, seg_start_ms, seg_start_ms + demod_res.symbol_duration, 0.90, 0.1, TC.HIGH_NIBBLE_TONE_IDS)
			demod_res.last_audio_anal = anal
			if anal.error:
				demod_res.demod_success = False
				demod_res.message = 'DEMOD FAILURE extracting PoC payload byte count high nibble.'
				return demod_res

			dbyte_hn = anal.high_nibble
			seg_start_ms += demod_res.symbol_duration

			anal = TCM.AudioAnalysis(audio, seg_start_ms, seg_start_ms + demod_res.symbol_duration, 0.90, 0.1,
			                         TC.LOW_NIBBLE_TONE_IDS)
			demod_res.last_audio_anal = anal
			if anal.error:
				demod_res.demod_success = False
				demod_res.message = 'DEMOD FAILURE extracting PoC payload byte count low nibble.'
				return demod_res

			dbyte_ln = anal.low_nibble
			seg_start_ms += demod_res.symbol_duration

		else:
			anal = TCM.AudioAnalysis(audio, seg_start_ms, seg_start_ms + demod_res.symbol_duration, 0.90, 0.1,
			                         TC.DATA_TONE_IDS)
			demod_res.last_audio_anal = anal
			if anal.error:
				demod_res.demod_success = False
				demod_res.message = 'DEMOD FAILURE extracting PoC payload frame count high nibble.'
				return demod_res
			dbyte_hn = anal.high_nibble
			dbyte_ln = anal.low_nibble
			seg_start_ms += demod_res.symbol_duration

		if dbyte_hn is None or dbyte_ln is None:
			demod_res.demod_success = False
			demod_res.message = f'DEMOD FAILURE extracting PoC payload frame count: High {dbyte_hn}, Low {dbyte_ln}.'
			return demod_res

		dbyte = (dbyte_hn << 4) | dbyte_ln
		frame_bytes.append(dbyte)

	# Now do FEC decode
	demod_res.demod_success, demod_res.payload_data, demod_res.ec_frame_res = rs_decode(frame_bytes, demod_res.payload_byte_cnt)
	demod_res.ec_count = 0
	for ec_frame_res in demod_res.ec_frame_res:
		demod_res.ec_count += len(ec_frame_res.errata_pos_all)
		continue

	return demod_res

# =============================================================================
def run_test():
	global log_file, res_file

	# Create test run timestamp to be used by all tests
	nst = time.time_ns()
	seconds = nst // 1000000000
	dt = datetime.fromtimestamp(seconds, tz=timezone.utc)  # Convert seconds since epoch → datetime (UTC)
	test_dt: str = f"{dt:%y%m%d_%H%M%S}_UTC"
	log_file = f"test_data/@demod_test_{test_dt}_log.txt"
	res_file = f"test_data/@demod_test_{test_dt}_res.txt"

	# Create the results folder
	# SHU.rmtree("test_data/tc_demod_test")
	folder = Path("test_data/tc_demod_test")
	folder.mkdir(parents=True, exist_ok=True)

	payload_protocol_id: int = TC.get_payload_protocol_id(DEMOD_TEST_PAYLOAD_PROTOCOL)

	logit(f'Start demodulation testing at {test_dt}.\n')

	# loop through payload data durations
	durations: list[int] = [50, 100, 200, 400, 800, 1000]
	for duration in durations:
		# loop through TPS modes
		for tps_mode in [1, 2]:

			# Generate clean audio file that is needed to run noisy tests
			clean_mod = gen_modulated_file(tps_mode, duration, bytearray(DEMOD_TEST_PAYLOAD.encode("utf8")))
			clean_pcm = clean_mod.modulated_audio

			# Verify the clean audio is properly structured
			clean_res: DemodResults = demodulate(clean_mod.modulated_audio)
			if not clean_res.sync_success:
				logit(f'\t------ Clean decode failed: {clean_res.message}')
				return

			elif clean_res.tc_stm_version != TC.TC_STM_VERSION:
				logit(f'\t\t\t------ Clean decode failed (TC~STM version mismatch): {clean_res.message}')
				logit(f'\t\t\t------ ABORTING TEST RUN')
				return

			elif clean_res.payload_protocol_id != payload_protocol_id:
				logit(f'\t\t\t------ Clean decode failed (Payload Protocol ID mismatch): {clean_res.message}')
				logit(f'\t\t\t------ ABORTING TEST RUN')
				return

			else:
				logit(f'\t>>> Clean decode success')

			hard_fails: int = 0  # Incremented each time all 10 passes of a noise level fail
			noisy_pcm: bytes = b''

			# loop through noise_db levels based on symbol duration
			noise_configs = {
				50: range(-10, -40, -1),
				100: range(-13, -40, -1),
				200: range(-16, -40, -1),
				400: range(-19, -40, -1),
				800: range(-22, -40, -1),
				1000: range(-24, -40, -1),
			}

			noises = noise_configs[duration]
			for noise_db in noises:
				logit(f'\tBegin {duration}ms tps-{tps_mode} {noise_db} dB 10 pass test')
				pass_fails: int = 0
				ecc_fixes = 0
				# loop through test passes
				for pass_no in range(1, 11):
					pass_start = time.time()
					logit(f'\n\t\tBegin {duration}ms tps-{tps_mode} {noise_db} dB pass {pass_no}')
					noisy_file_name = f"test_data/tc_demod_test/{duration}ms_tps{tps_mode}_{noise_db}_{pass_no}.wav"

					if not Path(noisy_file_name).is_file():
						logit(f'\t\t\tGenerating noisy file: {noisy_file_name}')
						# clean_pcm contains the clean audio signal. Add noise_db to it
						noisy_pcm = add_noise(clean_pcm, noise_db)
						with wave.open(noisy_file_name, 'wb') as wav:
							wav.setnchannels(1)
							wav.setsampwidth(2)
							wav.setframerate(TC.SAMPLE_RATE)
							wav.writeframes(noisy_pcm)

					else:
						# reuse existing noisy file
						logit(f'\t\t\tReusing noisy file: {noisy_file_name}')
						with wave.open(noisy_file_name, 'rb') as wav:
							if wav.getnchannels() != 1 or \
									wav.getsampwidth() != 2 or \
									wav.getframerate() != TC.SAMPLE_RATE:
								raise ValueError(f"Existing file {noisy_file_name} has wrong format!")
							noisy_pcm = wav.readframes(wav.getnframes())

					# Attempt header decode
					logit(f'\t\t\tAttempting to demodulate')
					demod_res: DemodResults = demodulate(noisy_pcm)

					if demod_res.sync_success and demod_res.sync_point_ms != TC.HEADER_SYMBOL_DURATION_MS:
						logit(f'\t\t\t------ NOTICE: Sync point mismatch ({demod_res.sync_point_ms} != {TC.HEADER_SYMBOL_DURATION_MS})')

					if not demod_res.sync_success:
						pass_fails += 1
						logit(f'\t\t\t------ Demodulation failed (Sync): {demod_res.message}')
						logit(f'\t\t\t------ Incremented pass fail count to {pass_fails}')
						print(f'\t\t=== Elapsed Time: {time.time() - pass_start} seconds')
						continue

					else:
						logit(f'\t\t\tSynchronization success')

					if demod_res.tc_stm_version != TC.TC_STM_VERSION:
						pass_fails += 1
						logit(f'\t\t\t------ Demodulation failed (TC~STM version mismatch): {demod_res.message}')
						logit(f'\t\t\t------ Incremented pass fail count to {pass_fails}')
						print(f'\t\t=== Elapsed Time: {time.time() - pass_start} seconds')
						continue

					elif demod_res.payload_protocol_id != payload_protocol_id:
						pass_fails += 1
						logit(f'\t\t\t------ Demodulation failed (Payload Protocol ID mismatch): {demod_res.message}')
						logit(f'\t\t\t------ Incremented pass fail count to {pass_fails}')
						print(f'\t\t=== Elapsed Time: {time.time() - pass_start} seconds')
						continue

					else:
						logit(
							f'\t\t\t+++ Synchronization and header decode successful. Sync: {demod_res.sync_point_ms}ms, TC~STM Version {demod_res.tc_stm_version}, Payload Protocol ID 0x{demod_res.payload_protocol_id:04x}')

						# Validate decoded payload data
						plbytes = bytearray(DEMOD_TEST_PAYLOAD.encode("utf8"))
						if len(demod_res.payload_data) != len(plbytes):  # DEBUG
							pass_fails += 1
							logit(f'\t\t\t------ Demodulation failed: Extracted payload data length '
								  f'{len(demod_res.payload_data)} != {len(plbytes)}')
							logit(f'\t\t\t------ Incremented pass fail count to {pass_fails}')
							print(f'\t\t=== Elapsed Time: {time.time() - pass_start} seconds')
							continue

						else:
							becnt = 0
							frame_size = 8  # evaluate RS(12,8)
							frame_err_log = []
							frame_cnt = range(int((len(plbytes) + frame_size - 1) / frame_size))
							for frame in frame_cnt:
								# Loop through and compare payload data bytes
								fecnt = 0
								frame_errors = ''
								for idx in range((frame * frame_size), ((frame * frame_size) + frame_size)):

									if idx < len(plbytes) and demod_res.payload_data[idx] != plbytes[idx]:
										if fecnt == 0:
											frame_errors = f'Frame {frame} ({(frame * frame_size)} - {((frame * frame_size) + frame_size - 1)}): '
										else:
											frame_errors += ','

										frame_errors += f' {idx}: {demod_res.payload_data[idx]:02x} != {plbytes[idx]:02x} ({TC.bit_diff(demod_res.payload_data[idx], plbytes[idx])} bits)'
										fecnt += 1

								if fecnt > 0:
									frame_err_log.append(frame_errors)

								becnt += fecnt
							# End frame loop

							if becnt > 0:
								logit(
									f'\t\t\t------ Demodulation failed: {becnt} of {len(plbytes)} bytes in error. ({round((becnt / len(plbytes)) * 100.0, 2)}%)')
								logit(f'\t\t\t------ Frame Errors:')
								for fel in frame_err_log:
									logit(f'\t\t\t\t{fel}')

								pass_fails += 1
								print(f'\t\t=== Elapsed Time: {time.time() - pass_start} seconds')
								continue

							else:
								logit(
									f'\t\t\t+++ Payload demodulation Success: TPS-{tps_mode} '
									f'{duration}ms {noise_db} dB pass {pass_no} ECC Fixes {demod_res.ec_count}')

							ecc_fixes += demod_res.ec_count
						# End if
					# End if

					print(f'\t\t=== Elapsed Time: {time.time() - pass_start} seconds')

				# End pass_no loop

				if pass_fails == 10:
					hard_fails += 1
					logit(f'\n\t\tIncrement hard fail count to {hard_fails}\n')

				elif hard_fails > 0:
					# Reset hard fails even if a single pass succeeded
					logit(f'\t\tReset hard fail count.\n')
					hard_fails = 0

				if hard_fails == 5:
					logit(f'\t###### 5 consecutive hard fails. Aborting remaining tests.\n\n')
					break  # noise_db loop

				# Log results
				logres(tps_mode, duration, noise_db, pass_fails, ecc_fixes)

			# End noise_db loop

		# End tps_mode loop

		# Remove audio files to conserve disk space.
		SHU.rmtree("test_data/tc_demod_test")
		folder = Path("test_data/tc_demod_test")
		folder.mkdir(parents=True, exist_ok=True)

	# End duration loop

	return


# =============================================================================
def main():
	run_start = time.time()
	run_test()
	run_stop = time.time()
	elapsed_time = run_stop - run_start

	hours = int(elapsed_time // 3600)
	minutes = int((elapsed_time % 3600) // 60)
	seconds = int(elapsed_time % 60)
	print(f'Total Run Time: {hours}:{minutes}:{seconds}')

	"""
	Accumulate the test results into a dictionary. The output is two files; CSV for using a spreadsheet and formatted 
	markdown for use in readme and specification documents.

	Formats:
		CSV: <noise_db>, <duration>, <tps-1-pct>, <tps-2-pct>
		Markdown: |<noise_db>|<duration>|<tps-1-pct>|<tps-2-pct>|

	Dict Structure:
	{
		"<duration>":{
		 	"<noise_db>"}:{
	 			"<tps-1-mode>": <tps-1-pct>,
	 			"<tps-2-mode>": <tps-2-pct>
	 		}
	 	}
	}
	"""

	tc_stm_results: dict = {}

	# Accumulate demod test results in a dict
	htrf_pat = f'./test_data/@demod_test_*_res.txt'
	rflist = os_sorted(glob.glob(htrf_pat))
	if len(rflist) == 0:
		print(f'No test results files found.')
		return

	# loop through the results lines
	for rfile in rflist:
		rlines = open(rfile, 'r').readlines()
		for rline in rlines:
			# Each line has the format <tps>:<duration>:<noise>:<success-cnt>

			vals = rline.replace('\n', '').split(':')
			tps_mode = vals[0]
			duration = vals[1]
			snr_db = int(vals[2])
			scnt = int(vals[3])

			# expand structure as needed
			if duration not in tc_stm_results:
				tc_stm_results[duration] = {}

			if snr_db not in tc_stm_results[duration]:
				tc_stm_results[duration][snr_db] = {}

			if tps_mode not in tc_stm_results[duration][snr_db]:
				tc_stm_results[duration][snr_db][tps_mode] = scnt
			else:
				tc_stm_results[duration][snr_db][tps_mode] += scnt

		# End line loop
	# End file loop

	# Initialize consolidated results .csv file
	csvname = f'./test_data/@@accumulated_res.csv'
	csvfile = open(csvname, 'w')
	csvfile.write(f'\"SNR dB\", \"Dur\",\"TPS-1 %\",\"TPS-2 %\"\n')
	csvfile.flush()

	# Create consolidated results .md file
	mdname = f'./test_data/@@accumulated_res.md'
	mdfile = open(mdname, 'w')
	mdfile.write(f"|Dur|SNR dB|TPS-1 %|TPS-2 %|\n")
	mdfile.write(f"|---|---|---|---|\n")
	mdfile.flush()

	# Loop through results dict building output lines
	for duration in tc_stm_results.keys():  # loop through durations
		for snr_db in tc_stm_results[duration].keys():  # Loop through noise levels
			# build output lines for TPS-1 and TPS-2
			if '1' in tc_stm_results[duration][snr_db]:
				tps_1 = tc_stm_results[duration][snr_db]['1']
			else:
				tps_1 = 0

			if '2' in tc_stm_results[duration][snr_db]:
				tps_2 = tc_stm_results[duration][snr_db]['2']
			else:
				tps_2 = 0

			csvfile.write(f"\"{duration}\",\"{snr_db}\",\"{tps_1}\",\"{tps_2}\"\n")
			mdfile.write(f"|{duration}|{snr_db}|{tps_1}|{tps_2}|\n")

	# Finalize .csv file
	csvfile.flush()
	csvfile.close()

	# Finalize .md file
	mdfile.flush()
	mdfile.close()

	return


# =============================================================================
if __name__ == "__main__":
	main()
