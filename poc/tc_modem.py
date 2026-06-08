"""
tc_modem.py:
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
This is an example implementation of the TC~STM modem. It is ***NOT*** intended to be a reference implementation.
Given TC~STM is extremely simple, there are unlimited approaches to implement a TC~STM Modem solution.

"""
import numpy as NP
import numpy as np

import tc_stm_constants as TC

"""
tc_modem.py: TinCan Modem Sample Implementation in Python
"""

# =============================================================================
# ModResults Class
# =============================================================================
class ModResults:
	"""Holds the results of a call to the modulation methods."""
	mod_success:bool = False
	payload_protocol_id: int = 0x0000
	audio_length: int = None
	payload_symbol_count: int = None

	modulated_audio: bytes
	message: str

# End ModResults class


# =============================================================================
# AudioAnalysis Class
# =============================================================================
class AudioAnalysis:
	"""Holds the results of an audio segment analysis."""
	audio_segment: NP.ndarray | None = None
	seg_begin: int
	seg_end: int
	seg_length: int

	tone_powers: list = [] # Collection of tone powers
	tone_flags: list = [] # Collection of tone-present flags
	tone_confidence: list = [] # Collection of tone detection confidence values. See analyze()
	threshold_mult: float = None

	ln_threshold_power: float = None
	hn_threshold_power: float = None
	ct_threshold_power: float = None

	ln_min_power: float
	ln_max_power: float
	hn_min_power: float
	hn_max_power: float
	ct_min_power: float
	ct_max_power: float

	low_nibble: int | None = None
	high_nibble: int | None = None
	sync1: bool = False
	sync2: bool = False
	eot: bool = False
	error: bool = False
	message: str = ""


	# =============================================================================
	def __init__(self, audio: NP.ndarray, start_ms: int, end_ms: int, threshold_mult: float = 0.90, confidence: float = 0.10, tone_set: list[int] = TC.ALL_TONE_IDS):
		"""
		Initializes the audio analysis object and performs an analysis of an audio segment.
		NOTE: Generally, objects instantiated from this class cannot be reused.

		:param audio:
		:param start_ms:
		:param end_ms:
		:param threshold_mult:
		:param confidence:
		:param tone_set: List if tone index values for tones to be included in the analysis.

		"""
		self.audio_segment = self.get_audio_segement(audio, start_ms, end_ms)
		if self.error:
			return

		self.threshold_mult = threshold_mult
		self.set_tone_powers(tone_set) # Get tone powers
		self.analyze(threshold_mult, confidence) # Analyze for tone presence

		return


	# =============================================================================
	def set_tone_powers(self, tone_set: list[int]) -> None:
		"""
		Sets the power of each tone in the current audio_segment.

		NOTE: This method can be called directly with different tone sets ***IF*** the audio segment has been loaded.

		:param tone_set: List of tone index values. Valid range 0 to 15
		:return:
		"""
		# Validate an audio segment is loaded
		if self.audio_segment is None:
			self.error = True
			self.message = "Audio segment not set"
			return

		# initialize
		self.tone_powers = []
		self.tone_flags = []

		# Init min and max powers
		self.ln_min_power = self.hn_min_power = self.ct_min_power = 10000000 # Higher than the highest possible power
		self.ln_max_power = self.hn_max_power = self.ct_max_power = 0.0
		self.tone_powers = [0.0] * len(TC.TONES)

		# Do tone detections and capture per-tone power
		for tidx in tone_set:#range(0, len(TC.TONES)):

			tfreq = TC.TONES[tidx]
			tpow = round(self.goertzel(self.audio_segment, tfreq) * 10000, 6)
			self.tone_powers[tidx] = tpow

			if tidx in TC.LOW_NIBBLE_TONE_IDS:
				self.ln_min_power = min(self.ln_min_power, tpow)
				self.ln_max_power = max(self.ln_max_power, tpow)

			elif tidx in TC.HIGH_NIBBLE_TONE_IDS:
				self.hn_min_power = min(self.hn_min_power, tpow)
				self.hn_max_power = max(self.hn_max_power, tpow)

			elif tidx in TC.CONTROL_TONE_IDS:
				self.ct_min_power = min(self.ct_min_power, tpow)
				self.ct_max_power = max(self.ct_max_power, tpow)

			else:
				# This is really an error
				raise ValueError(f'Invalid tone set: {tone_set}')

		return


	# =============================================================================
	def analyze(self, threshold_mult: float = 0.90, confidence_scale: float = 0.10) -> None:
		"""
		Given a threshold, uses tone_powers and average_power values to calculate the tone_flags,
		low_nibble, high_nibble, sync1, sync2, and eot. This method can be called multiple times to recalculate the
		flags and confidence using different threshold and margin values.

		*** IMPORTANT ***: The tone_powers array MUST be populated before calling this method. See set_tone_powers()

		:param threshold_mult: Establishes the tone-present power threshold. The threshold is calculated as:
					threshold_power = ((max_power - min_power) - min_power) * threshold_mult

				where:
					max_power and min_power are the maximum and minimum powers for tones within the analysis set

				Tones that have a power greater than the threshold are considered 'present'. Higher threshold_mult values
				result in lower sensitivity meaning a tone must have a much higher power to be considered 'present'.

				Generally a value of 0.90 is sufficient to detect a tone. A value of 0.000001 increases the sensitivity for
				very noisy conditions or when the tone is present in a small fraction of the total audio segment. Very
				low threshold_mult values can produce frequent false-positive detections.

				NOTE: Separate thresholds are calculated for the low-nibble, high-nibble, and control tone sets.

		:param confidence_scale: A value used to establish a power range for calculating the confidence in the tone-present
				decision (e.g. the tone-present-flag setting).

				The tone confidence power is calculated as:
					confidence = (abs(tone_power - threshold_power) / min_power) / confidence_scale

				A confidence value of 1.0 means the tone-power is significantly above or below the threshold and the
				tone-present flag setting is highly trusted. A confidence value less than 1.0 means the tone-present
				flag setting maybe incorrect. The closer the confidence value is to 0.0, the less accurate the
				tone-flag setting is likely to be.

				NOTE: The confidence value can be used to generate a list of erasures passed to Reed-Solomon decode().

		:return: None
		"""
		self.low_nibble = None
		self.high_nibble = None
		self.sync1 = False
		self.sync2 = False
		self.eot = False
		self.threshold_mult = threshold_mult

		# Calc threshold for each tone group
		self.ln_threshold_power = round((self.ln_max_power - self.ln_min_power) * self.threshold_mult, 6)
		self.hn_threshold_power = round((self.hn_max_power - self.hn_min_power) * self.threshold_mult, 6)
		self.ct_threshold_power = round((self.ct_max_power - self.ct_min_power) * self.threshold_mult, 6)

		# Set presence flags and confidence values
		self.tone_flags = []
		self.tone_confidence = []
		for idx in range(0, len(self.tone_powers)):
			# Set tone present flags and confidence by measuring against the average power
			if idx >= 0 and idx < 16: # Low nibble tones
				self.tone_flags.append(True if (self.ln_threshold_power > 0.0 and self.tone_powers[idx] >= self.ln_threshold_power) else False)
				confidence = 1.0 if self.ln_threshold_power <= 0.0 else (abs(self.tone_powers[idx] - self.ln_threshold_power) / self.ln_threshold_power) / confidence_scale
				self.tone_confidence.append(min(1.0, confidence))

			elif idx < 32: # High nibble tones
				self.tone_flags.append(True if (self.hn_threshold_power > 0.0 and self.tone_powers[idx] >= self.hn_threshold_power) else False)
				confidence = 1.0 if self.hn_threshold_power <= 0.0 else (abs(self.tone_powers[idx] - self.hn_threshold_power) / self.hn_threshold_power) / confidence_scale
				self.tone_confidence.append(min(1.0, confidence))

			else: # Control tones
				self.tone_flags.append(True if (self.ct_threshold_power > 0.0 and self.tone_powers[idx] >= self.ct_threshold_power) else False)
				confidence = 1.0 if self.ct_threshold_power <= 0.0 else (abs(self.tone_powers[idx] - self.ct_threshold_power) / self.ct_threshold_power) / confidence_scale
				self.tone_confidence.append(min(1.0, confidence))
		# End idx loop

		# Set the TC~STM control tone presence flags
		self.sync1 = self.tone_flags[TC.tone2idx(TC.SYNC_1)]
		self.sync2 = self.tone_flags[TC.tone2idx(TC.SYNC_2)]
		self.eot = self.tone_flags[TC.tone2idx(TC.EOT_TONE)]

		# Set the high and low nibble values if possible
		self.low_nibble: int = None
		self.high_nibble: int = None
		lnpow: float = 0
		hnpow: float = 0
		for idx in range(0, 16):
			# eval low nibble tone powers
			if self.tone_flags[idx]: # low nibble
				if self.tone_powers[idx] > lnpow:
					lnpow = self.tone_powers[idx]
					self.low_nibble = idx

			# eval high nibble tone powers
			if self.tone_flags[idx+16]: # high nibble
				if self.tone_powers[idx+16] > hnpow:
					hnpow = self.tone_powers[idx+16]
					self.high_nibble = idx
		# End idx loop

		return


	# =============================================================================
	def get_tone_flag(self, tone:any) -> bool:
		"""
		Returns the presence flag of the specified tone. The tone can be expressed as an integer index into TC.TONES,
		a tone string name (TC.TONE_NAMES), or a float tone frequency.

		:param tone: tone name, index, or frequency
		:return: boolean presence flag
		"""
		tone_idx: int
		if type(tone) == int: # tone index into TC.TONES
			tone_idx = tone

		elif type(tone) == float: # tone frequency
			tone_idx = TC.hz2idx(tone)

		elif type(tone) == str: # tone name
			tone_idx = TC.tone2idx(tone)

		else:
			self.error = True
			self.message = f'Invalid parameter "{tone}" passed to AudioAnalysis.get_tone_flag()'
			return self.error

		return self.tone_flags[tone_idx]


	# =============================================================================
	def get_tone_power(self, tone: any) -> float:
		"""
		Returns the power of the specified tone. The tone can be expressed as an integer index into TC.TONES,
		a tone string name (TC.TONE_NAMES), or a float tone frequency.

		:param tone: tone name, index, or frequency
		:return: float tone power
		"""
		tone_idx: int
		if type(tone) == int: # tone index into TC.TONES
			tone_idx = tone

		elif type(tone) == float: # tone frequency
			tone_idx = TC.hz2idx(tone)

		elif type(tone) == str: # tone name
			tone_idx = TC.tone2idx(tone)

		else:
			self.error = True
			self.message = f'Invalid parameter "{tone}" passed to AudioAnalysis.get_tone_power()'
			return self.error

		return self.tone_powers[tone_idx]


	# =============================================================================
	def get_tone_confidence(self, tone: any) -> float:
		"""
		Returns the power of the specified tone. The tone can be expressed as an integer index into TC.TONES,
		a tone string name (TC.TONE_NAMES), or a float tone frequency.

		:param tone: tone name, index, or frequency
		:return: float tone power
		"""
		tone_idx: int
		if type(tone) == int: # tone index into TC.TONES
			tone_idx = tone

		elif type(tone) == float: # tone frequency
			tone_idx = TC.hz2idx(tone)

		elif type(tone) == str: # tone name
			tone_idx = TC.tone2idx(tone)

		else:
			self.error = True
			self.message = f'Invalid parameter "{tone}" passed to AudioAnalysis.get_tone_confidence()'
			return self.error

		return self.tone_confidence[tone_idx]


	# =============================================================================
	def get_audio_segement(self, audio: NP.ndarray, start_ms: int, end_ms: int) -> NP.ndarray:
		"""Returns an audio segment with start and end expressed in milliseconds"""
		if start_ms < 0 or end_ms < start_ms or len(audio) < TC.ms2sam(end_ms - 1):
			self.error = True
			self.message = f"FAILURE: Requested audio segment {start_ms} to {start_ms + end_ms} ms ({TC.ms2sam(start_ms)} - {TC.ms2sam(end_ms)}) is out of range. Audio len {len(audio)}."
			return NP.ndarray((0,0))

		return audio[TC.ms2sam(start_ms):TC.ms2sam(end_ms)]


	# =============================================================================
	def trim_to_full_cycles(self, audio, freq: float):
		"""
		Returns an audio segment that ***approximately** contains an integer number of full tone cycles using a
		48 kHz sample rate

		:param audio: PCM audio
		:param freq: tone frequency in Hz
		:return: Trimmed PCM audio segment
		"""
		M = round(TC.SAMPLE_RATE / freq)
		num_cycles = len(audio) // M
		return audio[:num_cycles * M]


	# =============================================================================
	def goertzel(self, audio, freq):
		"""Returns the Goertzel derrived power of the given tone frequency within the audio segment"""
		# Trim the audio to contain ***approximately*** full cycles of freq
		segment = self.trim_to_full_cycles(audio, freq)
		N = len(segment)
		if N == 0:
			return 0.0
		omega = 2 * NP.pi * freq / TC.SAMPLE_RATE
		coeff = 2 * NP.cos(omega)
		q0 = q1 = q2 = 0.0
		for x in segment:
			q0 = coeff * q1 - q2 + x
			q2 = q1
			q1 = q0
		real = q1 - q2 * NP.cos(omega)
		imag = q2 * NP.sin(omega)
		magnitude_squared = real ** 2 + imag ** 2
		return (magnitude_squared / (N * N))

