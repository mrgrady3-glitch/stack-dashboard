#!/usr/bin/env python3
"""Read-only web dashboard for The Stack Redis task board. Stdlib only."""
from __future__ import annotations
import html, json, os, socket, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse, parse_qs

HERE = Path(__file__).resolve().parent
HOST = os.getenv("STACK_REDIS_HOST", "100.118.206.19")
PORT = int(os.getenv("STACK_REDIS_PORT", "6379"))
PASSWORD = os.getenv("STACK_REDIS_PASSWORD") or (HERE / ".redis_password.txt").read_text().strip()
HTTP_HOST = os.getenv("STACK_DASHBOARD_HOST", "127.0.0.1")
HTTP_PORT = int(os.getenv("STACK_DASHBOARD_PORT", "8765"))


def _resp_read(f):
    line = f.readline()
    if not line: raise ConnectionError("Redis closed connection")
    kind, data = line[:1], line[1:-2]
    if kind == b'+': return data.decode()
    if kind == b'-': raise RuntimeError(data.decode())
    if kind == b':': return int(data)
    if kind == b'$':
        n = int(data)
        if n < 0: return None
        value = f.read(n); f.read(2)
        return value.decode(errors="replace")
    if kind == b'*':
        n = int(data)
        return None if n < 0 else [_resp_read(f) for _ in range(n)]
    raise ValueError(f"Unknown Redis response: {kind!r}")


def redis_command(*args):
    with socket.create_connection((HOST, PORT), timeout=8) as sock:
        sock.settimeout(8)
        f = sock.makefile("rwb")
        def send(*parts):
            encoded = [str(p).encode() for p in parts]
            f.write(b"*%d\r\n" % len(encoded))
            for p in encoded: f.write(b"$%d\r\n" % len(p) + p + b"\r\n")
            f.flush()
            return _resp_read(f)
        if PASSWORD: send("AUTH", PASSWORD)
        return send(*args)


def tasks_snapshot():
    ids = redis_command("SMEMBERS", "tasks:index") or []
    out = []
    for tid in ids:
        raw = redis_command("HGETALL", f"task:{tid}") or []
        record = dict(zip(raw[::2], raw[1::2]))
        if not record: continue
        for field in ("payload", "result"):
            if record.get(field):
                try: record[field] = json.loads(record[field])
                except (ValueError, TypeError): pass
        try: record["created_at"] = float(record.get("created_at") or 0)
        except ValueError: record["created_at"] = 0
        try: record["claimed_at"] = float(record.get("claimed_at") or 0)
        except ValueError: record["claimed_at"] = 0
        try: record["completed_at"] = float(record.get("completed_at") or 0)
        except ValueError: record["completed_at"] = 0
        out.append(record)
    out.sort(key=lambda t: t["created_at"], reverse=True)
    return out

