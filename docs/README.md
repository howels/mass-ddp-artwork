# Use

Each instance drives one DDP matrix. Music Assistant lists it as a display player. Group that player with the speaker whose cover it should show. The player stays quiet until that group is playing.

The client asks Sendspin for a square JPEG, at most 512 pixels on a side. Sendspin scales the cover to fit and pads the rest black. The plugin stretches that square to the panel width and height, applies gamma, then brightness, and sends the pixels as DDP.

DDP goes to the panel host on the configured UDP port. The default port is 4048. The host is the address that receives those datagrams. A web UI on a different address does not.

While the packets continue, the controller shows them instead of its own effect. Turn `Send to the panel` off to stop DDP and leave the player in the group. Use that when another source owns the matrix.

A controller that accepts the WLED JSON API is also asked to hold the picture. The first frame posts `{"on": true, "bri": 255, "live": true}` to `http://<host>/json/state`, and that request is repeated at most once a minute. The post is made after the DDP packets. An empty image, or unloading the instance, posts `{"live": false}` only after a hold was accepted. The controller then returns to the effect it had before. The plugin does not restore a saved preset. A matrix that does not answer that URL still receives the DDP packets. The segment setting is used only for the WLED fallback, and only when live mode was refused.

The artwork role does not require pairing. The client allows unpaired access so this server can activate it.

Each instance listens on its own loopback port. The server connects to that port. Two instances do not share a port.