# End AudioAnalysis Class


# =============================================================================
# DemodResults Class
# =============================================================================
class DemodResults:
	"""
	Holds the results of a call to the demodulation methods.
	"""
	message: str = ""
	sync_success: bool = False
	sync_point_ms: int = 0
	metadata_start_ms: int = 0
	tc_stm_version: int =  -1
	payload_protocol_id: int = 0x0000
	tps_mode: int = 0
	payload_start_ms: int = 0
	payload_data: bytearray = bytearray()
	payload_symbol_count: int = 0
	demod_success: bool = False
	log_file_name: str
	last_audio_anal: AudioAnalysis

# End DemodResults class


# =============================================================================
# Demodulation Methods
# =============================================================================
def synchronize(audio: NP.ndarray) -> DemodResults:
	"""
	Attempts to synchronize the audio segmenting by first locating the transition from SYNC-1 to SYNC-2.

	:param audio: pcm audio samples in a list
	:return: demodulation results object
	"""

	dmres: DemodResults = DemodResults()

	"""
	Begin searching for SYNC-1. It is possible (or likely) the receiver missed some of the SYNC-1 symbol or even
	included some audio prior to the beginning of SYNC-1. We start by assuming SYNC-1 begins at audio[0] and
	has the full 750 ms duration. The ultimate goal is to locate the transition from SYNC-1 to SYNC-2.
	"""

	# Calc limit of segment start. Includes header block only, excludes SYNC-1 and EOT which may be shorter than TC.EOT_SYMBOL_DURATION_MS
	max_start_ms: int = TC.sam2ms(len(audio)) - (TC.HEADER_SYMBOL_DURATION_MS * 6) # TODO: Validate this

	sync1_found: bool = False
	seg_start_ms: int = 0
	seg_size_ms: int = TC.HEADER_SYMBOL_DURATION_MS
	seg_slew_ms: int = 50 # arbitrary slew size - hand tuned
	threshold: float = 0.95 # arbitrary average sensitivity - hand tuned
	anal: AudioAnalysis

	# This loop serves two purposes. First, it looks for SYNC-1 to verify this is a TC~STM signal. Second, it looks
	# for SYNC-2 without SYNC-1 as the first step in detecting the transition from SYNC-1 to SYNC-2.
	while True:
		anal = AudioAnalysis(audio, seg_start_ms, seg_start_ms + seg_size_ms, threshold, 0.03, TC.CONTROL_TONE_IDS)
		dmres.last_audio_anal = anal
		if anal.error:
			dmres.sync_success = False
			dmres.message = anal.message
			return dmres

		if anal.sync1 and anal.get_tone_confidence(TC.SYNC_1) > 0.95: # requires high confidence
			# confirms we have a TC~STM signal
			sync1_found = True

		if sync1_found and not anal.sync1 and anal.sync2 and anal.get_tone_confidence(TC.SYNC_2) > 0.95:
			# We previously found SYNC-1, and have reached a point where SYNC-1 is not present and SYNC-2 is.
			# We are close to the sync point.
			break

		# Do bounds checking
		seg_start_ms += seg_size_ms
		if seg_start_ms > max_start_ms:
			# Error, cannot move the segment start, too near the end of the audio
			dmres.sync_success = False
			dmres.message = (f"Synchronization FAIL: Could not detect SYNC-1/SYNC-2 transition. "
			                 f"SegStart {seg_start_ms} ms exceeds MaxStart {max_start_ms} ms. "
			                 f"Sync-1: {anal.sync1} ({anal.tone_powers[TC.tone2idx(TC.SYNC_1)]}), Sync-2: {anal.sync2} ({anal.tone_powers[TC.tone2idx(TC.SYNC_2)]}). "
			                 f"Threshold: {anal.ct_threshold_power}, Audio Len: {TC.sam2ms(len(audio))} ms, Header len {TC.HEADER_SYMBOL_DURATION_MS * 7} ms.")
			return dmres

		continue

	# At this point we detected SYNC-1 then found SYNC-2 without SYNC-1. This confirms we are working with a TC~STM
	# signal, and we should be within 50 ms of the transition from SYNC-1 to SYNC-2. Now we need to fine tune the
	# sync point. We move the segment start backward slowly until we again detect SYNC-1 using extremely high
	# sensitivity.
	seg_slew_ms = 5 # slowly move the segment start backward
	seg_start_ms -= seg_slew_ms
	threshold: float = 0.00001 # extreme high sensitivity
	while True:
		anal = AudioAnalysis(audio, seg_start_ms, seg_start_ms + seg_size_ms, threshold, tone_set = TC.CONTROL_TONE_IDS)
		dmres.last_audio_anal = anal
		if anal.error:
			dmres.sync_success = False
			dmres.message = anal.message
			return dmres

		if anal.sync1:
			# SYNC-1 detected, we have found the sync point
			dmres.sync_point_ms = seg_start_ms + seg_slew_ms
			dmres.metadata_start_ms = dmres.sync_point_ms + TC.HEADER_SYMBOL_DURATION_MS
			dmres.sync_success = True
			return dmres

		elif not anal.sync2:
			# Error, did not detect SYNC-2 - should never happen
			dmres.sync_success = False
			dmres.message = (f"Synchronization FAIL: Lost SYNC-2 while fine tuning the sync point location. "
							 f"SegStart: {seg_start_ms}, SYNC-2 Pwr: {anal.get_tone_power(TC.SYNC_2)} , Conf: {anal.get_tone_confidence(TC.SYNC_2)}, "
							 f"CT-Thresh: {anal.ct_threshold_power}, CT-Max: {anal.ct_max_power}, CT-Min: {anal.ct_min_power}")
			return dmres

		elif seg_start_ms < seg_slew_ms:
			# We've backed up as far as we can. This should never happen.
			dmres.sync_success = False
			dmres.message = f"Synchronization FAIL: Could not fine tune the sync point location. Reached seg_start {seg_start_ms}ms"
			return dmres

		seg_start_ms -= seg_slew_ms
	# End indefinite loop


