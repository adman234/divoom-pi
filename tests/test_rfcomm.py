"""The Bluetooth link's queue: commands that arrive while it is still connecting."""

import logging
import os
import socket
import sys
import threading
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from divoom_pi import protocol, rfcomm  # noqa: E402

MAC = "11:75:58:00:00:01"


class BacklogTest(unittest.TestCase):
    def setUp(self):
        self.device, self.radio = socket.socketpair()
        self.device.settimeout(5)
        self.ready = threading.Event()
        self.addCleanup(self.device.close)

        def open_slowly(_mac, _channel, _timeout):
            self.ready.wait(5)
            return self.radio if _mac == self.answers else socket.socket()

        self.answers = MAC

        patch = mock.patch.object(rfcomm, "open_rfcomm", open_slowly)
        patch.start()
        self.addCleanup(patch.stop)
        self.link = rfcomm.RfcommLink(on_data=lambda _d: None, logger=logging.getLogger("test"))
        self.addCleanup(self.link.close)

    def test_commands_sent_while_connecting_arrive_in_order(self):
        self.link.connect(MAC, 2)
        self.assertEqual(self.link.send(protocol.ping()), rfcomm.SEND_STILL_CONNECTING)
        self.assertEqual(self.link.send(b"one"), rfcomm.SEND_STILL_CONNECTING)
        self.assertEqual(self.link.send(b"two"), rfcomm.SEND_STILL_CONNECTING)
        self.ready.set()
        got = b""
        while len(got) < 6:
            got += self.device.recv(16)
        self.assertEqual(got, b"onetwo", "in order, and without the ping")
        deadline = time.time() + 5
        while not self.link.connected and time.time() < deadline:
            time.sleep(0.01)
        self.assertEqual(self.link.send(b"three"), 5)
        self.assertEqual(self.device.recv(16), b"three")

    def test_what_waited_for_one_display_never_reaches_the_next(self):
        self.link.connect(MAC, 2)
        self.link.send(b"for the first")
        self.answers = "11:75:58:00:00:02"
        self.link.connect(self.answers, 1)
        self.link.send(b"for the second")
        self.ready.set()
        self.assertEqual(self.device.recv(64), b"for the second")


if __name__ == "__main__":
    unittest.main()
