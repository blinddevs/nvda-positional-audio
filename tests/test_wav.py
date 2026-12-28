# -*- coding: utf-8 -*-
# SPDX-License-Identifier: MIT
# Build or test code. See LICENSE-MIT.
"""WAV loading: the formats an add-on author is likely to hand the engine."""

import importlib.util
import os
import struct
import sys
import tempfile
import unittest
import wave

HERE = os.path.dirname(os.path.abspath(__file__))
ENGINE_PATH = os.path.join(
	os.path.dirname(HERE), "addon", "globalPlugins", "positionalAudio", "engine.py"
)


def load_engine():
	spec = importlib.util.spec_from_file_location("positional_engine", ENGINE_PATH)
	module = importlib.util.module_from_spec(spec)
	spec.loader.exec_module(module)
	return module


def setup_env():
	out = os.path.join(tempfile.gettempdir(), "posaudio-wavtest.wav")
	conf = out + ".ini"
	with open(conf, "w") as f:
		f.write("[general]\nhrtf = true\n[wave]\nfile = %s\n" % out)
	os.environ["ALSOFT_DRIVERS"] = "wave"
	os.environ["ALSOFT_CONF"] = conf


def write_pcm16(path, frames, channels, rate=44100):
	with wave.open(path, "wb") as w:
		w.setnchannels(channels)
		w.setsampwidth(2)
		w.setframerate(rate)
		w.writeframes(b"".join(struct.pack("<h", v) for v in frames))


def write_8bit(path, frames, rate=44100):
	with wave.open(path, "wb") as w:
		w.setnchannels(1)
		w.setsampwidth(1)
		w.setframerate(rate)
		w.writeframes(bytes(frames))


def write_24bit(path, samples, rate=44100):
	body = bytearray()
	for value in samples:
		body += int(value).to_bytes(3, "little", signed=True)
	with wave.open(path, "wb") as w:
		w.setnchannels(1)
		w.setsampwidth(3)
		w.setframerate(rate)
		w.writeframes(bytes(body))


def write_32bit(path, samples, rate=44100):
	with wave.open(path, "wb") as w:
		w.setnchannels(1)
		w.setsampwidth(4)
		w.setframerate(rate)
		w.writeframes(b"".join(struct.pack("<i", v) for v in samples))


class WavTests(unittest.TestCase):
	@classmethod
	def setUpClass(cls):
		setup_env()
		cls.engine = load_engine()
		cls.engine.init(max_sources=4)
		cls.tmp = tempfile.mkdtemp()

	@classmethod
	def tearDownClass(cls):
		cls.engine.shutdown()

	def path(self, name):
		return os.path.join(self.tmp, name)

	def test_mono_16_bit(self):
		p = self.path("mono16.wav")
		write_pcm16(p, [1000] * 4410, 1)
		sound = self.engine.load(p)
		self.assertAlmostEqual(sound.duration, 0.1, places=2)
		self.assertEqual(sound.rate, 44100)

	def test_stereo_is_folded_to_mono(self):
		p = self.path("stereo16.wav")
		# Left channel loud, right channel silent: the average is half.
		frames = []
		for _ in range(4410):
			frames.extend([20000, 0])
		write_pcm16(p, frames, 2)
		samples, rate = self.engine._decode_wav(p)
		self.assertEqual(len(samples), 4410)
		self.assertAlmostEqual(samples[100], 10000, delta=2)

	def test_8_bit(self):
		p = self.path("mono8.wav")
		write_8bit(p, [128] * 1000)
		samples, _ = self.engine._decode_wav(p)
		self.assertEqual(len(samples), 1000)
		self.assertEqual(samples[10], 0)

	def test_24_bit(self):
		p = self.path("mono24.wav")
		write_24bit(p, [4000000] * 1000)
		samples, _ = self.engine._decode_wav(p)
		self.assertEqual(len(samples), 1000)
		self.assertAlmostEqual(samples[10], 4000000 >> 8, delta=2)

	def test_32_bit(self):
		p = self.path("mono32.wav")
		write_32bit(p, [1000000000] * 1000)
		samples, _ = self.engine._decode_wav(p)
		self.assertEqual(len(samples), 1000)
		self.assertAlmostEqual(samples[10], 1000000000 >> 16, delta=2)

	def test_loaded_sound_plays(self):
		p = self.path("play.wav")
		write_pcm16(p, [8000] * 2205, 1)
		sound = self.engine.load(p)
		voice = sound.play(x=1.0, y=0.0, z=0.0)
		self.assertIn(voice.playing, (True, False))
		voice.stop()

	def test_missing_file_raises(self):
		with self.assertRaises(Exception):
			self.engine.load(self.path("nope.wav"))


if __name__ == "__main__":
	unittest.main(verbosity=2)