# =============================================================================
def extract_header_block(audio: NP.ndarray) -> DemodResults:
	"""
	Attempts to extract the TC~STM header block from the audio segment. The header block has a fixed structure
	:param audio:
	:return:
	"""
	# The first step is to synchronize the segmenting of the audio.
	dmres: DemodResults = synchronize(audio)

	if not dmres.sync_success:
		# Synchronization failed.
		return dmres

	# Extract metadata values - TC~STM version first
	threshold: float = 0.80 # Hand tuned
	seg_start_ms = dmres.metadata_start_ms
	anal = AudioAnalysis(audio, seg_start_ms, seg_start_ms + TC.HEADER_SYMBOL_DURATION_MS, threshold, tone_set = TC.LOW_NIBBLE_TONE_IDS)
	dmres.last_audio_anal = anal
	if anal.error:
		dmres.sync_success = False
		dmres.message = anal.message
		return dmres

	if anal.low_nibble is None:
		dmres.sync_success = False
		dmres.message = f'Header Extract Failed: Could not detect a high-nibble tone at {seg_start_ms}.'
		return dmres

	dmres.tc_stm_version = anal.low_nibble

	# Extract payload protocol ID - each nibble is a separate symbol
	seg_start_ms += TC.HEADER_SYMBOL_DURATION_MS
	anal = AudioAnalysis(audio, seg_start_ms, seg_start_ms + TC.HEADER_SYMBOL_DURATION_MS, threshold, tone_set = TC.HIGH_NIBBLE_TONE_IDS)
	dmres.last_audio_anal = anal
	if anal.error:
		dmres.sync_success = False
		dmres.message = anal.message
		return dmres

	if anal.high_nibble is None:
		dmres.sync_success = False
		dmres.message = f'Header Extract Failed: Could not detect a high-nibble tone at {seg_start_ms}.'
		return dmres

	ph_hbhn = anal.high_nibble & 0x0f

	seg_start_ms += TC.HEADER_SYMBOL_DURATION_MS
	anal = AudioAnalysis(audio, seg_start_ms, seg_start_ms + TC.HEADER_SYMBOL_DURATION_MS, threshold, tone_set = TC.LOW_NIBBLE_TONE_IDS)
	dmres.last_audio_anal = anal
	if anal.error:
		dmres.sync_success = False
		dmres.message = anal.message
		return dmres

	if anal.low_nibble is None:
		dmres.sync_success = False
		dmres.message = f'Header Extract Failed: Could not detect a high-nibble tone at {seg_start_ms}.'
		return dmres

	ph_hbln = anal.low_nibble & 0x0f

	seg_start_ms += TC.HEADER_SYMBOL_DURATION_MS
	anal = AudioAnalysis(audio, seg_start_ms, seg_start_ms + TC.HEADER_SYMBOL_DURATION_MS, threshold, tone_set = TC.HIGH_NIBBLE_TONE_IDS)
	dmres.last_audio_anal = anal
	if anal.error:
		dmres.sync_success = False
		dmres.message = anal.message
		return dmres

	if anal.high_nibble is None:
		dmres.sync_success = False
		dmres.message = f'Header Extract Failed: Could not detect a high-nibble tone at {seg_start_ms}.'
		return dmres

	ph_lbhn = anal.high_nibble & 0x0f

	seg_start_ms += TC.HEADER_SYMBOL_DURATION_MS
	anal = AudioAnalysis(audio, seg_start_ms, seg_start_ms + TC.HEADER_SYMBOL_DURATION_MS, threshold, tone_set = TC.LOW_NIBBLE_TONE_IDS)
	dmres.last_audio_anal = anal
	if anal.error:
		dmres.sync_success = False
		dmres.message = anal.message
		return dmres

	if anal.low_nibble is None:
		dmres.sync_success = False
		dmres.message = f'Header Extract Failed: Could not detect a high-nibble tone at {seg_start_ms}.'
		return dmres

	ph_lbln = anal.low_nibble & 0x0f

	# concatenate the nibble values
	pnh = (ph_hbhn << 12) | (ph_hbln << 8) | (ph_lbhn << 4) | ph_lbln
	dmres.payload_protocol_id = pnh
	dmres.payload_start_ms = seg_start_ms + TC.HEADER_SYMBOL_DURATION_MS

	return dmres


