# -*- coding: utf-8 -*-
# SPDX-License-Identifier: MIT
# Build or test code. See LICENSE-MIT.
"""Zip addon/ into an installable .nvda-addon, and refuse to ship a bad one.

    python3 build_addon.py

An NVDA add-on package is a plain zip with manifest.ini at the root, so the
contents of addon/ go in, not the folder itself.

The checks here exist because of a real failure: a manifest description that
contained commas was parsed by NVDA's ConfigObj-based manifest reader as a
list of strings, the manifest validator rejected it, and NVDA refused the
whole package with "missing file or invalid file format". Commas are legal in
a value only when the value is quoted, so this refuses to build unless every
manifest value really is a string.

The licence goes into the package too: LICENSE from the repository root is
written to doc/en/LICENSE.txt inside the zip, so a user who installs the
add-on has the terms without going back to the repository. One copy is kept,
in LICENSE, and the build carries it in.

For the deeper check, `python3 tests/validate_bundle.py <bundle>` runs NVDA's
own AddonBundle and AddonManifest validation on the built file.
"""

import os
import re
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ADDON = os.path.join(HERE, "addon")
LICENCE = os.path.join(HERE, "LICENSE")
PACKAGE_LICENCE = "doc/en/LICENSE.txt"
DIST = os.path.join(HERE, "dist")
SKIP_DIRS = {"__pycache__", ".mypy_cache"}
SKIP_SUFFIX = (".pyc", ".pyo")
REQUIRED_KEYS = ("name", "summary", "description", "version", "author")
ALLOWED_TOP_LEVEL = {"manifest.ini", "doc", "globalPlugins", "lib"}


class BuildError(Exception):
	pass


def read_manifest(addon_dir=ADDON):
	path = os.path.join(addon_dir, "manifest.ini")
	with open(path, "rb") as f:
		raw = f.read()
	if raw.startswith(b"\xef\xbb\xbf"):
		raise BuildError("manifest.ini starts with a byte order mark")
	try:
		text = raw.decode("utf-8")
	except UnicodeDecodeError as error:
		raise BuildError("manifest.ini is not valid UTF-8: %s" % error)
	return text


def check_manifest(text):
	"""Every NVDA manifest value must parse as a single string."""
	values = {}
	for line in text.splitlines():
		if not line.strip() or line.lstrip().startswith("#") or line.lstrip().startswith("["):
			continue
		if "=" not in line:
			continue
		key, value = line.split("=", 1)
		values[key.strip()] = value.strip()
	for key in REQUIRED_KEYS:
		if not values.get(key):
			raise BuildError("manifest.ini is missing a value for %r" % key)
	for key, value in values.items():
		unquoted = not (value.startswith('"') and value.endswith('"'))
		if unquoted and "," in value:
			raise BuildError(
				"manifest value %r contains a comma and is not quoted. NVDA's "
				"ConfigObj reader turns that into a list and rejects the "
				"manifest. Remove the comma or quote the whole value." % key
			)
	version = values.get("version", "")
	if not re.match(r"^\d+(\.\d+){1,3}$", version):
		raise BuildError("manifest version %r is not dotted numeric" % version)
	for key in ("minimumNVDAVersion", "lastTestedNVDAVersion"):
		value = values.get(key)
		if value and not re.match(r"^\d{4}\.\d+\.\d+$", value):
			raise BuildError("%s %r is not a year.major.minor version" % (key, value))
	minimum = values.get("minimumNVDAVersion")
	last = values.get("lastTestedNVDAVersion")
	if minimum and last:
		as_tuple = lambda v: tuple(int(part) for part in v.split("."))
		if as_tuple(minimum) > as_tuple(last):
			raise BuildError("minimumNVDAVersion is greater than lastTestedNVDAVersion")
	return values


def check_layout(files):
	top = {name.split("/")[0] for name in files}
	unexpected = top - ALLOWED_TOP_LEVEL
	if unexpected:
		raise BuildError(
			"unexpected top level entries in the package: %s" % ", ".join(sorted(unexpected))
		)
	if "manifest.ini" not in files:
		raise BuildError("manifest.ini is not at the archive root")
	if any("__pycache__" in name or name.endswith(SKIP_SUFFIX) for name in files):
		raise BuildError("the package contains compiled Python or cache files")


def collect(addon_dir=ADDON):
	"""Relative paths to package, manifest first."""
	manifest = os.path.join(addon_dir, "manifest.ini")
	if not os.path.isfile(manifest):
		raise BuildError("no manifest at %s" % manifest)
	entries = ["manifest.ini"]
	for root, dirs, names in os.walk(addon_dir):
		dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
		for name in sorted(names):
			if name.endswith(SKIP_SUFFIX) or name == "manifest.ini":
				continue
			full = os.path.join(root, name)
			entries.append(os.path.relpath(full, addon_dir).replace(os.sep, "/"))
	return entries


def build(addon_dir=ADDON, dist=DIST, prefix="positionalAudio"):
	if not os.path.isdir(addon_dir):
		raise BuildError("no addon directory at %s" % addon_dir)
	values = check_manifest(read_manifest(addon_dir))
	entries = collect(addon_dir)
	check_layout(set(entries))

	os.makedirs(dist, exist_ok=True)
	target = os.path.join(dist, "%s-%s.nvda-addon" % (prefix, values["version"]))
	if not os.path.isfile(LICENCE):
		raise BuildError("no LICENSE at %s; the package has to carry one" % LICENCE)

	with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
		for relative in entries:
			archive.write(os.path.join(addon_dir, relative.replace("/", os.sep)), relative)
		archive.write(LICENCE, PACKAGE_LICENCE)

	# Read the result back and check it the way NVDA will find it.
	with zipfile.ZipFile(target) as archive:
		names = archive.namelist()
		check_layout(set(names))
		if PACKAGE_LICENCE not in names:
			raise BuildError("%s is missing from the package" % PACKAGE_LICENCE)
		if names[0] != "manifest.ini":
			raise BuildError("manifest.ini is not the first entry")
		if archive.testzip() is not None:
			raise BuildError("the archive is corrupt")
	print("%s (%d files, %.1f MB)" % (target, len(names), os.path.getsize(target) / 1e6))
	print("top level: %s" % ", ".join(sorted({n.split("/")[0] for n in names})))
	return target


if __name__ == "__main__":
	try:
		build()
	except BuildError as error:
		print("build refused: %s" % error)
		sys.exit(1)
	sys.exit(0)
