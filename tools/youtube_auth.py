"""Run ONCE on your own computer to get the YouTube refresh token.
Usage:  python tools/youtube_auth.py path/to/client_secret.json   (needs only Python 3)"""
import http.server, json, secrets, sys, urllib.parse, urllib.request, webbrowser

cfg = json.load(open(sys.argv[1]))["installed"]
redirect, state, got = "http://127.0.0.1:8765", secrets.token_urlsafe(16), {}

class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        q = dict(urllib.parse.parse_qsl(urllib.parse.urlparse(self.path).query))
        if q.get("state") == state:
            got.update(q)
        self.send_response(200); self.end_headers(); self.wfile.write(b"Done. Return to the terminal.")
    def log_message(self, *a):
        pass

url = "https://accounts.google.com/o/oauth2/v2/auth?" + urllib.parse.urlencode({
    "client_id": cfg["client_id"], "redirect_uri": redirect, "response_type": "code", "state": state,
    "access_type": "offline", "prompt": "consent",
    "scope": "https://www.googleapis.com/auth/youtube.upload https://www.googleapis.com/auth/youtube.readonly"})
server = http.server.HTTPServer(("127.0.0.1", 8765), H)
print("Opening your browser. If nothing opens, visit:\n", url)
webbrowser.open(url)
while "code" not in got and "error" not in got:
    server.handle_request()
if "error" in got:
    sys.exit("Authorisation refused: " + got["error"])
body = urllib.parse.urlencode({"code": got["code"], "client_id": cfg["client_id"], "client_secret": cfg["client_secret"],
                               "redirect_uri": redirect, "grant_type": "authorization_code"}).encode()
tok = json.load(urllib.request.urlopen("https://oauth2.googleapis.com/token", body))
print("\nAdd these three GitHub secrets (never commit them):")
print("YT_CLIENT_ID     =", cfg["client_id"])
print("YT_CLIENT_SECRET =", cfg["client_secret"])
print("YT_REFRESH_TOKEN =", tok["refresh_token"])
