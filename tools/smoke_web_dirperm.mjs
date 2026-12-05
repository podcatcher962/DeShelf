/* 卷帙 DeShelf Web — 输出文件夹写盘权限（Edge headless + CDP，零 npm 依赖）
 *
 * 复现并守住 v1.6.0 那个 bug：选好输出文件夹后导出，每本都失败
 *   Failed to execute 'getFileHandle' on 'FileSystemDirectoryHandle':
 *   The request is not allowed by the user agent or the platform in the current context.
 * 原因是 runExport 直接拿 St.saveDir 去 getFileHandle，从没确认过写入权限
 * （刷新后从 IndexedDB 恢复的句柄是 prompt 态）。
 *
 * 这里用假的 showDirectoryPicker 造出四种句柄状态，走真实按钮路径：
 *   ① granted             → 写进文件夹
 *   ② prompt → 可授权      → 当场 requestPermission 后写进文件夹
 *   ③ prompt → 要不到      → 降级为浏览器下载，不抛错
 *   ④ denied              → 降级为浏览器下载，并说清原因
 * 用法: node tools/smoke_web_dirperm.mjs
 */
import { spawn } from "node:child_process";
import fs from "node:fs";
import path from "node:path";

const EDGE = "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe";
const FILE_URL = "file:///" + path.resolve("web/DeShelf.html").replace(/\\/g, "/");
const PORT = 9347;
const PROFILE = path.join(process.env.TEMP || "/tmp", "deshelf_dirperm_" + Date.now());

const results = [];
function ok(name, cond, extra) {
  if (cond) { results.push("✓ " + name); console.log("  ✓ " + name); }
  else { results.push("✗ " + name + (extra !== undefined ? "  | " + extra : "")); console.error("  ✗ FAIL: " + name + (extra !== undefined ? " | " + extra : "")); }
}

/* 注入到页面：假的 showDirectoryPicker + 可拨的权限状态 */
const MOCK = String.raw`
window.__mock = { dir:null, req:0, pick:0 };
window.__dl = [];
(function(){
  class FakeDir {
    constructor(name){
      this.kind = "directory"; this.name = name;
      this.__files = new Map(); this.__perm = "granted"; this.__mode = "grant";
    }
    async queryPermission(){ return this.__perm; }
    async requestPermission(){
      window.__mock.req++;
      if (this.__mode === "grant") { this.__perm = "granted"; return "granted"; }
      throw new DOMException("The request is not allowed by the user agent or the platform in the current context.", "NotAllowedError");
    }
    async getFileHandle(name, opt){
      if (this.__perm !== "granted")
        throw new DOMException("The request is not allowed by the user agent or the platform in the current context.", "NotAllowedError");
      const self = this;
      if (!this.__files.has(name)) {
        if (!(opt && opt.create))
          throw new DOMException("A requested file or directory could not be found.", "NotFoundError");
        this.__files.set(name, []);
      }
      return {
        kind: "file", name: name,
        async createWritable(){
          const buf = [];
          return { async write(d){ buf.push(d); }, async close(){ self.__files.set(name, buf); } };
        },
        async getFile(){ return new File(self.__files.get(name) || [], name); }
      };
    }
    async *values(){}
  }
  window.showDirectoryPicker = async function(){
    window.__mock.pick++;
    window.__mock.dir = new FakeDir("导出测试夹");
    return window.__mock.dir;
  };
})();
`;

const args = ["--headless=new", "--disable-gpu", "--no-first-run", "--no-default-browser-check",
  "--disable-extensions", "--remote-debugging-port=" + PORT, "--user-data-dir=" + PROFILE, "about:blank"];
const edge = spawn(EDGE, args, { stdio: "ignore" });

function sleep(ms) { return new Promise(r => setTimeout(r, ms)); }
async function waitFor(url, tries = 60) {
  for (let i = 0; i < tries; i++) {
    try { const r = await fetch(url); if (r.ok) return true; } catch (_) {}
    await sleep(500);
  }
  return false;
}

