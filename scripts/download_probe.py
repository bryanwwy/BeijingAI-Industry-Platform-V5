"""Offline release integration check using isolated headless Chrome CDP pipe.

Launches an isolated Chrome instance on the compiled file:// HTML with zero
network access, triggers real OS file downloads (filtered public CSV and
post-incremental Word .docx), closes Chrome completely, and verifies both
files directly from disk. Run from project root.
"""
import csv
import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path
from PIL import Image, ImageStat

page = next(Path("standalone_web").glob("*.html")).resolve()
row = next(
    r for r in json.loads(Path("data/disclosures.json").read_text(encoding="utf8"))
    if "月之暗面" in r["enterprise_name"]
)
print("input", hashlib.sha256(page.read_bytes()).hexdigest(), flush=True)

node_bin = shutil.which("node") or "/opt/homebrew/bin/node"
default_browser = (
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
    if sys.platform == "darwin"
    else (shutil.which("chromium") or shutil.which("google-chrome") or "/usr/bin/chromium")
)
browser_bin = os.environ.get("QA_BROWSER", default_browser)

js = r"""
const {spawn} = require('child_process'), fs = require('fs'), path = require('path');
(async () => {
  const [browserBin, url, dir, cc] = process.argv.slice(2);
  const realDir = fs.realpathSync(dir);
  const dlDir = path.join(realDir, 'downloads');
  const profDir = path.join(realDir, 'profile');
  fs.mkdirSync(dlDir, {recursive: true});
  fs.mkdirSync(profDir, {recursive: true});

  const chrome = spawn(browserBin, [
    '--headless=new', '--no-sandbox', '--disable-gpu', '--disable-dev-shm-usage',
    '--user-data-dir=' + profDir, '--remote-debugging-pipe', 'about:blank'
  ], {stdio: ['ignore', 'ignore', 'pipe', 'pipe', 'pipe']});

  const outPipe = chrome.stdio[3], inPipe = chrome.stdio[4];
  let buf = Buffer.alloc(0), id = 0;
  const pending = new Map(), listeners = [];
  inPipe.on('data', chunk => {
    buf = Buffer.concat([buf, chunk]);
    let idx;
    while ((idx = buf.indexOf(0)) !== -1) {
      const msg = JSON.parse(buf.slice(0, idx).toString('utf8'));
      buf = buf.slice(idx + 1);
      if (msg.id && pending.has(msg.id)) {
        const fn = pending.get(msg.id);
        pending.delete(msg.id);
        fn(msg);
      } else {
        listeners.forEach(fn => fn(msg));
      }
    }
  });
  const send = (method, params = {}, sessionId) => new Promise((res, rej) => {
    const cid = ++id;
    const t = setTimeout(() => rej(new Error('CDP timeout: ' + method)), 15000);
    pending.set(cid, m => {
      clearTimeout(t);
      if (m.error) rej(new Error(JSON.stringify(m.error)));
      else res(m.result);
    });
    outPipe.write(JSON.stringify(sessionId ? {id: cid, method, params, sessionId} : {id: cid, method, params}) + '\0');
  });
  const waitDownload = ext => new Promise((res, rej) => {
    const t = setTimeout(() => rej(new Error('download timeout .' + ext)), 15000);
    let suggested = '';
    const fn = msg => {
      if (msg.method === 'Browser.downloadWillBegin') suggested = msg.params.suggestedFilename || '';
      if (msg.method === 'Browser.downloadProgress' && msg.params.state === 'completed') {
        clearTimeout(t);
        listeners.splice(listeners.indexOf(fn), 1);
        if (!suggested.endsWith('.' + ext)) rej(new Error('unexpected filename: ' + suggested));
        res({suggested, filePath: msg.params.filePath || path.join(dlDir, suggested)});
      }
      if (msg.method === 'Browser.downloadProgress' && msg.params.state === 'canceled') {
        clearTimeout(t);
        listeners.splice(listeners.indexOf(fn), 1);
        rej(new Error('download canceled'));
      }
    };
    listeners.push(fn);
  });

  try {
    const ver = (await send('Browser.getVersion')).product;
    const targets = await send('Target.getTargets');
    const pageTarget = targets.targetInfos.find(t => t.type === 'page');
    const {sessionId} = await send('Target.attachToTarget', {targetId: pageTarget.targetId, flatten: true});
    await send('Browser.setDownloadBehavior', {behavior: 'allow', downloadPath: dlDir, eventsEnabled: true});
    await send('Page.enable', {}, sessionId);
    await send('Runtime.enable', {}, sessionId);
    await send('Page.navigate', {url}, sessionId);
    for (let i = 0; i < 40; i++) {
      const r = await send('Runtime.evaluate', {
        expression: 'document.readyState==="complete" && document.querySelectorAll("#pub-list summary").length > 0',
        returnByValue: true
      }, sessionId);
      if (r.result && r.result.value) break;
      await new Promise(r => setTimeout(r, 150));
    }

    // 1. Filter by credit code and download public CSV
    const dl1 = waitDownload('csv');
    const c1 = await send('Runtime.evaluate', {
      expression: `(() => {
        const el = document.querySelector('#pub-kw');
        el.value = ${JSON.stringify(cc)};
        el.dispatchEvent(new Event('input', {bubbles: true}));
        document.querySelector('button[onclick="publicCSV()"]').click();
        return document.querySelectorAll('#pub-list summary').length;
      })()`,
      returnByValue: true,
      userGesture: true
    }, sessionId);
    if (c1.result.value !== 1) throw new Error('expected 1 filtered public row, got ' + c1.result.value);
    const r1 = await dl1;
    console.log(ver, r1.suggested, r1.filePath);

    // 2. Switch to simulation, load 4 demo incremental records, and download Word report
    const c2 = await send('Runtime.evaluate', {
      expression: `(() => {
        document.querySelector('#mode-d').click();
        document.querySelectorAll('.tab-btn')[5].click();
        document.querySelector('button[onclick*="loadDemoIncrementalBatch"]').click();
        return document.querySelector('#kpi-strip').textContent;
      })()`,
      returnByValue: true,
      userGesture: true
    }, sessionId);
    if (!String(c2.result.value).includes('128 家')) throw new Error('expected 128 家 after demo import');
    const dl2 = waitDownload('docx');
    await send('Runtime.evaluate', {
      expression: `document.querySelector('button[onclick*="exportDiagnosisWordReport"]').click()`,
      returnByValue: true,
      userGesture: true
    }, sessionId);
    const r2 = await dl2;
    console.log(ver, r2.suggested, r2.filePath);

    fs.copyFileSync(r1.filePath, path.join(realDir, 'file.csv'));
    fs.copyFileSync(r2.filePath, path.join(realDir, 'file.docx'));
  } finally {
    await send('Browser.close').catch(() => {});
    await new Promise(r => {
      chrome.once('exit', r);
      setTimeout(() => { try { chrome.kill('SIGKILL'); } catch {} r(); }, 2000);
    });
  }
})().catch(e => { console.error(e); process.exitCode = 1; });
"""