# =============================================================================
def simple_demodulate(audio: NP.ndarray, data_symbol_duration_ms:int, tps_mode:int) -> DemodResults:

	# extract header
	dmres = extract_header_block(audio)
	if not dmres.sync_success:
		return dmres

	# extract payload
	return simple_demodulate_payload(dmres, audio, data_symbol_duration_ms, tps_mode)


# =============================================================================
def simple_demodulate_payload(dmres: DemodResults, audio: NP.ndarray, data_symbol_duration_ms:int, tps_mode:int,
			threshold: float = 0.90) -> DemodResults:
	"""
	Demodulation involves decoding segments of the audio using the symbol duration and TPS mode specified.

	NOTE: This method can be used ***ONLY*** when the payload data was encoded using a constant symbol duration and
		tones-per-symbol mode.

	:param audio: PCM audio bytes
	:param data_symbol_duration_ms: Data symbol duration in ms. This value is defined by the payload protocol. Reasonable range is 50 - 750.
	:param tps_mode: Tones per symbol mode. Must be 1 or 2.
	:param threshold: Demodulation threshold. Lower values equal higher sensitivity. Must be greater than 0. Default is 0.90
	:return: demod_results
	"""
	pls_cnt: int = 0

	# Do parameter sanity checks
	dmres.tps_mode = tps_mode
	if tps_mode not in [1, 2]:
		dmres.demod_success = False
		dmres.payload_symbol_count = pls_cnt
		dmres.message = "Invalid TPS mode. Must be 1 or 2."
		return dmres

	if data_symbol_duration_ms <= 0:
		dmres.demod_success = False
		dmres.payload_symbol_count = pls_cnt
		dmres.message = "Data symbol duration must be greater than 0."
		return dmres

	# This check does not include SYNC-1 or EOT, both of which can be shorter than the expected length due to
	# the possibility the receiver missed some of SYNC-1 and/or did not include all of EOT
	if TC.sam2ms(len(audio)) <= (TC.HEADER_SYMBOL_DURATION_MS * 5):
		dmres.demod_success = False
		dmres.payload_symbol_count = pls_cnt
		dmres.message = "Audio length is too small to hold a TC~STM signal."
		return dmres

	# Decode the payload
	anal: AudioAnalysis | None = None
	dmres.payload_data = bytearray()
	seg_start_ms: int = dmres.payload_start_ms
	while True:
		if TC.sam2ms(len(audio)) - seg_start_ms <= TC.HEADER_SYMBOL_DURATION_MS:
			# Check for end of transmission
			anal = AudioAnalysis(audio, seg_start_ms, seg_start_ms + (TC.sam2ms(len(audio)) - seg_start_ms), threshold, tone_set = TC.CONTROL_TONE_IDS)
			if anal.error:
				dmres.sync_success = False
				dmres.message = anal.message
				return dmres

			elif anal.eot:
				dmres.demod_success = True
				dmres.payload_symbol_count = pls_cnt
				return dmres

			else:
				dmres.demod_success = False
				dmres.payload_symbol_count = pls_cnt
				dmres.message = (f"Symb Cnt: {dmres.payload_symbol_count}. Next segment ({seg_start_ms} for "
								 f"{data_symbol_duration_ms}) will exceed the audio length of {TC.sam2ms(len(audio))} ms. "
								 f"Should have detected EOT by now. EOT: {anal.eot}, EOT Pwr: {anal.tone_powers[TC.tone2idx(TC.EOT_TONE)]}, Threshold: {anal.ct_threshold_power}.")
				return dmres

		if tps_mode == 1:
			tone_set = TC.HIGH_NIBBLE_TONE_IDS

		else:
			tone_set = TC.DATA_TONE_IDS

		anal = AudioAnalysis(audio, seg_start_ms, seg_start_ms + data_symbol_duration_ms, threshold, tone_set = tone_set)
		dmres.last_audio_anal = anal
		if anal.error:
			dmres.sync_success = False
			dmres.message = anal.message
			return dmres

		if anal.high_nibble is None:
			# NOTE: Assumes proper sync. This can fail if sync is lost.
			dmres.demod_success = False
			dmres.payload_symbol_count = pls_cnt
			dmres.message = (f'Demodulation Failed: Could not detect a high-nibble tone at {seg_start_ms}. '
			                 f'Symb Cnt: {dmres.payload_symbol_count}.')
			return dmres

		hnib = anal.high_nibble & 0x0f
		pls_cnt += 1

		# Get low nibble based on tps_mode
		if tps_mode == 1:
			seg_start_ms += data_symbol_duration_ms
			if seg_start_ms >= TC.sam2ms(len(audio)):
				pass

			anal = AudioAnalysis(audio, seg_start_ms, seg_start_ms + data_symbol_duration_ms, threshold, tone_set = TC.LOW_NIBBLE_TONE_IDS)
			dmres.last_audio_anal = anal
			if anal.error:
				dmres.sync_success = False
				dmres.payload_symbol_count = pls_cnt + 1
				dmres.message = anal.message
				return dmres

			if anal.low_nibble is None:
				dmres.demod_success = False
				dmres.payload_symbol_count = pls_cnt + 1
				dmres.message = (f'Demodulation Failed: Could not detect a low-nibble tone at {seg_start_ms}. '
				                 f'Symb Cnt: {dmres.payload_symbol_count}.')
				return dmres

			lnib = anal.low_nibble & 0x0f
			pls_cnt += 1

		elif tps_mode == 2:
			if anal.low_nibble is None:
				# NOTE: Assumes proper sync. This can fail if sync is lost.
				dmres.demod_success = False
				dmres.payload_symbol_count = pls_cnt
				dmres.message = (f'Demodulation Failed: Could not detect a low-nibble tone at {seg_start_ms}. '
				                 f'Symb Cnt: {dmres.payload_symbol_count}.')
				return dmres

			lnib = anal.low_nibble & 0x0f

		# Assemble payload byte
		dmres.payload_data.append((hnib << 4) | lnib)
		seg_start_ms += data_symbol_duration_ms
		if seg_start_ms >= TC.sam2ms(len(audio)):
			pass

		continue

	TC.logit(dmres.log_file_name, f"\tSymbols: {pls_cnt}")
	dmres.demod_success = True
	dmres.payload_symbol_count = pls_cnt
	dmres.message = f"Demodulation Successful. Symb Cnt: {dmres.payload_symbol_count}."

	return dmres