try {
  if (!(await waitFor("http://127.0.0.1:" + PORT + "/json/version"))) throw new Error("CDP 端口未就绪");
  const put = await fetch("http://127.0.0.1:" + PORT + "/json/new?about:blank", { method: "PUT" });
  const target = await put.json();
  const ws = new WebSocket(target.webSocketDebuggerUrl);
  await new Promise((res, rej) => { ws.onopen = res; ws.onerror = rej; });

  let seq = 0; const pend = new Map(); const errors = [];
  ws.onmessage = ev => {
    const m = JSON.parse(ev.data);
    if (m.id && pend.has(m.id)) { pend.get(m.id)(m); pend.delete(m.id); }
    else if (m.method === "Runtime.exceptionThrown") {
      const d = m.params.exceptionDetails;
      errors.push("exception: " + (d.exception ? d.exception.description : d.text));
    } else if (m.method === "Log.entryAdded" && m.params.entry.level === "error") {
      const txt = m.params.entry.text || "";
      if (/busuanzi|ibruce/i.test(txt) || /busuanzi|ibruce/i.test(m.params.entry.url || "")) return;
      if (/Failed to load resource/i.test(txt) &&
          /ERR_FILE_NOT_FOUND|ERR_NAME_NOT_RESOLVED|ERR_INTERNET_DISCONNECTED|ERR_CONNECTION/i.test(txt)) return;
      errors.push("console.error: " + txt);
    }
  };
  function send(method, params = {}) {
    return new Promise(res => { const i = ++seq; pend.set(i, res); ws.send(JSON.stringify({ id: i, method, params })); });
  }
  async function evalv(expression) {
    const r = await send("Runtime.evaluate", { expression, awaitPromise: true, returnByValue: true });
    if (r.result && r.result.exceptionDetails) {
      return { err: r.result.exceptionDetails.exception ? r.result.exceptionDetails.exception.description : r.result.exceptionDetails.text };
    }
    return { val: r.result && r.result.result ? r.result.result.value : undefined };
  }

  await send("Runtime.enable");
  await send("Log.enable");
  await send("Page.enable");
  await send("Page.addScriptToEvaluateOnNewDocument", { source: MOCK });
  await send("Page.navigate", { url: FILE_URL });
  await sleep(2500);

  // 0. 假选择器已就位、下载被拦下来计数
  let r = await evalv(`(async () => {
    window.dlBytes = function(n){ window.__dl.push(n); };
    return { canDir: document.getElementById('btnSaveDir').className.indexOf('hidden') < 0,
             hint: document.getElementById('dirHint').textContent };
  })()`);
  ok("目录模式按钮可见", r.val && r.val.canDir === true, JSON.stringify(r.err || r.val));
  ok("未选文件夹时提示走下载", r.val && /下载/.test(r.val.hint), JSON.stringify(r.val));

  // 1. 入库一本，准备导出
  const bookText = "书名：《导出权限测试》\n作者：测试君\n\n第一章 起\n正文甲。\n\n第二章 承\n正文乙。\n";
  r = await evalv(`(async () => {
    const f = new File([${JSON.stringify(bookText)}], "导出权限测试.txt", {type:"text/plain"});
    await window.dropFilesToLib([f], false);
    await new Promise(r2=>setTimeout(r2,800));
    window.goStep(3);
    document.getElementById('fmtEpub').checked = true;
    document.getElementById('fmtTxt').checked = false;
    document.getElementById('fmtSplit').checked = false;
    document.getElementById('optSkipDup').checked = false;
    document.getElementById('optInplace').checked = false;
    return { rows: document.querySelectorAll('#libTbl tr').length - 1,
             hint: document.getElementById('dirHint').textContent };
  })()`);
  ok("书已入库", r.val && r.val.rows === 1, JSON.stringify(r.err || r.val));

  // 2. 选文件夹（假 picker 返回 granted 句柄）
  r = await evalv(`(async () => {
    document.getElementById('btnSaveDir').click();
    await new Promise(r2=>setTimeout(r2,300));
    return { pick: window.__mock.pick, perm: window.__mock.dir && window.__mock.dir.__perm,
             name: window.__mock.dir && window.__mock.dir.name,
             hint: document.getElementById('dirHint').textContent,
             msg: document.getElementById('outMsg').textContent };
  })()`);
  ok("选文件夹走 picker", r.val && r.val.pick === 1, JSON.stringify(r.err || r.val));
  ok("拿到 granted 句柄", r.val && r.val.perm === "granted", JSON.stringify(r.val));
  ok("面板显示输出文件夹名", r.val && /导出测试夹/.test(r.val.hint), JSON.stringify(r.val));

  // 顺带留一张导出页截图，确认新增的目录提示没把版面挤坏
  try {
    await sleep(300);
    const shot = await send("Page.captureScreenshot", { format: "png" });
    if (shot.result && shot.result.data) {
      fs.writeFileSync("web/_dir_shot.png", Buffer.from(shot.result.data, "base64"));
      console.log("  导出页截图已存 web/_dir_shot.png");
    }
  } catch (e) { console.error("截图失败:", e.message); }

  const runOnce = `(async () => {
    window.__dbg='';
    const dl0 = window.__dl.length;
    try { await window.runExport(); } catch(e){ window.__dbg=(e&&e.message)||String(e); }
    await new Promise(r2=>setTimeout(r2,600));
    const rows = document.querySelectorAll('#outTbl tr');
    return { out: document.getElementById('outMsg').textContent,
             st: rows[1] ? rows[1].children[1].textContent : '',
             files: Array.from((window.__mock.dir ? window.__mock.dir.__files.keys() : [])),
             dl: window.__dl.length - dl0, dlNames: window.__dl.slice(dl0),
             req: window.__mock.req, err: window.__dbg,
             log: document.getElementById('logBox').textContent.split('\\n').slice(-6).join(' | ') };
  })()`;

  // 3. ① granted：直接写进文件夹
  r = await evalv(runOnce);
  ok("① 授权正常时写进文件夹", r.val && r.val.files.some(n => /\.epub$/.test(n)),
     JSON.stringify(r.err || r.val));
  ok("① 成功 1 失败 0", r.val && /成功 1 · 失败 0/.test(r.val.out), JSON.stringify(r.val && r.val.out));
  ok("① 没有走下载", r.val && r.val.dl === 0, JSON.stringify(r.val && r.val.dlNames));
  ok("① 不出现 getFileHandle 报错", r.val && !/getFileHandle/.test(r.val.st), JSON.stringify(r.val && r.val.st));

  // 4. ② 权限掉了但能当场要回来（等价于刷新后从 IndexedDB 恢复的 prompt 态）
  await evalv(`(() => { const d=window.__mock.dir; d.__perm='prompt'; d.__mode='grant'; window.__mock.req=0; })()`);
  r = await evalv(runOnce);
  ok("② prompt 态当场请求授权", r.val && r.val.req >= 1, JSON.stringify(r.val && r.val.req));
  ok("② 授权后照旧写进文件夹", r.val && r.val.files.length >= 2 && r.val.dl === 0,
     JSON.stringify(r.val && {f:r.val.files, dl:r.val.dlNames}));
  ok("② 成功 1 失败 0", r.val && /成功 1 · 失败 0/.test(r.val.out), JSON.stringify(r.val && r.val.out));

  // 5. ③ 要不到授权：降级下载，不再每本抛 getFileHandle
  await evalv(`(() => { const d=window.__mock.dir; d.__perm='prompt'; d.__mode='throw'; window.__mock.req=0; })()`);
  r = await evalv(runOnce);
  ok("③ 要不到授权时改为下载", r.val && r.val.dl >= 1, JSON.stringify(r.val && {dl:r.val.dlNames, out:r.val.out}));
  ok("③ 提示里说清改为下载", r.val && /改为浏览器下载/.test(r.val.out), JSON.stringify(r.val && r.val.out));
  ok("③ 结果行不是报错", r.val && !/^✗/.test(r.val.st) && !/getFileHandle/.test(r.val.st),
     JSON.stringify(r.val && r.val.st));
  ok("③ 日志给出原因与补救", r.val && /确认/.test(r.val.log) && /重新选一次/.test(r.val.log),
     JSON.stringify(r.val && r.val.log));

  // 6. ④ 已拒绝：同样降级，但原因说「已拒绝」
  await evalv(`(() => { const d=window.__mock.dir; d.__perm='denied'; })()`);
  r = await evalv(runOnce);
  ok("④ 拒绝态也改为下载", r.val && r.val.dl >= 1, JSON.stringify(r.val && r.val.dlNames));
  ok("④ 日志点明已拒绝", r.val && /已拒绝/.test(r.val.log), JSON.stringify(r.val && r.val.log));

  // 7. ⑤ 写盘中途失败（权限在 runExport 之后才掉）：单本降级，不影响整批
  await evalv(`(() => { const d=window.__mock.dir; d.__perm='granted'; window.__mock.req=0; })()`);
  r = await evalv(`(async () => {
    const d = window.__mock.dir;
    const orig = d.getFileHandle.bind(d);
    let n = 0;
    d.getFileHandle = async function(name, opt){
      if (opt && opt.create && ++n === 1)
        throw new DOMException("The request is not allowed by the user agent or the platform in the current context.", "NotAllowedError");
      return orig(name, opt);
    };
    const dl0 = window.__dl.length;
    await window.runExport();
    await new Promise(r2=>setTimeout(r2,600));
    const rows = document.querySelectorAll('#outTbl tr');
    return { st: rows[1] ? rows[1].children[1].textContent : '',
             dl: window.__dl.length - dl0, out: document.getElementById('outMsg').textContent };
  })()`);
  ok("⑤ 单本写盘失败只降级这一本", r.val && r.val.dl === 1 && !/^✗/.test(r.val.st),
     JSON.stringify(r.err || r.val));
  ok("⑤ 整批仍算成功", r.val && /成功 1 · 失败 0/.test(r.val.out), JSON.stringify(r.val && r.val.out));

  // 8. 全程无未捕获异常
  ok("全程无 JS 运行时错误", errors.length === 0, errors.join(" | "));

  await send("Page.close");
  ws.close();
} catch (e) {
  console.error("运行失败：", e.message);
  process.exitCode = 1;
} finally {
  try { edge.kill(); } catch (_) {}
}
const failed = results.filter(x => x.startsWith("✗")).length;
console.log("\n写盘权限结果：" + (results.length - failed) + " 通过 / " + failed + " 失败");
process.exit(failed ? 1 : 0);
