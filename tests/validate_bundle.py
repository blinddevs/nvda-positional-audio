# -*- coding: utf-8 -*-
# SPDX-License-Identifier: MIT
# Build or test code. See LICENSE-MIT.
"""Validate an .nvda-addon with NVDA's own code, not with a guess.

NVDA opens a bundle with `addonHandler.AddonBundle(path)`, which is what
produces the "missing file or invalid file format" dialog when it raises.
This script imports the real `addonHandler` package from the NVDA source tree
for a given release, stubs only the Windows and NVDA-core modules underneath
it, and runs the real bundle and manifest validation on a built artifact.

    python3 tests/validate_bundle.py dist/positionalAudio-0.1.0.nvda-addon
    python3 tests/validate_bundle.py <bundle> --ref release-2026.3.2

Needs network access the first time to fetch the NVDA source files.
Exits non-zero if NVDA's own code rejects the bundle.
"""

import argparse
import enum
import os
import sys
import types
import urllib.request
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HERE, ".nvda_src")
RAW = "https://raw.githubusercontent.com/nvaccess/nvda/%s/source/%s"

NVDA_FILES = [
	"addonHandler/__init__.py",
	"addonHandler/packaging.py",
	"addonHandler/addonVersionCheck.py",
	"addonAPIVersion.py",
	"buildVersion.py",
]


def fetch(ref):
	root = os.path.join(CACHE, ref)
	for name in NVDA_FILES:
		path = os.path.join(root, name)
		if os.path.isfile(path):
			continue
		os.makedirs(os.path.dirname(path), exist_ok=True)
		with urllib.request.urlopen(RAW % (ref, name), timeout=30) as response:
			with open(path, "wb") as out:
				out.write(response.read())
	return root


class _Log(object):
	def __init__(self):
		self.records = []

	def _record(self, level, *args, **kwargs):
		self.records.append((level, " ".join(str(a) for a in args)))

	def info(self, *a, **k):
		self._record("info", *a)

	def warning(self, *a, **k):
		self._record("warning", *a)

	def error(self, *a, **k):
		self._record("error", *a)

	def exception(self, *a, **k):
		self._record("exception", *a)

	def debug(self, *a, **k):
		pass

	def debugWarning(self, *a, **k):
		pass


LOG = _Log()


def module(name, **attrs):
	m = types.ModuleType(name)
	for key, value in attrs.items():
		setattr(m, key, value)
	sys.modules[name] = m
	return m


def permissive_module(name, **attrs):
	"""A stub that invents a do-nothing class for any attribute NVDA asks for.

	Only used for NVDA surfaces this validation never exercises, such as the
	add-on store models.
	"""

	def _getattr(attribute):
		created = type(attribute, (), {"__init__": lambda self, *a, **k: None})
		setattr(sys.modules[name], attribute, created)
		return created

	m = module(name, **attrs)
	m.__getattr__ = _getattr
	return m


def stub_nvda_core():
	"""Everything the real addonHandler imports that lives below it."""
	module("logHandler", log=LOG)

	config = module("config")
	config.conf = {}
	registry = module("config.registry", ADDON_BUNDLE_EXTENSION="nvda-addon")
	sys.modules["config"].registry = registry

	module("languageHandler", getLanguage=lambda: "en")
	module("utils")
	module("utils.security", isRunningOnSecureDesktop=lambda: False)
	class _MovedSymbol(object):
		def __init__(self, *args, **kwargs):
			pass

	def handleDeprecations(*args, **kwargs):
		# NVDA's deprecation wrapper; here it just returns a module __getattr__.
		def getattr_(name):
			raise AttributeError(name)

		return getattr_

	module("utils._deprecate", handleDeprecations=handleDeprecations, MovedSymbol=_MovedSymbol)

	class CaseInsensitiveSet(set):
		def __init__(self, iterable=()):
			super().__init__(str(item).lower() for item in iterable)

	module("utils.caseInsensitiveCollections", CaseInsensitiveSet=CaseInsensitiveSet)
	module("utils.tempFile", _createEmptyTempFileForDeletingFile=lambda: None)
	module("globalVars", appArgs=[], isSecureDesktop=False, isDesktopLocked=False)
	module("winBindings")
	module("winBindings.kernel32", GetOEMCP=lambda: 65001)

	class WritePaths(object):
		addonsDir = os.path.join(os.path.expanduser("~"), "nvda-addons")
		addonsPendingInstallDir = addonsDir

	module("NVDAState", WritePaths=WritePaths)

	class AddonStateCategory(enum.Enum):
		INCOMPATIBLE_DISABLED = "incompatibleDisabled"
		DISABLED = "disabled"
		PENDING_REMOVE = "pendingRemove"
		PENDING_INSTALL = "pendingInstall"

	module("addonStore")
	module("addonStore.models")
	permissive_module(
		"addonStore.models.status",
		AddonStateCategory=AddonStateCategory,
		SupportsAddonState=type("SupportsAddonState", (), {}),
	)

	class MajorMinorPatch(tuple):
		def __new__(cls, *parts):
			return super().__new__(cls, parts)

	permissive_module(
		"addonStore.models.version",
		MajorMinorPatch=MajorMinorPatch,
		SupportsVersionCheck=type("SupportsVersionCheck", (), {}),
	)

	class _Action(object):
		def __init__(self, *a, **k):
			pass

	permissive_module(
		"extensionPoints",
		Action=_Action,
		ActionHandler=_Action,
		Filter=_Action,
		AccumulatingDictAction=_Action,
	)