with tempfile.TemporaryDirectory() as td:
    subprocess.run(
        [node_bin, "-", browser_bin, page.as_uri(), td, row["credit_code"]],
        input=js, text=True, check=True, timeout=60,
    )
    a, b = [Path(td) / ("file." + k) for k in ("csv", "docx")]
    with a.open(encoding="utf-8-sig", newline="") as f:
        items = list(csv.DictReader(f))
        assert len(items) == 1
        assert items[0]["信用代码"] == row["credit_code"]
        assert items[0]["补充依据"] == row["extra"]
        assert items[0]["身份依据"] == row["source"]
        assert items[0]["关联链接"] == row["proof_url"]
    with zipfile.ZipFile(b) as z:
        assert z.testzip() is None
        xml = z.read("word/document.xml").decode("utf8")
        assert "128 家" in xml and "173 对" in xml
        imgs = [z.read(x) for x in z.namelist() if x.endswith(".png")]
        assert len(imgs) == len(set(imgs)) == 3
        sizes = []
        for raw in imgs:
            pic = Image.open(io.BytesIO(raw)).convert("RGB")
            assert pic.width > 500 and pic.height > 140 and ImageStat.Stat(pic).stddev[0] > 5
            sizes.append((pic.size, round(ImageStat.Stat(pic).stddev[0], 2)))
    for f in (a, b):
        print(f.name, f.stat().st_size, hashlib.sha256(f.read_bytes()).hexdigest())
    print("DISK VERIFIED OK | images:", sizes, flush=True)
