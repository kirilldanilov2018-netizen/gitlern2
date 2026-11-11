import json
import os
import subprocess
import time
from datetime import datetime
from http.server import HTTPServer, SimpleHTTPRequestHandler

NOTES_FILE = '/opt/myhttp/notes.json'


def get_cpu_percent():
  # Считываем тики процессора из ядра Linux с паузой 0.1 сек для точного расчета
  def read_cpu():
    with open('/proc/stat', 'r') as f:
      fields = [float(x) for x in f.readline().strip().split()[1:]]
    idle = fields[3] + fields[4]
    total = sum(fields)
    return idle, total

  idle1, total1 = read_cpu()
  time.sleep(0.1)
  idle2, total2 = read_cpu()
  diff_total = total2 - total1
  if diff_total == 0:
    return 0.0
  return round(100.0 * (1.0 - (idle2 - idle1) / diff_total), 1)


def get_mem_info():
  with open('/proc/meminfo', 'r') as f:
    lines = f.readlines()
  mem = {}
  for line in lines[:5]:
    parts = line.split()
    mem[parts[0].rstrip(':')] = int(parts[1])
  total_mb = round(mem['MemTotal'] / 1024)
  avail_mb = round(mem['MemAvailable'] / 1024)
  used_mb = total_mb - avail_mb
  percent = round((used_mb / total_mb) * 100, 1)
  return f'{used_mb}/{total_mb} MB', percent


def get_notes():
  if not os.path.exists(NOTES_FILE):
    return []
  with open(NOTES_FILE, 'r', encoding='utf-8') as f:
    return json.load(f)


def save_note(text):
  notes = get_notes()
  notes.insert(
      0, {'time': datetime.now().strftime('%H:%M:%S'), 'text': text[:100]}
  )
  notes = notes[:10]
  with open(NOTES_FILE, 'w', encoding='utf-8') as f:
    json.dump(notes, f, ensure_ascii=False)
  return notes


class AppHandler(SimpleHTTPRequestHandler):

  def log_message(self, format, *args):
    # Не спамим в журнал каждые 2 секунды при запросе графиков
    if '/api/stats' not in args[0]:
      super().log_message(format, *args)

  def do_GET(self):
    if self.path == '/api/stats':
      mem_text, mem_pct = get_mem_info()
      data = {
          'cpu_pct': get_cpu_percent(),
          'mem_pct': mem_pct,
          'memory': mem_text,
          'uptime': subprocess.getoutput('uptime -p'),
          'disk': subprocess.getoutput(
              "df -h / | awk 'NR==2{printf \"%s/%s (%s)\", $3,$2,$5}'"
          ),
          'pid': os.getpid(),
          'notes': get_notes(),
      }
      self.send_json(data)
    else:
      super().do_GET()

  def do_POST(self):
    if self.path == '/api/note':
      length = int(self.headers.get('Content-Length', 0))
      body = self.rfile.read(length).decode('utf-8')
      payload = json.loads(body)
      text = payload.get('text', '').strip()
      notes = save_note(text) if text else get_notes()
      self.send_json({'notes': notes})
    else:
      self.send_response(404)
      self.end_headers()

  def send_json(self, data):
    response = json.dumps(data, ensure_ascii=False).encode('utf-8')
    self.send_response(200)
    self.send_header('Content-Type', 'application/json; charset=utf-8')
    self.send_header('Content-Length', str(len(response)))
    self.end_headers()
    self.wfile.write(response)


if __name__ == '__main__':
  # Слушаем 127.0.0.1 для работы за Nginx
  server = HTTPServer(('127.0.0.1', 8080), AppHandler)
  server.serve_forever()
