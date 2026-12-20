# Settings

The setup form asks for the host, the port, the width, the height, and the segment. The other keys are options on the instance.

| Key | Default | Effect |
| --- | --- | --- |
| `host` |  | Hostname or IPv4 address. No port, no path |
| `port` | 4048 | UDP port |
| `width`, `height` | 64 | Pixels the cover is stretched to. 1 to 1024 |
| `segment` | 0 | WLED segment used when live mode cannot be set. 0 to 255 |
| `output_enabled` | on | DDP stops while this is off. The player stays grouped |
| `brightness` | 255 | Scale applied after gamma. 0 to 255 |
| `gamma` | 0.5 | Steps of 0.1, from 0 to 3. See below |
| `refresh_seconds` | 5 | How often the current frame is sent again. 1 to 60 |
| `server_url` | `ws://127.0.0.1:8927/sendspin` | This server's Sendspin listener |

Width, height, and port are number fields. A value outside the limits above is rejected when it is saved. Brightness, gamma, and refresh stay on sliders.

`output_enabled`, `brightness`, `gamma`, and `refresh_seconds` apply immediately. A change of host, port, size, segment, server URL, or name reloads the instance.

Gamma raises each channel to the power of `1/gamma`. At 0.5 that power is 2. At 1 the pixels are unchanged. A value of 0 or below is treated as 0.5.

Two instances may share a host only when the port or the segment differs. The same host, port, and segment is rejected.

The host is resolved as IPv4. An IPv6 address is rejected.

The default Sendspin URL reaches the listener when the stream server binds to every interface. When it binds to one address, set the URL to that address on port 8927.

The client identity is written under the server cache at `ddp_artwork/<instance id>/`. Deleting that directory makes the next connection a new player.
