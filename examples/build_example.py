# -*- coding: utf-8 -*-
# SPDX-License-Identifier: MIT
# Build or test code. See LICENSE-MIT.
"""Build the example add-on into dist/.

    python3 examples/build_example.py

Reuses the same manifest and layout checks as the main add-on.
"""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

import build_addon

ADDON = os.path.join(HERE, "positionalExample")


if __name__ == "__main__":
	try:
		build_addon.build(
			addon_dir=ADDON,
			dist=os.path.join(ROOT, "dist"),
			prefix="positionalExample",
		)
	except build_addon.BuildError as error:
		print("build refused: %s" % error)
		sys.exit(1)
	sys.exit(0)
