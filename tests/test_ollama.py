import json
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer as HTTPServer

from magi.ollama import NDJSONParser, OllamaClient, OllamaError, OllamaUnavailable
from magi.personas import PersonaError, parse_personas


def lines(*objs):
    return b"".join(json.dumps(o, ensure_ascii=False).encode() + b"\n" for o in objs)


class ParserTests(unittest.TestCase):
    def test_arbitrary_chunk_boundaries(self):
        data = lines(
            {"message": {"content": "Halo "}, "done": False},
            {"message": {"content": "dünia — ✓"}, "done": False},
            {"message": {"content": ""}, "done": True},
        )
        for size in (1, 2, 3, 7, len(data)):  # termasuk memotong di tengah karakter UTF-8
            p = NDJSONParser()
            got = []
            for i in range(0, len(data), size):
                got += p.feed(data[i : i + size])
            got += p.finish()
            self.assertEqual("".join(o["message"]["content"] for o in got), "Halo dünia — ✓", size)
            self.assertTrue(got[-1]["done"])

    def test_last_line_without_newline(self):
        p = NDJSONParser()
        self.assertEqual(p.feed(b'{"done": true}'), [])
        self.assertEqual(p.finish(), [{"done": True}])

    def test_garbage_raises(self):
        with self.assertRaises(OllamaError):
            NDJSONParser().feed(b"bukan json\n")


class Handler(BaseHTTPRequestHandler):
    script = []  # daftar potongan byte; None = tidur
    status = 200

    def log_message(self, *a):
        pass

    def do_GET(self):
        body = json.dumps({"models": [{"name": "b:3b"}, {"name": "a:1b"}]}).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        self.rfile.read(int(self.headers["Content-Length"]))
        self.send_response(Handler.status)
        self.send_header("Connection", "close")
        self.end_headers()
        try:
            for chunk in Handler.script:
                if chunk is None:
                    time.sleep(1.0)
                    continue
                self.wfile.write(chunk)
                self.wfile.flush()
                time.sleep(0.01)
        except OSError:
            pass  # klien sudah menutup koneksi (timeout/pembatalan)


class ClientTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = HTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.client = OllamaClient(f"http://127.0.0.1:{cls.srv.server_port}", read_timeout=0.5)

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()

    def stream(self):
        return "".join(self.client.chat_stream("m", [{"role": "user", "content": "x"}]))

    def stream_with_reason(self, num_predict=220):
        gen = self.client.chat_stream("m", [{"role": "user", "content": "x"}], num_predict=num_predict)
        parts = []
        while True:
            try:
                parts.append(next(gen))
            except StopIteration as e:
                return "".join(parts), e.value

    def test_done_reason_stop(self):
        Handler.status, Handler.script = 200, [lines({"message": {"content": "ok"}, "done": False}, {"done": True, "done_reason": "stop"})]
        self.assertEqual(self.stream_with_reason(), ("ok", "stop"))

    def test_done_reason_length(self):
        Handler.status, Handler.script = 200, [lines({"message": {"content": "poto"}, "done": False}, {"done": True, "done_reason": "length"})]
        self.assertEqual(self.stream_with_reason(), ("poto", "length"))

    def test_missing_done_reason_uses_eval_count(self):
        Handler.status = 200
        Handler.script = [lines({"message": {"content": "a"}, "done": False}, {"done": True, "eval_count": 220})]
        self.assertEqual(self.stream_with_reason(220)[1], "length")
        Handler.script = [lines({"message": {"content": "a"}, "done": False}, {"done": True, "eval_count": 50})]
        self.assertEqual(self.stream_with_reason(220)[1], "stop")

    def test_unknown_done_reason_is_error(self):
        Handler.status, Handler.script = 200, [lines({"message": {"content": "a"}, "done": False}, {"done": True, "done_reason": "aneh"})]
        with self.assertRaises(OllamaError) as cm:
            self.stream_with_reason()
        self.assertIn("aneh", str(cm.exception))

    def test_list_models_sorted(self):
        self.assertEqual(self.client.list_models(), ["a:1b", "b:3b"])

    def test_stream_with_split_chunks(self):
        data = lines({"message": {"content": "sa"}, "done": False}, {"message": {"content": "tu"}, "done": False}, {"done": True})
        Handler.status, Handler.script = 200, [data[:10], data[10:45], data[45:]]
        self.assertEqual(self.stream(), "satu")

    def test_truncated_stream_is_error(self):
        Handler.status, Handler.script = 200, [lines({"message": {"content": "sa"}, "done": False})]
        with self.assertRaises(OllamaError) as cm:
            self.stream()
        self.assertIn("sebelum selesai", str(cm.exception))

    def test_error_object_in_stream(self):
        Handler.status, Handler.script = 200, [lines({"error": "model requires more system memory"})]
        with self.assertRaises(OllamaError) as cm:
            self.stream()
        self.assertIn("--ctx", str(cm.exception))

    def test_http_404(self):
        Handler.status, Handler.script = 404, [b'{"error": "model \'m\' not found"}']
        with self.assertRaises(OllamaError) as cm:
            self.stream()
        self.assertIn("ollama pull", str(cm.exception))

    def test_read_timeout(self):
        Handler.status, Handler.script = 200, [lines({"message": {"content": "a"}, "done": False}), None]
        with self.assertRaises(OllamaError) as cm:
            self.stream()
        self.assertIn("timeout", str(cm.exception))

    def test_unavailable(self):
        with self.assertRaises(OllamaUnavailable):
            OllamaClient("http://127.0.0.1:1", connect_timeout=1).list_models()


class PersonaTests(unittest.TestCase):
    def test_validation(self):
        with self.assertRaises(PersonaError):
            parse_personas({"persona": [{"name": "A"}]})
        with self.assertRaises(PersonaError):
            parse_personas({})


if __name__ == "__main__":
    unittest.main()
