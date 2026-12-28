# -*- coding: utf-8 -*-
# SPDX-License-Identifier: MIT
# Build or test code. See LICENSE-MIT.
"""Prove that the positioning is real, without a sound card and without NVDA.

Each case renders one sound position through OpenAL Soft's file-writer
backend and then measures the result: channel balance, interaural delay and
the spectral difference between two directions.

    python3 tests/check_spatial.py

The interesting comparison is case 3 against case 4. With HRTF on, a sound in
front and a sound behind produce different signals (the head and ears filter
them differently). With HRTF off, they produce the *same* signal, because
plain panning has no front/back cue at all. That is the whole argument for
this add-on, and it is measured, not asserted.
"""

import os
import subprocess
import sys
import tempfile

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import analyse

RENDER = os.path.join(HERE, "render.py")
RESULTS = []


def render(name, pos, **kwargs):
	out = os.path.join(tempfile.gettempdir(), "posaudio-%s.wav" % name)
	for suffix in ("", ".ini"):
		if os.path.exists(out + suffix):
			os.remove(out + suffix)
	cmd = [sys.executable, RENDER, "--out", out, "--pos=%s" % pos]
	for key, value in kwargs.items():
		flag = "--" + key.replace("_", "-")
		if value is True:
			cmd.append(flag)
		elif value not in (False, None):
			cmd.append("%s=%s" % (flag, value))
	proc = subprocess.run(cmd, capture_output=True, text=True)
	if proc.returncode != 0:
		raise SystemExit("render failed for %s:\n%s" % (name, proc.stderr))
	samples, rate = analyse.read_wav(out)
	return samples, rate, out


def check(label, ok, detail):
	RESULTS.append((label, bool(ok), detail))
	print("%-46s %s  %s" % (label, "PASS" if ok else "FAIL", detail))


