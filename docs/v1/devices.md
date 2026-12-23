---
description: >-
  Pair a phone or another computer with Archeus V1, understand what it may do, and revoke it.
---

# Archeus V1: phones and other computers

A paired device uses the Archeus app in its web browser. The work still happens on the computer
running Core.

## Read this before you open Core to the network

Core only listens on `127.0.0.1`, its own computer. It does not open a port on your network.
To reach it from another device you set up an HTTPS tunnel or reverse proxy yourself (for
example Tailscale Serve), and tell Core the name people use to reach it.

- A paired device can tell Archeus to work on your computer, and by default can approve what
  it asks to do. Pair only devices you control.
- Prefer a private tunnel that only your own devices can reach over a public address.
- A pairing link is a key. Anyone who opens it first, within two minutes, gets the access it
  carries. Do not send it through a shared chat or show it on a shared screen.
- If a device is lost, [revoke it](#revoke-a-device) at once.

## Start Core for other devices

```
archeus core --remote-host pc.example.com
```

Replace `pc.example.com` with your tunnel's name. It must be a DNS name with a dot, optionally
followed by `:port`. An IP address or `https://` is refused. You can repeat `--remote-host`;
the pairing link uses the first one. Point the tunnel at `http://127.0.0.1:7337`, over HTTPS on
the outside, keeping the name in the `Host` header.

The option is not remembered. To close remote access, stop Core, start it without
`--remote-host`, and turn off the tunnel.

## Pair a device

On the computer running Core:

```
archeus pair --name "Phone" --host-label "My phone"
```

It prints a code, the access it gives (`scopes`), and a link. Open the link on the new device.
On **Pair this client with Archeus** you can give a name and a PIN, then press **Pair**. A name
given with `--name` is used instead of one typed on the device.

The code works **once**, for **two minutes**. After too many wrong codes, pairing is locked for
a minute.

You can also start from the app: **Control**, **Clients**, **Start pairing**, which shows a QR
code when a remote host is set. In the terminal app press `4`, `Tab` to **Clients**, then `P`; it shows the link but no QR
code. Pairing can only be started on the computer running Core.

Without `--remote-host` there is no link, only the code, and another device cannot reach Core.

A pairing lasts 180 days. After that, pair again.

## What a device may do

| Scope | What it allows |
|---|---|
| `observe` | See everything Archeus shows. Always included. |
| `control` | Send messages to Archeus; create, start, pause, resume and stop work; emergency stop and re-arm. |
| `approve` | Approve or reject what Archeus asks; review results. |

A paired device gets all three unless you choose fewer:

```
archeus pair --scopes observe
```

No paired device can create projects, add accounts, pair other devices or revoke devices.

## The PIN

The PIN (6 to 12 digits) is chosen on the new device when pairing, and is optional. It is a
second proof for the riskiest actions from that device:

- approving a step that deploys or destroys something;
- cancelling a mission or a task;
- re-arming after an emergency stop.

A device paired without a PIN cannot do these. Your own computer does not need one.

Five wrong PINs in a row block further tries from that device for 15 minutes, and longer each
time it happens again. There is no way to change a PIN: revoke the device and pair it again.

## See your devices

```
archeus devices
```

Each line shows the id (`dvc_…`), state, `local` (this computer) or `paired`, platform, whether
it is connected, and its name. The app shows the same under **Control**, **Clients**, with each
device's scopes.

## Revoke a device

```
archeus devices revoke <id>
```

Use the id from `archeus devices`. In the app: **Control**, **Clients**, **Revoke**. In the
terminal app: select the device and press `V`.

The device loses access at once and its open connections close. It cannot be undone; pair it
again if you need it back.
