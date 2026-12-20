# Running

The provider is the `provider` directory. Its manifest domain is `ddp_artwork`. It depends on the Sendspin provider and is not built into the server.

Load it from a checkout by starting Music Assistant in dev mode and passing this repository to `--dev-providers-dir`. The path is the repository root, because `provider/manifest.json` sits at the top level. Dev mode is on when `PYTHONDEVMODE` is `1`, or when a `.venv` directory sits next to the `music_assistant` package.

One instance is one panel.

## Tests

From the repository root, with Pillow installed:

```
python3 -m pytest -q
```

`tests/test_display.py` needs aiohttp. `tests/test_sendspin_player.py` needs a Music Assistant tree whose environment can import `music_assistant.testing`. Run those with that environment's pytest and `-o asyncio_mode=auto`. The Sendspin test boots a server, connects this provider as an artwork client, and checks that one DDP packet leaves the display player.