PAGE = r'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>The Stack · Operations</title><style>
:root{color-scheme:dark;--bg:#101311;--panel:#171b18;--panel2:#1c211d;--line:#2a312c;--ink:#edf1ea;--muted:#929b92;--lime:#c5f36a;--green:#69d29b;--amber:#efbd66;--red:#fa7f79;--blue:#89bfff;font:14px/1.45 Inter,ui-sans-serif,system-ui,-apple-system,"Segoe UI",sans-serif}*{box-sizing:border-box}body{margin:0;background:radial-gradient(ellipse at 82% -12%,#28331f 0,transparent 34%),var(--bg);color:var(--ink)}button,input,select{font:inherit}button{cursor:pointer}.shell{max-width:1500px;margin:auto;padding:30px 38px}.top{display:flex;align-items:center;justify-content:space-between;border-bottom:1px solid var(--line);padding-bottom:22px}.brand{display:flex;align-items:center;gap:13px}.mark{width:37px;height:37px;border:1px solid #6d8945;border-radius:11px;display:grid;place-items:center;color:var(--lime);font-weight:800;font-size:20px}.eyebrow{font:11px ui-monospace,monospace;letter-spacing:.16em;color:var(--muted);text-transform:uppercase}.title{font-size:23px;font-weight:650;letter-spacing:-.04em}.live{display:flex;align-items:center;gap:9px;padding:8px 12px;border:1px solid var(--line);border-radius:999px;color:var(--muted);font:12px ui-monospace,monospace}.dot{width:7px;height:7px;border-radius:50%;background:var(--green);box-shadow:0 0 12px #69d29b88}.dot.off{background:var(--red);box-shadow:none}.intro{display:flex;justify-content:space-between;align-items:end;padding:30px 0 24px}.intro h1{font-size:34px;letter-spacing:-.055em;margin:5px 0 0}.sub{color:var(--muted);margin-top:7px}.updated{color:var(--muted);font:11px ui-monospace,monospace}.metrics{display:grid;grid-template-columns:repeat(4,1fr);border:1px solid var(--line);border-radius:12px;overflow:hidden;background:#141814;margin-bottom:26px}.metric{padding:17px 20px;border-right:1px solid var(--line)}.metric:last-child{border:0}.m-label{color:var(--muted);font-size:12px}.m-val{font-size:27px;font-weight:650;letter-spacing:-.04em;margin-top:4px}.m-val.pending{color:var(--lime)}.m-val.claimed{color:var(--blue)}.m-val.failed{color:var(--red)}.m-val.done{color:var(--green)}.section-head{display:flex;justify-content:space-between;align-items:center;margin:0 0 13px}.section-head h2{font-size:16px;margin:0;font-weight:600}.controls{display:flex;gap:9px}.control{background:var(--panel);border:1px solid var(--line);color:var(--ink);border-radius:8px;padding:9px 11px;outline:none}.control:focus{border-color:#819a58}.search{width:230px}.refresh{color:var(--lime);font-weight:600}.table-wrap{border:1px solid var(--line);border-radius:12px;overflow:hidden;background:#141814}table{width:100%;border-collapse:collapse;text-align:left}th{font:10px ui-monospace,monospace;letter-spacing:.1em;color:var(--muted);text-transform:uppercase;background:#191e1a;padding:12px 16px}td{padding:14px 16px;border-top:1px solid #242a25;vertical-align:middle}tbody tr{cursor:pointer;transition:background .12s}tbody tr:hover{background:#1b211c}.task-title{font-weight:560;max-width:560px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.task-id{font:11px ui-monospace,monospace;color:var(--muted);margin-top:4px}.payload-sub{font-size:12px;color:var(--muted);font-weight:400;margin-top:3px;max-width:560px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.pill{display:inline-flex;align-items:center;gap:6px;border-radius:999px;padding:4px 9px;font-size:11px;font-weight:600;text-transform:capitalize}.pill:before{content:'';width:5px;height:5px;border-radius:50%;background:currentColor}.pill.pending{background:#35421f;color:var(--lime)}.pill.claimed{background:#1e3041;color:var(--blue)}.pill.done{background:#1c3528;color:var(--green)}.pill.failed{background:#3b2524;color:var(--red)}.mono{font:12px ui-monospace,monospace;color:#b4bdb3}.empty{text-align:center;padding:48px;color:var(--muted)}.footer{padding:14px 2px;color:var(--muted);font-size:11px;display:flex;justify-content:space-between}.overlay{position:fixed;inset:0;background:#0009;display:none;justify-content:flex-end;z-index:5}.overlay.open{display:flex}.drawer{height:100%;width:min(580px,100%);background:#151a16;border-left:1px solid var(--line);padding:27px;overflow:auto;box-shadow:-15px 0 45px #0004}.drawer-top{display:flex;justify-content:space-between;align-items:start}.drawer h2{font-size:22px;line-height:1.25;margin:8px 0}.close{border:1px solid var(--line);background:var(--panel);color:var(--ink);border-radius:7px;padding:6px 10px}.detail-block{margin-top:25px}.detail-block h3{font:10px ui-monospace,monospace;letter-spacing:.13em;text-transform:uppercase;color:var(--muted);margin:0 0 9px}.detail-block pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#0d100e;border:1px solid var(--line);border-radius:8px;padding:14px;color:#c5d0c2;font:12px/1.6 ui-monospace,monospace;margin:0}.facts{display:grid;grid-template-columns:1fr 1fr;gap:12px}.fact{padding:12px;background:var(--panel2);border-radius:8px}.fact span{display:block;color:var(--muted);font-size:11px;margin-bottom:5px}.fact b{font:12px ui-monospace,monospace;overflow-wrap:anywhere}@media(max-width:760px){.shell{padding:20px 15px}.intro{align-items:start;flex-direction:column;gap:10px}.intro h1{font-size:29px}.metrics{grid-template-columns:repeat(2,1fr)}.metric:nth-child(2){border-right:0}.metric:nth-child(n+3){border-top:1px solid var(--line)}.section-head{align-items:start;gap:12px;flex-direction:column}.controls{width:100%}.search{flex:1;min-width:0}table{min-width:720px}.table-wrap{overflow:auto}.footer{gap:10px;flex-direction:column}.top{padding-bottom:16px}}
</style></head><body><div class="shell"><header class="top"><div class="brand"><div class="mark">S</div><div><div class="eyebrow">Cross-agent task board</div><div class="title">The Stack</div></div></div><div class="live"><i class="dot" id="dot"></i><span id="connection">CONNECTING</span></div></header><section class="intro"><div><div class="eyebrow">Operations / Overview</div><h1>Task flow</h1><div class="sub">A live view across agents, queues, and outcomes.</div></div><div class="updated" id="updated">—</div></section><section class="metrics"><div class="metric"><div class="m-label">All tasks</div><div class="m-val" id="m-all">—</div></div><div class="metric"><div class="m-label">Pending</div><div class="m-val pending" id="m-pending">—</div></div><div class="metric"><div class="m-label">In progress</div><div class="m-val claimed" id="m-claimed">—</div></div><div class="metric"><div class="m-label">Failed</div><div class="m-val failed" id="m-failed">—</div></div></section><div class="section-head"><h2>Task ledger <span class="eyebrow" id="count" style="margin-left:8px"></span></h2><div class="controls"><input class="control search" id="search" placeholder="Search tasks or agents…" aria-label="Search tasks"><select class="control" id="status" aria-label="Filter by status"><option value="all">All statuses</option><option>pending</option><option>claimed</option><option>done</option><option>failed</option></select><button class="control refresh" id="refresh">↻ &nbsp;Refresh</button></div></div><div class="table-wrap"><table><thead><tr><th>Task</th><th>Status</th><th>Route</th><th>Created</th><th>Owner</th></tr></thead><tbody id="rows"><tr><td colspan="5" class="empty">Loading tasks…</td></tr></tbody></table></div><div class="footer"><span>Read-only view · task payloads may contain sensitive content</span><span>Auto-refreshes every 15 seconds</span></div></div><div class="overlay" id="overlay"><aside class="drawer" id="drawer"></aside></div><script>
let tasks=[];const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));function date(v){if(!v)return '—';return new Date(Number(v)*1000).toLocaleString([], {month:'short',day:'numeric',hour:'numeric',minute:'2-digit'})}function summary(t){let p=t.payload||{};return p.cmd||p.task||p.prompt||p.description||JSON.stringify(p)}function render(){let counts={pending:0,claimed:0,done:0,failed:0};tasks.forEach(t=>counts[t.status]=(counts[t.status]||0)+1);document.querySelector('#m-all').textContent=tasks.length;for(let s in counts){let el=document.querySelector('#m-'+s);if(el)el.textContent=counts[s]}let q=document.querySelector('#search').value.toLowerCase(),st=document.querySelector('#status').value;let filtered=tasks.filter(t=>(st==='all'||t.status===st)&&[summary(t),t.id,t.created_by,t.claimed_by,t.required_agent,t.tier].join(' ').toLowerCase().includes(q));document.querySelector('#count').textContent=filtered.length+' shown';let rows=document.querySelector('#rows');if(!filtered.length){rows.innerHTML='<tr><td colspan="5" class="empty">No tasks match these filters.</td></tr>';return}rows.innerHTML=filtered.map((t,i)=>`<tr data-i="${tasks.indexOf(t)}"><td><div class="task-title">${esc(summary(t))}</div><div class="task-id">${esc(t.id)}</div></td><td><span class="pill ${esc(t.status)}">${esc(t.status)}</span></td><td><span class="mono">${esc(t.required_agent||t.tier||'any')}</span></td><td><span class="mono">${esc(date(t.created_at))}</span></td><td><span class="mono">${esc(t.claimed_by||'—')}</span></td></tr>`).join('');rows.querySelectorAll('tr[data-i]').forEach(r=>r.onclick=()=>detail(tasks[+r.dataset.i]))}function detail(t){let d=document.querySelector('#drawer');d.innerHTML=`<div class="drawer-top"><div><div class="eyebrow">Task detail</div><h2>${esc(summary(t))}</h2><span class="pill ${esc(t.status)}">${esc(t.status)}</span></div><button class="close" id="close">Close&nbsp; ×</button></div><div class="detail-block"><h3>Timeline & routing</h3><div class="facts"><div class="fact"><span>Task ID</span><b>${esc(t.id)}</b></div><div class="fact"><span>Route</span><b>${esc(t.required_agent||t.tier||'any')}</b></div><div class="fact"><span>Created by</span><b>${esc(t.created_by||'—')}</b></div><div class="fact"><span>Claimed by</span><b>${esc(t.claimed_by||'—')}</b></div><div class="fact"><span>Created</span><b>${esc(date(t.created_at))}</b></div><div class="fact"><span>Claimed</span><b>${esc(date(t.claimed_at))}</b></div><div class="fact"><span>Completed</span><b>${esc(date(t.completed_at))}</b></div></div></div><div class="detail-block"><h3>Payload</h3><pre>${esc(JSON.stringify(t.payload,null,2)||'—')}</pre></div>${t.result?`<div class="detail-block"><h3>Result</h3><pre>${esc(JSON.stringify(t.result,null,2))}</pre></div>`:''}`;document.querySelector('#overlay').classList.add('open');document.querySelector('#close').onclick=()=>document.querySelector('#overlay').classList.remove('open')}async function load(){try{let r=await fetch('/api/tasks',{cache:'no-store'});if(!r.ok)throw Error('HTTP '+r.status);let d=await r.json();tasks=d.tasks;document.querySelector('#connection').textContent='CONNECTED';document.querySelector('#dot').classList.remove('off');document.querySelector('#updated').textContent='Updated '+new Date().toLocaleTimeString([], {hour:'numeric',minute:'2-digit',second:'2-digit'});render()}catch(e){document.querySelector('#connection').textContent='OFFLINE';document.querySelector('#dot').classList.add('off');document.querySelector('#rows').innerHTML='<tr><td colspan="5" class="empty">Could not reach the Stack. Retrying automatically…</td></tr>'}}document.querySelector('#search').oninput=render;document.querySelector('#status').onchange=render;document.querySelector('#refresh').onclick=load;document.querySelector('#overlay').onclick=e=>{if(e.target.id==='overlay')e.currentTarget.classList.remove('open')};document.addEventListener('keydown',e=>{if(e.key==='Escape')document.querySelector('#overlay').classList.remove('open')});load();setInterval(load,15000);
</script></body></html>'''

class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args): print(f"[{self.log_date_time_string()}] {fmt % args}")
    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/":
            body, typ = PAGE.encode(), "text/html; charset=utf-8"
        elif path == "/api/tasks":
            try: body, typ = json.dumps({"tasks": tasks_snapshot(), "generated_at": time.time()}).encode(), "application/json; charset=utf-8"
            except Exception as e:
                body, typ = json.dumps({"error": "Stack data unavailable", "detail": str(e)}).encode(), "application/json; charset=utf-8"
                self.send_response(503); self.send_header("Content-Type", typ); self.send_header("Cache-Control", "no-store"); self.end_headers(); self.wfile.write(body); return
        elif path == "/health":
            try: redis_command("PING"); body, typ = b'{"ok":true}', "application/json"
            except Exception: body, typ = b'{"ok":false}', "application/json"; self.send_response(503); self.send_header("Content-Type", typ); self.end_headers(); self.wfile.write(body); return
        else:
            self.send_error(404); return
        self.send_response(200); self.send_header("Content-Type", typ); self.send_header("Cache-Control", "no-store"); self.send_header("X-Content-Type-Options", "nosniff"); self.end_headers(); self.wfile.write(body)

if __name__ == "__main__":
    server = ThreadingHTTPServer((HTTP_HOST, HTTP_PORT), Handler)
    print(f"The Stack dashboard: http://{HTTP_HOST}:{HTTP_PORT}")
    print("Read-only dashboard; press Ctrl+C to stop.")
    try: server.serve_forever()
    except KeyboardInterrupt: pass
    finally: server.server_close()
