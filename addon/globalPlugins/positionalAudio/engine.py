# -*- coding: utf-8 -*-
# SPDX-License-Identifier: MIT
# Part of the engine: it does not import NVDA. See LICENSE-MIT.
"""Real positional audio for NVDA add-ons, on top of OpenAL Soft.

The engine keeps a small, game-shaped API:

    from globalPlugins.positionalAudio import engine as pa

    pa.init()
    hum = pa.load("hum.wav")                 # Sound
    voice = hum.play(x=2.0, y=0.0, z=0.0, loop=True)   # Voice
    voice.move(x=0.0, y=2.0, z=0.0)
    pa.listener.set_pose(yaw=90.0)
    voice.stop()
    pa.shutdown()

Coordinate system (engine space, for game authors):

    x  metres to the right of the listener
    y  metres in front of the listener at yaw 0
    z  metres above the listener

    yaw    degrees, 0 = facing +y (north), 90 = facing +x (east),
           so yaw increases clockwise seen from above
    pitch  degrees, 0 = level, +90 = straight up

OpenAL itself uses right-handed coordinates with +Y up and -Z forward, so
everything is converted on the way in. The conversion lives in
`to_al_position` and `orientation_vectors` and is covered by tests.

Why OpenAL Soft: it does the spatialisation itself (HRTF with elevation,
distance attenuation, per-source cone), and it mixes on its own thread, so
Python and the GIL cannot starve the audio. See docs/design.md.
"""

import array
import atexit
import ctypes
import math
import os
import sys
import threading
import wave

__all__ = [
	"AudioError",
	"AudioUnavailable",
	"Sound",
	"Voice",
	"Listener",
	"init",
	"shutdown",
	"is_ready",
	"make_current",
	"load",
	"from_samples",
	"listener",
	"set_distance_model",
	"stats",
	"to_al_position",
	"orientation_vectors",
]

DEFAULT_MAX_SOURCES = 64
DEFAULT_RATE = 44100


class AudioError(Exception):
	"""Base class for engine failures."""


class AudioUnavailable(AudioError):
	"""Raised when no OpenAL library or no output device could be opened."""


# ---------------------------------------------------------------------------
# OpenAL constants (the subset this engine uses)
# ---------------------------------------------------------------------------

AL_NO_ERROR = 0
AL_SOURCE_RELATIVE = 0x0202
AL_BUFFER = 0x1009
AL_PITCH = 0x1003
AL_GAIN = 0x100A
AL_POSITION = 0x1004
AL_LOOPING = 0x1007
AL_ORIENTATION = 0x100F
AL_SOURCE_STATE = 0x1010
AL_PLAYING = 0x1012
AL_BUFFER_STATE = 0x2010
AL_DISTANCE_MODEL = 0xD000
AL_INVERSE_DISTANCE = 0xD001
AL_INVERSE_DISTANCE_CLAMPED = 0xD002
AL_REFERENCE_DISTANCE = 0x1020
AL_ROLLOFF_FACTOR = 0x1021
AL_MAX_DISTANCE = 0x1023
AL_VENDOR = 0xB001
AL_VERSION = 0xB002
AL_RENDERER = 0xB003

AL_FORMAT_MONO16 = 0x1101

ALC_HRTF_SOFT = 0x1992
ALC_HRTF_STATUS_SOFT = 0x1993
ALC_HRTF_SPECIFIER_SOFT = 0x1995
ALC_TRUE = 1
# ALC_HRTF_STATUS_SOFT values.
ALC_HRTF_DISABLED = 0
ALC_HRTF_ENABLED = 1
ALC_HRTF_DENIED = 2
ALC_HRTF_REQUIRED = 3
ALC_HRTF_HEADPHONES_DETECTED = 4
ALC_HRTF_UNSUPPORTED_FORMAT = 5
_HRTF_ON = (ALC_HRTF_ENABLED, ALC_HRTF_REQUIRED, ALC_HRTF_HEADPHONES_DETECTED)


