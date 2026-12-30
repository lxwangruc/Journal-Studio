"""A disconnected browser must never cause a second HTTP reply."""
import unittest
from unittest.mock import Mock, patch

import studio


class QueueResponse(unittest.TestCase):
    def test_disconnect_during_headers_or_body(self):
        for failure in (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            for writes in ([failure()], [None, failure()]):
                with self.subTest(failure=failure, stage=len(writes)):
                    handler = studio.App.__new__(studio.App)
                    handler.path = '/queues'
                    handler.request_version = 'HTTP/1.1'
                    handler.requestline = 'POST /queues HTTP/1.1'
                    handler.headers = {'Host': 'test', 'Origin': 'http://test', 'X-Studio': studio.token}
                    handler.wfile = Mock()
                    handler.wfile.write.side_effect = writes
                    with patch.object(studio, 'host', 'test', create=True), \
                         patch.object(studio, 'url', 'http://test', create=True), \
                         patch.object(studio, 'scan', return_value={}):
                        handler.do_POST()
                    self.assertTrue(handler.close_connection)
                    self.assertEqual(handler.wfile.write.call_count, len(writes))
