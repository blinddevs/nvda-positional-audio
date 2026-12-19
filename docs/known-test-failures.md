# Known test failures, 19 December 2026

Two tests in this repository fail on a Linux machine with no NVDA installed. Neither test has
been loosened or skipped: they are recorded here with what is known about each, so a green run
is not bought by hiding them.

## test_nvda_load.py::NvdaLoadTests::test_nvda_finds_and_initialises_the_plugin

Fails with `AttributeError: module 'globalPluginHandler' has no attribute 'listPlugins'`.

The test says it uses NVDA's own loader: it calls `globalPluginHandler.listPlugins()` and expects
to find the plugin, the way NVDA would. That module exists, vendored under
`tests/.nvda_src/release-2026.3.2/globalPluginHandler.py`, and it does define `listPlugins`.

What it actually gets is the stand-in from `tests/stubs.py`, which registers a module called
`globalPluginHandler` in `sys.modules` with only a `GlobalPlugin` class in it. Whichever test
module runs first decides which one the other sees, so the test can pass or fail depending on
import order, and in a full run it gets the stub and fails.

This is a defect in the test harness, not in the plugin. The likely fix is to make the stub stand
in only when the real module cannot be imported, or to have this test load the vendored module
from its own path. Not done yet.

## test_plugin.py::PluginTests::test_demo_opens_and_speaks_instructions

Fails on `self.assertTrue(any("drone" in text for text in self.spoken))`.

The demo opens, the frame exists and the timer is running, but nothing captured in `self.spoken`
contains the word "drone". Not established yet whether the demo's wording changed, or whether the
speech stand-in is not capturing what the demo says. Both are worth checking before changing
either the test or the demo, and neither has been changed.
