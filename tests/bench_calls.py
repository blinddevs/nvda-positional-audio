# -*- coding: utf-8 -*-
# SPDX-License-Identifier: MIT
# Build or test code. See LICENSE-MIT.
"""How long the API calls themselves take, which is the part the engine adds
on top of the audio device's own latency.

    python3 tests/bench_calls.py
"""

import importlib.util
import os
import statistics
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ENGINE_PATH = os.path.join(
	os.path.dirname(HERE), "addon", "globalPlugins", "positionalAudio", "engine.py"
)


def main():
	out = os.path.join(tempfile.gettempdir(), "posaudio-bench.wav")
	conf = out + ".ini"
	with open(conf, "w") as f:
		f.write("[general]\nhrtf = true\n[wave]\nfile = %s\n" % out)
	os.environ["ALSOFT_DRIVERS"] = "wave"
	os.environ["ALSOFT_CONF"] = conf

	spec = importlib.util.spec_from_file_location("positional_engine", ENGINE_PATH)
	engine = importlib.util.module_from_spec(spec)
	spec.loader.exec_module(engine)
	engine.init(max_sources=32)
	print(engine.stats())

	sound = engine.from_samples([0.1] * 4410, 44100, "bench")
	voice = sound.play(x=1.0, y=0.0, z=0.0, loop=True)

	def measure(label, func, count=2000):
		samples = []
		for i in range(count):
			start = time.perf_counter()
			func(i)
			samples.append((time.perf_counter() - start) * 1e6)
		samples.sort()
		print(
			"%-26s mean %6.1f us  median %6.1f us  p95 %6.1f us  max %7.1f us"
			% (
				label,
				statistics.mean(samples),
				statistics.median(samples),
				samples[int(count * 0.95)],
				samples[-1],
			)
		)

	measure("voice.move", lambda i: voice.move(x=float(i % 5), y=1.0, z=0.5))
	measure("listener.set_pose", lambda i: engine.listener.set_pose(yaw=float(i % 360)))
	measure("voice.gain", lambda i: setattr(voice, "gain", 0.5 + (i % 3) * 0.1))

	start = time.perf_counter()
	for i in range(200):
		v = sound.play(x=0.5, y=0.5, z=0.0)
		v.stop()
	elapsed = (time.perf_counter() - start) / 200 * 1e6
	print("%-26s mean %6.1f us (play plus stop, 200 voices)" % ("play + stop", elapsed))

	voice.stop()
	engine.shutdown()
	return 0


if __name__ == "__main__":
	sys.exit(main())
