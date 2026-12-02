# SPDX-License-Identifier: GPL-2.0
"""HTTP process double. It does not import or run an LLM."""
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        if self.headers.get('Authorization') != 'Bearer ' + os.environ['MOCK_API_KEY']:
            self.send_error(401)
            return
        data = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        if data.get('n_predict') != 128:
            self.send_error(400)
            return
        body = json.dumps(dict(content='MOCK_RESPONSE_NOT_INFERENCE', tokens_predicted=128,
                               stop_type='limit', truncated=False, timings=dict(prompt_n=920))).encode()
        self.send_response(200)
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


if __name__ == '__main__':
    server = HTTPServer(('127.0.0.1', 0), Handler)
    print(server.server_port, flush=True)
    server.serve_forever()