# =============================================================================
# Modulation methods
# =============================================================================
def gen_header(payload_protocol_name: str) ->  tuple[list, int]:
	"""
	Generate header block audio. All header block symbols are 750 ms using single-tone per symbol.
		SYNC-1 750 ms
		SYNC-2 750 ms
		TC~STM Version - low-nibble tone
		Payload Protocol ID 4 x 750 ms (high-byte/high-nibble, high-byte/low-nibble, low-byte/high-nibble, low-byte/low-nibble)

	:param payload_protocol_name:
	:return: numpy.ndarray containing header block audio data
	"""
	# Gen SYNC-1 and SYNC-2 tones
	audio_parts = []
	audio_parts.append(gen_tone(TC.HEADER_SYMBOL_DURATION_MS, TC.tone2hz(TC.SYNC_1), TC.TONE_AMP))
	audio_parts.append(gen_tone(TC.HEADER_SYMBOL_DURATION_MS, TC.tone2hz(TC.SYNC_2), TC.TONE_AMP))

	# Add TC~STM version using low-nibble tone
	audio_parts.append(gen_tone(TC.HEADER_SYMBOL_DURATION_MS, TC.LOW_NIBBLE_TONES[TC.TC_STM_VERSION], TC.TONE_AMP))

	# Add payload protocol ID.
	pl_proto_id = TC.get_payload_protocol_id(payload_protocol_name)
	ppnstr_id: bytes = pl_proto_id.to_bytes(2, 'big')
	for b in ppnstr_id:
		audio_parts.append(gen_tone(TC.HEADER_SYMBOL_DURATION_MS, TC.HIGH_NIBBLE_TONES[(b >> 4) & 0x0f], TC.TONE_AMP))
		audio_parts.append(gen_tone(TC.HEADER_SYMBOL_DURATION_MS, TC.LOW_NIBBLE_TONES[b & 0x0f], TC.TONE_AMP))

	return audio_parts, pl_proto_id