def to_al_position(x, y, z):
	"""Engine space (x right, y forward, z up) to OpenAL space."""
	return (float(x), float(z), -float(y))


def orientation_vectors(yaw, pitch):
	"""Forward and up unit vectors in OpenAL space for a yaw/pitch pair.

	`yaw` and `pitch` are in degrees; see the module docstring for the
	convention. Returned as (fx, fy, fz, ux, uy, uz), ready for
	alListenerfv(AL_ORIENTATION, ...).
	"""
	yaw_r = math.radians(yaw)
	pitch_r = math.radians(pitch)
	cy = math.cos(yaw_r)
	sy = math.sin(yaw_r)
	cp = math.cos(pitch_r)
	sp = math.sin(pitch_r)
	# Engine space forward and up.
	fx, fy, fz = sy * cp, cy * cp, sp
	ux, uy, uz = -sy * sp, -cy * sp, cp
	# Engine space to OpenAL space.
	return (fx, fz, -fy, ux, uz, -uy)


# ---------------------------------------------------------------------------
# Library loading
# ---------------------------------------------------------------------------

_LIB_NAMES = {
	"win32": ("soft_oal.dll", "OpenAL32.dll", "openal32.dll"),
	"darwin": ("libopenal.1.dylib", "libopenal.dylib"),
	"linux": ("libopenal.so.1", "libopenal.so"),
}


def _addon_lib_dir():
	here = os.path.dirname(os.path.abspath(__file__))
	# .../addon/globalPlugins/positionalAudio/engine.py -> .../addon
	addon_root = os.path.dirname(os.path.dirname(here))
	return os.path.join(addon_root, "lib")


def _candidate_paths():
	"""Bundled library first, then the system one. Order matters: a machine
	with an old OpenAL32.dll installed should still get our copy."""
	lib = _addon_lib_dir()
	bits = "win64" if sys.maxsize > 2 ** 32 else "win32"
	if sys.platform == "win32":
		platform = "win32"
		out = [os.path.join(lib, bits, name) for name in _LIB_NAMES["win32"]]
		out += list(_LIB_NAMES["win32"])
	elif sys.platform == "darwin":
		platform = "darwin"
		out = [os.path.join(lib, "mac", name) for name in _LIB_NAMES["darwin"]]
		out += list(_LIB_NAMES["darwin"])
	else:
		platform = "linux"
		out = [os.path.join(lib, "linux", name) for name in _LIB_NAMES["linux"]]
		out += list(_LIB_NAMES["linux"])
	return platform, out


def _prepare_config():
	"""Point OpenAL Soft at the bundled alsoft.ini, if there is one.

	The ini only tunes buffer size and resampler quality; HRTF is requested
	through context attributes, so a missing or ignored ini never costs us
	the spatialisation itself.
	"""
	ini = os.path.join(_addon_lib_dir(), "alsoft.ini")
	if os.path.isfile(ini) and "ALSOFT_CONF" not in os.environ:
		os.environ["ALSOFT_CONF"] = ini


def _load_library():
	platform, candidates = _candidate_paths()
	errors = []
	loader = ctypes.WinDLL if platform == "win32" else ctypes.CDLL
	for path in candidates:
		try:
			lib = loader(path)
		except OSError as e:
			errors.append("%s: %s" % (path, e))
			continue
		_prototype(lib)
		return lib
	raise AudioUnavailable(
		"Could not load OpenAL. Tried:\n" + "\n".join(errors)
	)


