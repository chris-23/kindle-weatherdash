#!/usr/bin/env python3
"""Log whether the Pi's Wi-Fi still receives broadcast and multicast frames.

    wifiwatch.py [interface]      (default: wlan0)

On 2026-12-08 the USB Wi-Fi stick stopped receiving group-addressed frames for
hours while staying connected, so nothing on the LAN could find the Pi via ARP.
This only watches and logs; it changes nothing. Normally about two such frames
arrive per second (the FRITZ!Box alone sends one every two seconds), so a few
minutes of silence means the stick has hung again.
"""

import ctypes
import socket
import struct
import sys
import time

SILENCE = 5 * 60      # seconds without any group frame before warning
SUMMARY = 60 * 60     # seconds between count lines in the journal
ETH_P_ALL = 0x0003
SO_ATTACH_FILTER = 26
WARNING = "<4>"       # journald priority prefix

# Classic BPF: pass only frames whose destination MAC is group-addressed
# (bit 0 of the first byte), so Python never wakes for unicast traffic.
BPF = [
    (0x30, 0, 0, 0),         # ldb [0]
    (0x45, 0, 1, 0x01),      # jset #1 -> accept : drop
    (0x06, 0, 0, 0x40000),   # ret accept
    (0x06, 0, 0, 0),         # ret drop
]


class SockFprog(ctypes.Structure):
    _fields_ = [("len", ctypes.c_ushort), ("filter", ctypes.c_void_p)]


def open_socket(iface):
    s = socket.socket(socket.AF_PACKET, socket.SOCK_RAW, socket.htons(ETH_P_ALL))
    code = ctypes.create_string_buffer(b"".join(struct.pack("HBBI", *op) for op in BPF))
    s.setsockopt(socket.SOL_SOCKET, SO_ATTACH_FILTER, bytes(SockFprog(len(BPF), ctypes.addressof(code))))
    s.bind((iface, 0))
    s.settimeout(30)
    return s, code  # keep the filter buffer alive with the socket


def main():
    iface = sys.argv[1] if len(sys.argv) > 1 else "wlan0"
    try:
        s, _code = open_socket(iface)
    except OSError as e:
        print(f"{WARNING}cannot watch {iface}: {e}", flush=True)
        return 1
    print(f"watching broadcast/multicast reception on {iface}", flush=True)
    last = next_summary = time.monotonic()
    next_summary += SUMMARY
    count = 0
    silent_since = None
    while True:
        try:
            _, addr = s.recvfrom(16)
            if addr[2] in (socket.PACKET_BROADCAST, socket.PACKET_MULTICAST):
                count += 1
                last = time.monotonic()
                if silent_since is not None:
                    gap = (last - silent_since) / 60
                    print(f"{WARNING}group frames arrive again on {iface} after {gap:.0f} min", flush=True)
                    silent_since = None
        except socket.timeout:
            pass
        except OSError as e:  # interface gone, e.g. the stick was unplugged
            print(f"{WARNING}lost {iface}: {e}", flush=True)
            return 1
        now = time.monotonic()
        if silent_since is None and now - last > SILENCE:
            silent_since = last
            print(f"{WARNING}no broadcast or multicast received on {iface} for "
                  f"{(now - last) / 60:.0f} min: the Wi-Fi stick may have hung (replug it)", flush=True)
        if now >= next_summary:
            print(f"{count} group frames on {iface} in the last hour", flush=True)
            count = 0
            next_summary += SUMMARY


if __name__ == "__main__":
    sys.exit(main())