# =============================================================================
def simple_modulate(payload_protocol_name: str, data_bytes: bytearray, data_symbol_duration_ms: int, tps_mode: int) -> ModResults:
	"""
	Generates WAV (pcm) values for the TC~STM header and payload using the data symbol duration and TPS mode specified.
	A TC~STM header block is generated and placed before the payload symbols and an EOT symbol is appended.
	For detailed control over individual symbol generation, use custom_modulation() instead.

	NOTE: This method should be used only when the payload symbol duration and tones-per-symbol are constant. If
	payload symbol durations and/or tones-per-symbol vary, custom modulation must be used.

	:param payload_protocol_name:
	:param data_bytes:
	:param data_symbol_duration_ms:
	:param tps_mode: Tones per symbol. MUST be 1 or 2.
	:return:
	"""
	modres: ModResults = ModResults()

	# Encode the header block
	pcm, modres.payload_protocol_id = gen_header(payload_protocol_name)

	# Encode payload data using provided duration and TPS mode
	scnt: int = 0
	for data_byte in data_bytes:
		hnibble = (data_byte >> 4) & 0x0f
		lnibble = data_byte & 0x0f
		if tps_mode == 1:
			# Single tone per symbol mode
			# Always high nibble first, then low
			pcm.append(gen_tone(data_symbol_duration_ms, TC.HIGH_NIBBLE_TONES[hnibble], TC.TONE_AMP))
			pcm.append(gen_tone(data_symbol_duration_ms, TC.LOW_NIBBLE_TONES[lnibble], TC.TONE_AMP))
			scnt += 2

		elif tps_mode == 2:
			# Dual tone per symbol
			hpcm = gen_tone(data_symbol_duration_ms, TC.HIGH_NIBBLE_TONES[hnibble], TC.TONE_AMP)
			lpcm = gen_tone(data_symbol_duration_ms, TC.LOW_NIBBLE_TONES[lnibble], TC.TONE_AMP)
			pcm.append(hpcm + lpcm)
			scnt += 1

		else:
			modres.mod_success = False
			modres.message = f'Modulation Failed: Invalid TPS mode "{tps_mode}"'
			return modres

	# Add EOT
	pcm.append(gen_tone(TC.EOT_SYMBOL_DURATION_MS, TC.tone2hz(TC.EOT_TONE), TC.TONE_AMP))

	# Concatenate parts into the raw signal
	signal = NP.concatenate(pcm)

	# Condition the signal
	# NOTE: In TPS-2 mode clipping introduces some distortion. Linear scaling would be a better solution.
	signal = NP.clip(signal, -0.90, 0.90)
	signal = NP.int16(signal * 32767)

	modres.modulated_audio = signal.tobytes()
	modres.audio_length = len(modres.modulated_audio)
	modres.payload_symbol_count = scnt
	modres.mod_success = True

	return modres


