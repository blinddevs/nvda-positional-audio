# -*- coding: utf-8 -*-
# SPDX-License-Identifier: MIT
# Build or test code. See LICENSE-MIT.
"""Analysis helpers for the rendered test files.

OpenAL Soft's file-writer backend emits 32-bit float WAVE_FORMAT_EXTENSIBLE,
which Python's wave module refuses, so the parsing is done here directly.
"""

import struct

import numpy as np

WAVE_FORMAT_EXTENSIBLE = 0xFFFE
WAVE_FORMAT_IEEE_FLOAT = 3
WAVE_FORMAT_PCM = 1


def read_wav(path):
	"""Return (samples[frames, channels] as float64 in -1..1, rate)."""
	with open(path, "rb") as f:
		data = f.read()
	if data[:4] != b"RIFF" or data[8:12] != b"WAVE":
		raise ValueError("%s is not a RIFF/WAVE file" % path)
	pos = 12
	fmt = None
	payload = None
	while pos + 8 <= len(data):
		chunk_id = data[pos:pos + 4]
		size = struct.unpack_from("<I", data, pos + 4)[0]
		body = data[pos + 8:pos + 8 + size]
		if chunk_id == b"fmt ":
			fmt = body
		elif chunk_id == b"data":
			payload = body
		pos += 8 + size + (size & 1)
	if fmt is None or payload is None:
		raise ValueError("%s has no fmt or data chunk" % path)
	tag, channels, rate, _byte_rate, _align, bits = struct.unpack_from("<HHIIHH", fmt, 0)
	if tag == WAVE_FORMAT_EXTENSIBLE:
		tag = struct.unpack_from("<H", fmt, 24)[0]
	if tag == WAVE_FORMAT_IEEE_FLOAT and bits == 32:
		array = np.frombuffer(payload, dtype="<f4")
	elif tag == WAVE_FORMAT_PCM and bits == 16:
		array = np.frombuffer(payload, dtype="<i2").astype(np.float64) / 32768.0
	elif tag == WAVE_FORMAT_PCM and bits == 32:
		array = np.frombuffer(payload, dtype="<i4").astype(np.float64) / 2147483648.0
	else:
		raise ValueError("unsupported wav format tag=%d bits=%d" % (tag, bits))
	frames = len(array) // channels
	return array[:frames * channels].reshape(frames, channels).astype(np.float64), rate


def rms(signal):
	if len(signal) == 0:
		return 0.0
	return float(np.sqrt(np.mean(np.square(signal))))


def balance(left, right):
	total = rms(left) + rms(right)
	if total == 0:
		return 0.0
	return (rms(right) - rms(left)) / total


def spectrum(signal, rate, size=2048):
	"""Average magnitude spectrum of the loud part of the signal."""
	window = np.hanning(size)
	mono = signal
	step = size // 2
	acc = None
	count = 0
	for start in range(0, max(1, len(mono) - size), step):
		chunk = mono[start:start + size]
		if len(chunk) < size:
			break
		if rms(chunk) < 1e-4:
			continue
		mag = np.abs(np.fft.rfft(chunk * window))
		acc = mag if acc is None else acc + mag
		count += 1
	if acc is None:
		return np.zeros(size // 2 + 1)
	return acc / max(1, count)


def spectral_difference(signal_a, signal_b, rate):
	"""Normalised RMS difference of two magnitude spectra. 0 means the two
	signals carry the same directional cues."""
	a = spectrum(signal_a, rate)
	b = spectrum(signal_b, rate)
	scale = np.sqrt(np.mean(a ** 2))
	if scale == 0:
		return 0.0
	return float(np.sqrt(np.mean((a - b) ** 2)) / scale)


def periodic_spectrum(signal, period=2048):
	"""Average magnitude spectrum of a signal whose stimulus repeats every
	`period` samples. Alignment does not matter: a cyclic rotation of a block
	has the same magnitude spectrum."""
	start = onset(signal)
	frames = []
	i = start
	while i + period <= len(signal):
		frame = signal[i:i + period]
		if rms(frame) < 1e-4:
			break
		frames.append(np.abs(np.fft.rfft(frame)))
		i += period
	if not frames:
		return np.zeros(period // 2 + 1)
	return np.mean(frames, axis=0)


def periodic_difference(signal_a, signal_b, period=2048):
	a = periodic_spectrum(signal_a, period)
	b = periodic_spectrum(signal_b, period)
	scale = np.sqrt(np.mean(a ** 2))
	if scale == 0:
		return 0.0
	return float(np.sqrt(np.mean((a - b) ** 2)) / scale)


def periodic_shape_difference(signal_a, signal_b, period=2048):
	"""Like periodic_difference, but with each spectrum scaled to unit energy
	first, so it compares the *shape* of the two signals and ignores a level
	difference. A plain panner only changes level, so its shape difference is
	about zero; HRTF changes the shape, which is the cue that tells front from
	back and up from down."""
	a = periodic_spectrum(signal_a, period)
	b = periodic_spectrum(signal_b, period)
	na = np.sqrt(np.mean(a ** 2))
	nb = np.sqrt(np.mean(b ** 2))
	if na == 0 or nb == 0:
		return 0.0
	a = a / na
	b = b / nb
	return float(np.sqrt(np.mean((a - b) ** 2)))


def ear_dominance(left, right):
	"""Ratio of the quieter ear to the louder one. Near 0 means one ear got
	nothing, which is what hard panning does and what leaves no binaural cue."""
	l = rms(left)
	r = rms(right)
	hi = max(l, r)
	if hi == 0:
		return 0.0
	return min(l, r) / hi


def interaural_delay(left, right, rate, max_lag_ms=1.0):
	"""Lag in microseconds by which the right channel leads the left.

	Positive means the sound reaches the right ear first, so it is on the
	right. Real HRTF rendering produces this; a plain panner does not.
	"""
	if ear_dominance(left, right) < 0.02:
		# One ear is silent: there is no arrival time to compare.
		return 0.0
	max_lag = int(rate * max_lag_ms / 1000.0)
	n = min(len(left), len(right))
	if n < 2 * max_lag + 2:
		return 0.0
	best_lag = 0
	best = -1e18
	l = left - np.mean(left)
	r = right - np.mean(right)
	for lag in range(-max_lag, max_lag + 1):
		if lag >= 0:
			score = float(np.dot(l[lag:n], r[:n - lag]))
		else:
			score = float(np.dot(l[:n + lag], r[-lag:n]))
		if score > best:
			best = score
			best_lag = lag
	return best_lag * 1e6 / rate


def onset(signal, threshold=0.01):
	"""First index where a short window rises above the threshold."""
	window = 64
	for start in range(0, len(signal) - window, window):
		if rms(signal[start:start + window]) > threshold:
			return start
	return 0


def longest_gap_ms(signal, rate, window_ms=1.0, silence=0.004):
	"""Longest run of near-silence, in milliseconds.

	The stimulus is a continuous tone, so any run longer than a couple of
	milliseconds means the mixer was starved (the GIL test looks for this).
	"""
	window = max(1, int(rate * window_ms / 1000.0))
	longest = 0
	current = 0
	for start in range(0, len(signal) - window, window):
		if rms(signal[start:start + window]) < silence:
			current += 1
			longest = max(longest, current)
		else:
			current = 0
	return longest * window_ms
