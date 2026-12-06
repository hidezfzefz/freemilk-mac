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
const USER = arg('user', '');
// when set, skip the local TCP bridge and talk to a public wss:// websockify directly
const WSS = arg('wss', '');
// optional automation: --eval '<js run in the page>' --shot /tmp/x.png --shot-delay 8
const EVAL = arg('eval', '');
const SHOT = arg('shot', '');
const SHOT_DELAY = parseInt(arg('shot-delay', '8'), 10);
const fs2 = require('fs');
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

// rough scene description without any image library: brightness, colourfulness, white coverage
function imageStats(img) {
  const { width, height } = img.getSize();
  const bmp = img.getBitmap(); // BGRA
  let sum = 0, white = 0, dark = 0, colored = 0;
  const n = width * height;
  for (let i = 0; i < bmp.length; i += 4) {
    const b = bmp[i], g = bmp[i + 1], r = bmp[i + 2];
    const l = (r + g + b) / 3;
    sum += l;
    if (l > 235) white++;
    if (l < 40) dark++;
    if (Math.max(r, g, b) - Math.min(r, g, b) > 25) colored++;
  }
  return {
    size: `${width}x${height}`,
    meanLuma: +(sum / n).toFixed(1),
    whitePct: +((100 * white) / n).toFixed(1),
    darkPct: +((100 * dark) / n).toFixed(1),
    colorPct: +((100 * colored) / n).toFixed(1),
  };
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

  // surface the renderer's noVNC events on stdout so the connection is verifiable from the terminal
  win.webContents.on('console-message', (_e, _level, message) => {
    console.log('[renderer]', message);
  });

  // hand the page its connection details without putting the password in the URL bar
  win.webContents.on('did-finish-load', () => {
    win.webContents.executeJavaScript(
      `window.VNC = ${JSON.stringify({ port, username: USER, password: PASSWORD, url: WSS || null })}`
    );
  });
  await win.loadURL(`http://127.0.0.1:${port}/?port=${port}`);

  if (EVAL) {
    win.webContents.once('did-finish-load', async () => {
      await new Promise((r) => setTimeout(r, 6000));
      try {
        const res = await win.webContents.executeJavaScript(EVAL);
        console.log('[eval]', JSON.stringify(res));
      } catch (e) {
        console.log('[eval error]', e.message);
      }
      await new Promise((r) => setTimeout(r, SHOT_DELAY * 1000));
      if (SHOT) {
        const img = await win.webContents.capturePage();
        fs2.writeFileSync(SHOT, img.toPNG());
        console.log('[shot]', SHOT, fs2.statSync(SHOT).size, 'bytes', JSON.stringify(imageStats(img)));
      }
    });
  }
});

app.on('window-all-closed', () => app.quit());
