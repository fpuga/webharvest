import http.server, sys, time
class H(http.server.BaseHTTPRequestHandler):
    def log_message(self,*a): pass
    def do_GET(self):
        p=self.path
        if p=="/redir":
            self.send_response(302); self.send_header("Location","/js"); self.end_headers(); return
        if p=="/404":
            self.send_response(404); self.send_header("Content-Type","text/html"); self.end_headers(); self.wfile.write(b"<html><body><h1>Not here</h1></body></html>"); return
        if p=="/404empty":
            self.send_response(404); self.send_header("Content-Length","0"); self.end_headers(); return
        if p=="/js":
            self.send_response(200); self.send_header("Content-Type","text/html"); self.end_headers()
            self.wfile.write(b"<html><body><div id=app></div><script>setTimeout(()=>{document.getElementById('app').innerHTML='<p>rendered '+navigator.userAgent+'</p>'},300)</script></body></html>"); return
        if p=="/busy":
            self.send_response(200); self.send_header("Content-Type","text/html"); self.end_headers()
            self.wfile.write(b"<html><body><p>loaded</p><script>setInterval(()=>fetch('/ping'),200)</script></body></html>"); return
        if p=="/ping":
            self.send_response(200); self.end_headers(); self.wfile.write(b"ok"); return
        if p=="/text":
            self.send_response(200); self.send_header("Content-Type","text/plain"); self.end_headers(); self.wfile.write(b"plain"); return
        self.send_response(200); self.send_header("Content-Type","text/html"); self.end_headers(); self.wfile.write(b"<p>root</p>")
http.server.ThreadingHTTPServer(("127.0.0.1",int(sys.argv[1])),H).serve_forever()
