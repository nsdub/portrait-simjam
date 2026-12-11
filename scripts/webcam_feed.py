# Chrome has camera access; this page sends a webcam frame every second to latest.jpg for viam-server's image_file camera.
import http.server, os
DIR = os.path.dirname(os.path.abspath(__file__))
PAGE = b"""<!doctype html><title>Portrait webcam feed</title><body style="background:#0b0014;color:#0ff;font:16px monospace">
<p>Webcam feed for the Sim Jam portrait. Keep this tab open.</p><video id=v autoplay playsinline muted width=480></video><p id=s></p>
<script>
const v=document.getElementById('v'),s=document.getElementById('s'),c=document.createElement('canvas');
navigator.mediaDevices.getUserMedia({video:{width:1280,height:720}}).then(st=>{v.srcObject=st;
setInterval(()=>{if(!v.videoWidth)return;c.width=v.videoWidth;c.height=v.videoHeight;c.getContext('2d').drawImage(v,0,0);
c.toBlob(b=>fetch('/frame',{method:'POST',body:b}).then(()=>s.textContent='sent '+new Date().toLocaleTimeString()),'image/jpeg',0.9)},1000)})
.catch(e=>s.textContent='camera error: '+e);
</script>"""
class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200); self.send_header("Content-Type","text/html"); self.end_headers(); self.wfile.write(PAGE)
    def do_POST(self):
        data = self.rfile.read(int(self.headers["Content-Length"]))
        tmp = os.path.join(DIR, "tmp.jpg"); open(tmp, "wb").write(data); os.replace(tmp, os.path.join(DIR, "latest.jpg"))
        self.send_response(204); self.end_headers()
    def log_message(self, *a): pass
http.server.ThreadingHTTPServer(("127.0.0.1", 8765), H).serve_forever()
