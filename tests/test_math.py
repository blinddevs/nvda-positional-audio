# -*- coding: utf-8 -*-
# SPDX-License-Identifier: MIT
# Build or test code. See LICENSE-MIT.
"""Coordinate maths and the demo's game rules, with no audio involved."""

import importlib.util
import math
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ENGINE_PATH = os.path.join(
	os.path.dirname(HERE), "addon", "globalPlugins", "positionalAudio", "engine.py"
)


def load(name, path):
	spec = importlib.util.spec_from_file_location(name, path)
	module = importlib.util.module_from_spec(spec)
	spec.loader.exec_module(module)
	return module


engine = load("positional_engine", ENGINE_PATH)


class ConversionTests(unittest.TestCase):
	def test_engine_space_to_openal_space(self):
		# Engine x is right, OpenAL x is right.
		self.assertEqual(engine.to_al_position(1.0, 0.0, 0.0), (1.0, 0.0, 0.0))
		# Engine y is forward, OpenAL forward is -Z.
		self.assertEqual(engine.to_al_position(0.0, 1.0, 0.0), (0.0, 0.0, -1.0))
		# Engine z is up, OpenAL Y is up.
		self.assertEqual(engine.to_al_position(0.0, 0.0, 1.0), (0.0, 1.0, 0.0))

	def test_orientation_at_rest_faces_openal_forward(self):
		fx, fy, fz, ux, uy, uz = engine.orientation_vectors(0.0, 0.0)
		self.assertAlmostEqual(fx, 0.0)
		self.assertAlmostEqual(fy, 0.0)
		self.assertAlmostEqual(fz, -1.0)
		self.assertAlmostEqual(ux, 0.0)
		self.assertAlmostEqual(uy, 1.0)
		self.assertAlmostEqual(uz, 0.0)

	def test_yaw_90_faces_right(self):
		fx, fy, fz, _, _, _ = engine.orientation_vectors(90.0, 0.0)
		self.assertAlmostEqual(fx, 1.0)
		self.assertAlmostEqual(fz, 0.0)

	def test_pitch_90_faces_up(self):
		fx, fy, fz, _, _, _ = engine.orientation_vectors(0.0, 90.0)
		self.assertAlmostEqual(fy, 1.0)
		self.assertAlmostEqual(fz, 0.0)

	def test_orientation_vectors_are_unit_length(self):
		for yaw in (0.0, 37.0, 180.0, 271.5):
			for pitch in (-60.0, 0.0, 45.0):
				fx, fy, fz, ux, uy, uz = engine.orientation_vectors(yaw, pitch)
				self.assertAlmostEqual(math.sqrt(fx * fx + fy * fy + fz * fz), 1.0)
				self.assertAlmostEqual(math.sqrt(ux * ux + uy * uy + uz * uz), 1.0)
				# Forward and up stay perpendicular.
				self.assertAlmostEqual(fx * ux + fy * uy + fz * uz, 0.0)


class DemoRuleTests(unittest.TestCase):
	"""The demo must be unwinnable with panning alone, and winnable with the
	full engine. These tests encode exactly that difference."""

	@classmethod
	def setUpClass(cls):
		sys.path.insert(0, HERE)
		import stubs

		stubs.install()
		sys.path.insert(0, os.path.join(os.path.dirname(HERE), "addon", "globalPlugins"))
		import positionalAudio.demo as demo

		cls.demo = demo

	def test_angle_straight_ahead(self):
		self.assertAlmostEqual(self.demo.angle_between(0, 0, 0, 0), 0.0)

	def test_angle_behind(self):
		self.assertAlmostEqual(self.demo.angle_between(0, 0, 180, 0), 180.0)

	def test_angle_ignores_distance_and_sign_wrap(self):
		self.assertAlmostEqual(self.demo.angle_between(350, 0, 10, 0), 20.0)
		self.assertAlmostEqual(self.demo.angle_between(-10, 0, 10, 0), 20.0)

	def test_offset_matches_engine_convention(self):
		x, y, z = self.demo.offset(0, 0, 2.0)
		self.assertAlmostEqual(y, 2.0)
		x, y, z = self.demo.offset(90, 0, 2.0)
		self.assertAlmostEqual(x, 2.0)
		x, y, z = self.demo.offset(0, 90, 2.0)
		self.assertAlmostEqual(z, 2.0)

	def _lockable_with_yaw_only(self, elevation):
		"""A player who can only turn left and right, never aim up or down."""
		return self.demo.angle_between(0.0, 0.0, 0.0, elevation) <= self.demo.LOCK_ANGLE

	def _lockable_with_yaw_and_pitch(self, elevation):
		return self.demo.angle_between(0.0, elevation, 0.0, elevation) <= self.demo.LOCK_ANGLE

	def test_yaw_only_player_cannot_lock_an_elevated_target(self):
		for elevation in (25.0, -25.0, 40.0):
			self.assertFalse(self._lockable_with_yaw_only(elevation))
			self.assertTrue(self._lockable_with_yaw_and_pitch(elevation))

	def test_target_stays_in_range(self):
		import random

		target = self.demo.Target(random.Random(7))
		for _ in range(2000):
			target.advance(0.04)
			self.assertLessEqual(abs(target.elevation), 45.0)
			self.assertGreaterEqual(target.azimuth, 0.0)
			self.assertLess(target.azimuth, 360.0)


if __name__ == "__main__":
	unittest.main(verbosity=2)