def _prototype(lib):
	"""Declare argument and return types so 64-bit calls are not mangled.

	Getting this wrong is the classic 64-bit add-on bug: ctypes defaults
	integers to 32-bit C int, which truncates pointers and source ids.
	"""
	lib.alcOpenDevice.argtypes = [ctypes.c_char_p]
	lib.alcOpenDevice.restype = ctypes.c_void_p
	lib.alcCloseDevice.argtypes = [ctypes.c_void_p]
	lib.alcCloseDevice.restype = ctypes.c_bool
	lib.alcCreateContext.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_int)]
	lib.alcCreateContext.restype = ctypes.c_void_p
	lib.alcDestroyContext.argtypes = [ctypes.c_void_p]
	lib.alcDestroyContext.restype = None
	lib.alcMakeContextCurrent.argtypes = [ctypes.c_void_p]
	lib.alcMakeContextCurrent.restype = ctypes.c_bool
	lib.alcGetString.argtypes = [ctypes.c_void_p, ctypes.c_int]
	lib.alcGetString.restype = ctypes.c_char_p
	lib.alcGetError.argtypes = [ctypes.c_void_p]
	lib.alcGetError.restype = ctypes.c_int
	lib.alcIsExtensionPresent.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
	lib.alcIsExtensionPresent.restype = ctypes.c_bool
	lib.alcGetIntegerv.argtypes = [
		ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.POINTER(ctypes.c_int)
	]
	lib.alcGetIntegerv.restype = None

	lib.alGetError.argtypes = []
	lib.alGetError.restype = ctypes.c_int
	lib.alGetString.argtypes = [ctypes.c_int]
	lib.alGetString.restype = ctypes.c_char_p
	lib.alGenBuffers.argtypes = [ctypes.c_int, ctypes.POINTER(ctypes.c_uint)]
	lib.alGenBuffers.restype = None
	lib.alDeleteBuffers.argtypes = [ctypes.c_int, ctypes.POINTER(ctypes.c_uint)]
	lib.alDeleteBuffers.restype = None
	lib.alBufferData.argtypes = [
		ctypes.c_uint, ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_int
	]
	lib.alBufferData.restype = None
	lib.alGenSources.argtypes = [ctypes.c_int, ctypes.POINTER(ctypes.c_uint)]
	lib.alGenSources.restype = None
	lib.alDeleteSources.argtypes = [ctypes.c_int, ctypes.POINTER(ctypes.c_uint)]
	lib.alDeleteSources.restype = None
	lib.alSourcePlay.argtypes = [ctypes.c_uint]
	lib.alSourcePlay.restype = None
	lib.alSourceStop.argtypes = [ctypes.c_uint]
	lib.alSourceStop.restype = None
	lib.alSourceRewind.argtypes = [ctypes.c_uint]
	lib.alSourceRewind.restype = None
	lib.alSourcef.argtypes = [ctypes.c_uint, ctypes.c_int, ctypes.c_float]
	lib.alSourcef.restype = None
	lib.alSource3f.argtypes = [
		ctypes.c_uint, ctypes.c_int,
		ctypes.c_float, ctypes.c_float, ctypes.c_float,
	]
	lib.alSource3f.restype = None
	lib.alSourcei.argtypes = [ctypes.c_uint, ctypes.c_int, ctypes.c_int]
	lib.alSourcei.restype = None
	lib.alGetSourcei.argtypes = [
		ctypes.c_uint, ctypes.c_int, ctypes.POINTER(ctypes.c_int)
	]
	lib.alGetSourcei.restype = None
	lib.alListenerf.argtypes = [ctypes.c_int, ctypes.c_float]
	lib.alListenerf.restype = None
	lib.alListener3f.argtypes = [
		ctypes.c_int, ctypes.c_float, ctypes.c_float, ctypes.c_float
	]
	lib.alListener3f.restype = None
	lib.alListenerfv.argtypes = [ctypes.c_int, ctypes.POINTER(ctypes.c_float)]
	lib.alListenerfv.restype = None
	lib.alDistanceModel.argtypes = [ctypes.c_int]
	lib.alDistanceModel.restype = None


# ---------------------------------------------------------------------------
# WAV decoding
# ---------------------------------------------------------------------------

