# positionalExample

The smallest add-on that uses the positional audio engine. One Python file,
no audio assets, about 130 lines with comments.

`NVDA+alt+e` circles a tone around your head for six seconds; press it again
to stop.

What it shows, in the order a real add-on needs it:

1. importing the engine without breaking when it is not installed;
2. checking that it started, and starting it if it did not;
3. loading a sound once and playing it at a position;
4. moving it from a background thread, which needs `make_current()`;
5. stopping it and releasing the voice.

Build the package with:

```
python3 examples/build_example.py
```

which writes `dist/positionalExample-0.1.0.nvda-addon`.
