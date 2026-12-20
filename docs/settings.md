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
| `refresh_seconds` | 2 | How often the current frame is sent again. 1 to 60. A WLED panel is refreshed at least every 2.5 seconds |
| `listen_port_first` | 8930 | Advanced. Lowest port this instance may listen on |
| `listen_port_last` | 8950 | Advanced. Highest port this instance may listen on |

Width, height, and port are number fields. A value outside the limits above is rejected when it is saved. Brightness, gamma, and refresh stay on sliders. The listen ports are number fields and sit behind the advanced toggle.

`output_enabled`, `brightness`, `gamma`, and `refresh_seconds` apply immediately. A change of host, port, size, segment, listen range, or name reloads the instance.

Gamma raises each channel to the power of `1/gamma`. At 0.5 that power is 2. At 1 the pixels are unchanged. A value of 0 or below is treated as 0.5.

Two instances may share a host only when the port or the segment differs. The same host, port, and segment is rejected.

The host is resolved as IPv4. An IPv6 address is rejected.

Each instance listens on `127.0.0.1` at the lowest free port in its range. The range is 8930–8950 unless the advanced settings change it. The local Sendspin server dials that port. The server's own listener stays on 8927, and 8928 is left free for another Sendspin client. A saved Sendspin URL from an earlier version is ignored.

The live-mode hold sets the WLED controller brightness to full. The brightness setting scales the pixels before they are sent.

The client identity is written under the server cache at `ddp_artwork/<instance id>/`. Deleting that directory makes the next connection a new player.