def _decode_wav(path):
	"""(samples_as_int16_array, rate) for a PCM wav file, folded to mono.

	Positional sources must be mono: a stereo buffer cannot be placed in
	space, OpenAL would just play it flat. Stereo files are averaged down so
	a stray stereo asset still works, at the cost of its stereo image.
	"""
	with wave.open(path, "rb") as w:
		channels = w.getnchannels()
		width = w.getsampwidth()
		rate = w.getframerate()
		frames = w.getnframes()
		raw = w.readframes(frames)
	if width == 1:
		values = array.array("h", [(b - 128) << 8 for b in raw])
	elif width == 2:
		values = array.array("h", raw)
	elif width == 3:
		values = array.array(
			"h", [int.from_bytes(raw[i:i + 3], "little", signed=True) >> 8
				for i in range(0, len(raw) - 2, 3)]
		)
	elif width == 4:
		wide = array.array("i", raw)
		values = array.array("h", [v >> 16 for v in wide])
	else:
		raise AudioError("Unsupported sample width %d in %s" % (width, path))
	if sys.byteorder != "little":
		values.byteswap()
	if channels > 1:
		mono = array.array("h", bytes(2 * (len(values) // channels)))
		n = channels
		for i in range(len(mono)):
			base = i * n
			mono[i] = int(sum(values[base:base + n]) / n)
		values = mono
	return values, rate


def _floats_to_int16(samples):
	out = array.array("h", bytes(2 * len(samples)))
	for i, s in enumerate(samples):
		v = int(round(s * 32767.0))
		if v > 32767:
			v = 32767
		elif v < -32768:
			v = -32768
		out[i] = v
	if sys.byteorder != "little":
		out.byteswap()
	return out


# ---------------------------------------------------------------------------
# Engine
# ---------------------------------------------------------------------------

class _Engine(object):
	def __init__(self):
		self.lock = threading.RLock()
		self.al = None
		self.device = None
		self.context = None
		self.ready = False
		self.hrtf_status = "not initialised"
		self.hrtf_specifier = ""
		self.renderer = ""
		self.max_sources = DEFAULT_MAX_SOURCES
		self._sources = []
		self._free = []
		self._buffers = []
		self._owner = {}
		self._listener = None
		self._gain = 1.0

	def _check(self, where):
		if self.al is None:
			return
		err = self.al.alGetError()
		if err != AL_NO_ERROR:
			raise AudioError("OpenAL error 0x%04x in %s" % (err, where))

	# -- lifecycle ---------------------------------------------------------
	def init(self, max_sources=DEFAULT_MAX_SOURCES, hrtf=True):
		with self.lock:
			if self.ready:
				return
			_prepare_config()
			al = _load_library()
			device = al.alcOpenDevice(None)
			if not device:
				raise AudioUnavailable("No audio output device could be opened.")
			attrs = None
			if al.alcIsExtensionPresent(device, b"ALC_SOFT_HRTF"):
				# Always pass the attribute, so hrtf=False really means off
				# even when the user's own alsoft.ini turns it on.
				attrs = (ctypes.c_int * 3)(
					ALC_HRTF_SOFT, ALC_TRUE if hrtf else 0, 0
				)
			context = al.alcCreateContext(device, attrs)
			if not context:
				al.alcCloseDevice(device)
				raise AudioUnavailable("Could not create an OpenAL context.")
			if not al.alcMakeContextCurrent(context):
				al.alcDestroyContext(context)
				al.alcCloseDevice(device)
				raise AudioUnavailable("Could not activate the OpenAL context.")
			self.al = al
			self.device = device
			self.context = context
			self.max_sources = int(max_sources)
			# Ready before the helper calls below, which go through _require().
			self.ready = True
			self._describe()
			self._make_sources(self.max_sources)
			self._apply_distance_model(1.0, 1.0, 100.0)
			listener._push()
			atexit.register(self.shutdown)

	def _describe(self):
		al = self.al
		def text(value):
			return value.decode("utf-8", "replace") if value else ""
		self.renderer = text(al.alGetString(AL_RENDERER))
		status = ctypes.c_int(0)
		al.alcGetIntegerv(self.device, ALC_HRTF_STATUS_SOFT, 1, ctypes.byref(status))
		if status.value in _HRTF_ON:
			self.hrtf_status = "enabled"
			self.hrtf_specifier = text(
				al.alcGetString(self.device, ALC_HRTF_SPECIFIER_SOFT)
			)
		elif status.value == ALC_HRTF_DISABLED:
			self.hrtf_status = "disabled"
		elif status.value == ALC_HRTF_DENIED:
			self.hrtf_status = "denied"
		elif status.value == ALC_HRTF_UNSUPPORTED_FORMAT:
			self.hrtf_status = "unsupported output format"
		else:
			self.hrtf_status = "unknown (%d)" % status.value

	def _make_sources(self, count):
		al = self.al
		buf = (ctypes.c_uint * count)()
		al.alGenSources(count, buf)
		self._check("alGenSources")
		self._sources = [int(buf[i]) for i in range(count)]
		self._free = list(self._sources)

	def shutdown(self):
		with self.lock:
			if not self.ready:
				return
			al = self.al
			for source in self._sources:
				al.alSourceStop(source)
			if self._sources:
				buf = (ctypes.c_uint * len(self._sources))(*self._sources)
				al.alDeleteSources(len(self._sources), buf)
			if self._buffers:
				buf = (ctypes.c_uint * len(self._buffers))(*self._buffers)
				al.alDeleteBuffers(len(self._buffers), buf)
			al.alcMakeContextCurrent(None)
			if self.context:
				al.alcDestroyContext(self.context)
			if self.device:
				al.alcCloseDevice(self.device)
			self.al = None
			self.device = None
			self.context = None
			self._sources = []
			self._free = []
			self._buffers = []
			self._owner = {}
			self.ready = False
			self.hrtf_status = "shut down"

	def _require(self):
		if not self.ready:
			raise AudioError("The positional audio engine is not running. Call init() first.")
		return self.al

	# -- buffers and voices ------------------------------------------------
	def create_buffer(self, samples, rate=DEFAULT_RATE, name=None):
		al = self._require()
		buf = (ctypes.c_uint * 1)()
		al.alGenBuffers(1, buf)
		self._check("alGenBuffers")
		buffer_id = int(buf[0])
		data = samples.tobytes()
		al.alBufferData(buffer_id, AL_FORMAT_MONO16, data, len(data), int(rate))
		self._check("alBufferData")
		self._buffers.append(buffer_id)
		return Sound(self, buffer_id, rate, len(samples), name)

	def take_source(self):
		al = self._require()
		with self.lock:
			if self._free:
				source = self._free.pop()
			else:
				# Nothing free: steal the oldest voice that has finished, or
				# fail loudly rather than silently dropping the sound.
				source = None
				for candidate in self._sources:
					state = ctypes.c_int(0)
					al.alGetSourcei(candidate, AL_SOURCE_STATE, ctypes.byref(state))
					if state.value != AL_PLAYING:
						source = candidate
						break
				if source is None:
					raise AudioError(
						"All %d voices are busy. Raise max_sources or stop voices."
						% self.max_sources
					)
			return source

	def release_source(self, source):
		with self.lock:
			if source not in self._free:
				self._free.append(source)

	def _apply_distance_model(self, rolloff, reference, max_distance):
		al = self._require()
		al.alDistanceModel(AL_INVERSE_DISTANCE_CLAMPED)
		for source in self._sources:
			al.alSourcef(source, AL_ROLLOFF_FACTOR, float(rolloff))
			al.alSourcef(source, AL_REFERENCE_DISTANCE, float(reference))
			al.alSourcef(source, AL_MAX_DISTANCE, float(max_distance))


class Sound(object):
	"""A decoded sound, ready to be played at a position."""

	def __init__(self, engine, buffer_id, rate, frames, name=None):
		self._engine = engine
		self._buffer = buffer_id
		self.rate = rate
		self.frames = frames
		self.name = name or ""
		self._voices = []

	@property
	def duration(self):
		return self.frames / float(self.rate) if self.rate else 0.0

	def play(self, x=0.0, y=0.0, z=0.0, gain=1.0, loop=False, pitch=1.0):
		engine = self._engine
		al = engine._require()
		source = engine.take_source()
		al.alSourcei(source, AL_BUFFER, self._buffer)
		al.alSourcef(source, AL_GAIN, float(gain))
		al.alSourcef(source, AL_PITCH, float(pitch))
		al.alSourcei(source, AL_LOOPING, 1 if loop else 0)
		px, py, pz = to_al_position(x, y, z)
		al.alSource3f(source, AL_POSITION, px, py, pz)
		voice = Voice(engine, source, self, (x, y, z), gain, pitch)
		self._voices.append(voice)
		al.alSourcePlay(source)
		engine._check("alSourcePlay")
		return voice

	def stop_all(self):
		for voice in list(self._voices):
			voice.stop()

	def __repr__(self):
		return "<Sound %s %.2fs>" % (self.name or self._buffer, self.duration)


class Voice(object):
	"""One playing (or looping) instance of a Sound at a position."""

	def __init__(self, engine, source, sound, position=(0.0, 0.0, 0.0), gain=1.0, pitch=1.0):
		self._engine = engine
		self._source = source
		self._sound = sound
		self._position = (float(position[0]), float(position[1]), float(position[2]))
		self._gain_value = float(gain)
		self._pitch_value = float(pitch)
		self._alive = True

	@property
	def playing(self):
		if not self._alive or not self._engine.ready:
			return False
		state = ctypes.c_int(0)
		self._engine.al.alGetSourcei(self._source, AL_SOURCE_STATE, ctypes.byref(state))
		return state.value == AL_PLAYING

	@property
	def gain(self):
		return self._gain_value

	@gain.setter
	def gain(self, value):
		self._gain_value = float(value)
		if self._alive and self._engine.ready:
			self._engine.al.alSourcef(self._source, AL_GAIN, float(value))

	@property
	def pitch(self):
		return self._pitch_value

	@pitch.setter
	def pitch(self, value):
		self._pitch_value = float(value)
		if self._alive and self._engine.ready:
			self._engine.al.alSourcef(self._source, AL_PITCH, float(value))

	def move(self, x=None, y=None, z=None):
		"""Move the voice. Omitted axes keep their current value."""
		if not self._alive or not self._engine.ready:
			return
		cx, cy, cz = self._position
		px, py, pz = to_al_position(
			cx if x is None else x,
			cy if y is None else y,
			cz if z is None else z,
		)
		self._engine.al.alSource3f(self._source, AL_POSITION, px, py, pz)

	def move_by(self, dx=0.0, dy=0.0, dz=0.0):
		cx, cy, cz = self._position
		self.move(cx + dx, cy + dy, cz + dz)

	@property
	def position(self):
		return self._position

	def set_loop(self, loop):
		if self._alive and self._engine.ready:
			self._engine.al.alSourcei(self._source, AL_LOOPING, 1 if loop else 0)

	def stop(self):
		if not self._alive:
			return
		engine = self._engine
		if engine.ready:
			engine.al.alSourceStop(self._source)
			engine.al.alSourcei(self._source, AL_BUFFER, 0)
			engine.release_source(self._source)
		self._alive = False
		if self in self._sound._voices:
			self._sound._voices.remove(self)

	def __repr__(self):
		return "<Voice %s at %s>" % (self._sound, self._position)


class Listener(object):
	"""Where the player is and which way they face."""

	def __init__(self):
		self._x = 0.0
		self._y = 0.0
		self._z = 0.0
		self._yaw = 0.0
		self._pitch = 0.0
		self._gain = 1.0

	@property
	def position(self):
		return (self._x, self._y, self._z)

	@property
	def yaw(self):
		return self._yaw

	@property
	def pitch(self):
		return self._pitch

	def set_pose(self, x=None, y=None, z=None, yaw=None, pitch=None):
		if x is not None:
			self._x = float(x)
		if y is not None:
			self._y = float(y)
		if z is not None:
			self._z = float(z)
		if yaw is not None:
			self._yaw = float(yaw) % 360.0
		if pitch is not None:
			self._pitch = max(-89.0, min(89.0, float(pitch)))
		self._push()

	def move_by(self, dx=0.0, dy=0.0, dz=0.0):
		self.set_pose(self._x + dx, self._y + dy, self._z + dz)

	def turn(self, dyaw=0.0, dpitch=0.0):
		self.set_pose(yaw=self._yaw + dyaw, pitch=self._pitch + dpitch)

	@property
	def master_gain(self):
		return self._gain

	@master_gain.setter
	def master_gain(self, value):
		self._gain = float(value)
		self._push()

	def _push(self):
		engine = _engine
		if not engine.ready:
			return
		al = engine.al
		px, py, pz = to_al_position(self._x, self._y, self._z)
		al.alListener3f(AL_POSITION, px, py, pz)
		vec = (ctypes.c_float * 6)(*orientation_vectors(self._yaw, self._pitch))
		al.alListenerfv(AL_ORIENTATION, vec)
		al.alListenerf(AL_GAIN, self._gain)

	def reset(self):
		self._x = self._y = self._z = 0.0
		self._yaw = self._pitch = 0.0
		self._gain = 1.0
		self._push()


# ---------------------------------------------------------------------------
# Module level API
# ---------------------------------------------------------------------------

_engine = _Engine()
listener = Listener()


def init(max_sources=DEFAULT_MAX_SOURCES, hrtf=True):
	"""Start the engine. Safe to call more than once."""
	_engine.init(max_sources=max_sources, hrtf=hrtf)


def shutdown():
	"""Stop everything and release the audio device."""
	_engine.shutdown()


def is_ready():
	return _engine.ready


def make_current():
	"""Bind the OpenAL context to the calling thread.

	OpenAL contexts are current per thread. The thread that called init() is
	already bound; any other thread that plays, moves or stops a sound must
	call this once first, or its calls go nowhere.
	"""
	if not _engine.ready:
		raise AudioError("The positional audio engine is not running.")
	if not _engine.al.alcMakeContextCurrent(_engine.context):
		raise AudioError("Could not bind the OpenAL context to this thread.")


def load(path, name=None):
	"""Load a PCM wav file as a mono positional sound."""
	samples, rate = _decode_wav(path)
	return _engine.create_buffer(samples, rate, name or os.path.basename(path))


def from_samples(samples, rate=DEFAULT_RATE, name=None):
	"""Build a sound from an iterable of floats in -1.0..1.0 (mono)."""
	return _engine.create_buffer(_floats_to_int16(list(samples)), rate, name)


def set_distance_model(rolloff=1.0, reference_distance=1.0, max_distance=100.0):
	"""Tune how fast sounds fade with distance (inverse distance clamped)."""
	_engine._apply_distance_model(rolloff, reference_distance, max_distance)


def stats():
	"""Diagnostics, shown by the add-on's self-test."""
	return {
		"ready": _engine.ready,
		"renderer": _engine.renderer,
		"hrtf": _engine.hrtf_status,
		"hrtf_specifier": _engine.hrtf_specifier,
		"voices": _engine.max_sources,
		"free_voices": len(_engine._free),
	}