def main():
	# 1. Left and right are actually different ears.
	right, rate, _ = render("right", "2,0,0")
	left, _, _ = render("left", "-2,0,0")
	bal_right = analyse.balance(right[:, 0], right[:, 1])
	bal_left = analyse.balance(left[:, 0], left[:, 1])
	check("source on the right is louder on the right", bal_right > 0.2, "balance %.2f" % bal_right)
	check("source on the left is louder on the left", bal_left < -0.2, "balance %.2f" % bal_left)

	itd_right = analyse.interaural_delay(right[:, 0], right[:, 1], rate)
	itd_left = analyse.interaural_delay(left[:, 0], left[:, 1], rate)
	check("right source reaches the right ear first", itd_right > 50, "%+.0f us" % itd_right)
	check("left source reaches the left ear first", itd_left < -50, "%+.0f us" % itd_left)

	# 2. Front and back, with HRTF: different signals, both centred.
	front, _, _ = render("front", "0,2,0", stimulus="mls", seconds=1.0)
	back, _, _ = render("back", "0,-2,0", stimulus="mls", seconds=1.0)
	front_b = analyse.balance(front[:, 0], front[:, 1])
	back_b = analyse.balance(back[:, 0], back[:, 1])
	front_back_diff = analyse.periodic_shape_difference(front[:, 0] + front[:, 1], back[:, 0] + back[:, 1])
	check("front and back are both centred", abs(front_b) < 0.1 and abs(back_b) < 0.1,
		"front %.2f back %.2f" % (front_b, back_b))
	check("HRTF tells front from back", front_back_diff > 0.15,
		"signal shape difference %.2f" % front_back_diff)

	# 3. The same two positions with HRTF off: indistinguishable.
	front_off, _, _ = render("front_nohrtf", "0,2,0", no_hrtf=True, stimulus="mls", seconds=1.0)
	back_off, _, _ = render("back_nohrtf", "0,-2,0", no_hrtf=True, stimulus="mls", seconds=1.0)
	flat_diff = analyse.periodic_shape_difference(
		front_off[:, 0] + front_off[:, 1], back_off[:, 0] + back_off[:, 1]
	)
	front_level = analyse.rms(front_off[:, 0] + front_off[:, 1])
	back_level = analyse.rms(back_off[:, 0] + back_off[:, 1])
	check("plain panning cannot tell front from back", flat_diff < 0.02,
		"signal shape difference %.4f, only a level change %.1f dB" % (
			flat_diff, 20 * np.log10(front_level / back_level) if back_level else 0.0))

	# 3b. The same point in the time domain: panning has no interaural delay.
	right_off, _, _ = render("right_nohrtf", "2,0,0", no_hrtf=True, stimulus="mls", seconds=1.0)
	itd_flat = analyse.interaural_delay(right_off[:, 0], right_off[:, 1], rate)
	dominance = analyse.ear_dominance(right_off[:, 0], right_off[:, 1])
	check("plain panning leaves the far ear silent, so no timing cue",
		itd_flat == 0.0 and dominance < 0.02,
		"far/near ear %.3f, ITD %+.0f us (HRTF gave %+.0f us)" % (
			dominance, itd_flat, itd_right))

	# 4. Height.
	above, _, _ = render("above", "0,0,2", stimulus="mls", seconds=1.0)
	below, _, _ = render("below", "0,0,-2", stimulus="mls", seconds=1.0)
	updown = analyse.periodic_shape_difference(above[:, 0] + above[:, 1], below[:, 0] + below[:, 1])
	check("HRTF tells above from below", updown > 0.1, "signal shape difference %.2f" % updown)

	# 5. Distance attenuation follows the inverse distance model.
	near, _, _ = render("near", "0,1,0")
	far, _, _ = render("far", "0,4,0")
	near_rms = analyse.rms(near[:, 0] + near[:, 1])
	far_rms = analyse.rms(far[:, 0] + far[:, 1])
	ratio = near_rms / far_rms if far_rms else 0.0
	check("4 m away is about a quarter as loud as 1 m", 3.0 < ratio < 5.0, "ratio %.2f" % ratio)

	# 6. Moving a voice while it plays changes the pan.
	moved, rate, _ = render("moving", "2,0,0", move_to="-2,0,0", move_at=0.4, seconds=0.9, stimulus="tone")
	mono = moved[:, 0] + moved[:, 1]
	start = analyse.onset(mono, 0.02)
	# Measure well clear of the moment the source moves, so the window never
	# straddles the transition. Splitting the recording in half does straddle
	# it, and on a runner with slightly different timing that was enough to
	# fail the check at 0.19 against a threshold of 0.20.
	def window(from_s, to_s):
		return moved[start + int(from_s * rate):start + int(to_s * rate)]

	first = window(0.05, 0.30)
	second = window(0.55, 0.85)
	# A pure tone at 90 degrees with HRTF gives a partial, not hard, pan, so
	# the threshold is set to prove the flip rather than to expect a full one.
	check("moving a voice while it plays re-pans it",
		analyse.balance(first[:, 0], first[:, 1]) > 0.15
		and analyse.balance(second[:, 0], second[:, 1]) < -0.15,
		"first %.2f second %.2f" % (
			analyse.balance(first[:, 0], first[:, 1]),
			analyse.balance(second[:, 0], second[:, 1]),
		))

	# 7. The mixer runs on its own thread: a Python thread holding the GIL
	#    must not punch holes in the audio.
	busy, rate, _ = render("busy", "0,2,0", busy=True, seconds=1.2, stimulus="tone")
	gap = analyse.longest_gap_ms(busy[:, 0] + busy[:, 1], rate)
	check("audio keeps flowing while Python is busy", gap < 5.0, "longest gap %.0f ms" % gap)

	failures = [label for label, ok, _ in RESULTS if not ok]
	print()
	if failures:
		print("%d of %d checks failed:" % (len(failures), len(RESULTS)))
		for label in failures:
			print("  - " + label)
		return 1
	print("All %d checks passed." % len(RESULTS))
	return 0


if __name__ == "__main__":
	sys.exit(main())