# =============================================================================
def gen_tone(duration_ms: int, tone_hz: float, amp: float) -> NP.ndarray:
	# convert ms to samples
	duration = duration_ms / 1000.0
	n_samples = round(TC.SAMPLE_RATE * duration)
	if n_samples == 0:
		return NP.ndarray((0,0))

	t = NP.linspace(0, duration, n_samples, endpoint=False)
	signal = NP.zeros_like(t, dtype=NP.float64)
	signal += amp * NP.sin(2 * NP.pi * tone_hz * t)

	# Fade in/out
	fade_samples = round(TC.SAMPLE_RATE * TC.FADE_DURATION_MS / 1000)
	if fade_samples * 2 < n_samples:
		fade = NP.linspace(0, 1, fade_samples)
		signal[:fade_samples] *= fade
		signal[-fade_samples:] *= fade[::-1]

	return signal


# =============================================================================
def gen_silence(duration_ms: float) -> np.ndarray:
	"""
	Generate silence (zero PCM) for the given duration. This method was intended to test audio streams that
	include some amount of audio data prior to the start of SYNC-1. The current testing regimen does not include
	that test scenario.

	Args:
		duration_ms: Length of silence in milliseconds

	Returns:
		np.ndarray: 1D array of int16 samples (16-bit signed PCM)
	"""
	if duration_ms <= 0:
		return np.array([], dtype=np.int16)

	duration = duration_ms / 1000.0
	n_samples = round(TC.SAMPLE_RATE * duration)

	if n_samples <= 0:
		return np.array([], dtype=np.int16)

	# Most efficient and readable way
	return np.zeros(n_samples, dtype=np.int16)