def load_real_addon_handler(src_root):
	sys.path.insert(0, src_root)
	import addonHandler  # noqa: F401

	return addonHandler


def describe(bundle_path, addonHandler):
	print("bundle: %s" % bundle_path)
	with zipfile.ZipFile(bundle_path) as archive:
		names = archive.namelist()
		print("entries: %d" % len(names))
		top = sorted({name.split("/")[0] for name in names})
		print("top level: %s" % ", ".join(top))
		if "manifest.ini" not in names:
			print("FAIL: manifest.ini is not at the archive root")
			return 1
		print("manifest.ini at root: yes")
		print()
		print("manifest.ini as NVDA will read it:")
		for line in archive.read("manifest.ini").decode("utf-8").splitlines():
			print("    %s" % line)
	print()

	# Build the manifest directly first, so a failure can show why.
	with zipfile.ZipFile(bundle_path) as archive:
		manifest = addonHandler.AddonManifest(archive.open("manifest.ini"))
	if manifest.errors is not None:
		print("NVDA's manifest validation said:")
		print("    %r" % (manifest.errors,))
		print()

	bundle = addonHandler.AddonBundle(bundle_path)
	manifest = bundle.manifest
	print("NVDA parsed the bundle:")
	for key in (
		"name", "summary", "version", "author", "url",
		"minimumNVDAVersion", "lastTestedNVDAVersion", "description",
	):
		print("    %-22s %r" % (key, manifest.get(key)))
	print("    %-22s %r" % ("manifest.errors", manifest.errors))
	if manifest.errors:
		print("FAIL: NVDA reports manifest errors")
		return 1
	# Compatibility, using NVDA's own constants: an add-on is usable when its
	# minimum is at or below the running version and its last tested version
	# is not older than the oldest version still supported.
	import addonAPIVersion

	minimum = manifest["minimumNVDAVersion"]
	last = manifest["lastTestedNVDAVersion"]
	compatible = minimum <= addonAPIVersion.CURRENT and last >= addonAPIVersion.BACK_COMPAT_TO
	print("    %-22s %r" % ("NVDA CURRENT", addonAPIVersion.CURRENT))
	print("    %-22s %r" % ("NVDA BACK_COMPAT_TO", addonAPIVersion.BACK_COMPAT_TO))
	print("    %-22s %r" % ("compatible with this NVDA", compatible))
	print()
	if not compatible:
		print("FAIL: NVDA would refuse to enable this add-on")
		return 1
	print("NVDA accepts the bundle.")
	return 0


def main():
	parser = argparse.ArgumentParser()
	parser.add_argument("bundle")
	parser.add_argument("--ref", default="release-2026.3.2")
	args = parser.parse_args()

	src = fetch(args.ref)
	stub_nvda_core()
	try:
		addonHandler = load_real_addon_handler(src)
	except Exception as error:
		print("could not import NVDA's addonHandler: %r" % (error,))
		raise
	print("NVDA source: %s" % args.ref)
	print("addonHandler: %s" % addonHandler.__file__)
	print()
	code = describe(args.bundle, addonHandler)
	problems = [r for r in LOG.records if r[0] in ("warning", "error", "exception")]
	if problems:
		print()
		print("NVDA logged:")
		for level, text in problems:
			print("    %s: %s" % (level, text))
	return code


if __name__ == "__main__":
	sys.exit(main())
