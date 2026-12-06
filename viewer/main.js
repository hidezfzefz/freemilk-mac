// Electron + noVNC viewer with a built-in WebSocket -> TCP VNC bridge.
// Usage: npx electron . --host 1.2.3.4 --port 5900 --password secret
const { app, BrowserWindow } = require('electron');
const http = require('http');
const net = require('net');
const fs = require('fs');
const path = require('path');
const { WebSocketServer } = require('ws');

function arg(name, def) {
  const i = process.argv.indexOf('--' + name);
  return i !== -1 && process.argv[i + 1] ? process.argv[i + 1] : def;
}

const HOST = arg('host', '');
const PORT = parseInt(arg('port', '5900'), 10);
const PASSWORD = arg('password', '');
// when set, skip the local TCP bridge and talk to a public wss:// websockify directly
const WSS = arg('wss', '');
const NOVNC_DIR = path.join(__dirname, 'node_modules', '@novnc', 'novnc');

const MIME = {
  '.js': 'text/javascript', '.mjs': 'text/javascript', '.css': 'text/css',
  '.html': 'text/html', '.json': 'application/json', '.png': 'image/png',
  '.svg': 'image/svg+xml',
};

function serveStatic(req, res) {
  let urlPath = decodeURIComponent(req.url.split('?')[0]);
  if (urlPath === '/' || urlPath === '/index.html') {
    res.writeHead(200, { 'content-type': 'text/html' });
    return res.end(fs.readFileSync(path.join(__dirname, 'index.html')));
  }
  const file = path.join(NOVNC_DIR, urlPath);
  if (!file.startsWith(NOVNC_DIR) || !fs.existsSync(file) || fs.statSync(file).isDirectory()) {
    res.writeHead(404);
    return res.end('not found');
  }
  res.writeHead(200, { 'content-type': MIME[path.extname(file)] || 'application/octet-stream' });
  fs.createReadStream(file).pipe(res);
}

function createServer() {
  const server = http.createServer(serveStatic);
  const wss = new WebSocketServer({ server, path: '/websockify' });

  wss.on('connection', (ws) => {
    const tcp = net.connect(PORT, HOST);
    tcp.setNoDelay(true);
    ws.binaryType = 'arraybuffer';
    tcp.on('connect', () => console.log(`[bridge] tcp open -> ${HOST}:${PORT}`));
    tcp.on('data', (d) => ws.readyState === ws.OPEN && ws.send(d));
    ws.on('message', (m) => tcp.write(Buffer.from(m)));
    const close = (why) => {
      console.log('[bridge] closed:', why);
      try { tcp.destroy(); } catch {}
      try { ws.close(); } catch {}
    };
    tcp.on('close', () => close('tcp'));
    tcp.on('error', (e) => close('tcp error ' + e.message));
    ws.on('close', () => close('ws'));
    ws.on('error', (e) => close('ws error ' + e.message));
  });

  return new Promise((resolve) => server.listen(0, '127.0.0.1', () => resolve(server)));
}

app.commandLine.appendSwitch('no-sandbox');
app.disableHardwareAcceleration && null;
app.whenReady().then(async () => {
  const server = await createServer();
  const port = server.address().port;
  const target = WSS || `${HOST}:${PORT}`;
  console.log(`[viewer] http://127.0.0.1:${port}/  -> ${target}`);

  const win = new BrowserWindow({
    width: 1440, height: 960, title: `FreeMilk — ${target}`,
    backgroundColor: '#111',
    webPreferences: { nodeIntegration: false, contextIsolation: true },
  });

  // hand the page its connection details without putting the password in the URL bar
  win.webContents.on('did-finish-load', () => {
    win.webContents.executeJavaScript(
      `window.VNC = ${JSON.stringify({ port, password: PASSWORD, url: WSS || null })}`
    );
  });
  await win.loadURL(`http://127.0.0.1:${port}/?port=${port}`);
});

app.on('window-all-closed', () => app.quit());
