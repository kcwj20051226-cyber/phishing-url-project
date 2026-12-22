const { spawn } = require("node:child_process");
const { existsSync, readFileSync } = require("node:fs");
const path = require("node:path");

const [channel, profile, extension] = process.argv.slice(2);
const executableSuffix = channel === "msedge"
  ? "Microsoft/Edge/Application/msedge.exe"
  : "Google/Chrome/Application/chrome.exe";
const executable = [process.env.PROGRAMFILES, process.env["PROGRAMFILES(X86)"], process.env.LOCALAPPDATA]
  .filter(Boolean)
  .map((directory) => path.join(directory, executableSuffix))
  .find(existsSync);
if (!executable) throw new Error(`Cannot find installed browser: ${channel}`);

const browser = spawn(executable, [
  "--headless=new",
  "--no-first-run",
  "--no-default-browser-check",
  "--disable-background-networking",
  "--disable-component-update",
  "--disable-sync",
  "--remote-debugging-pipe",
  "--remote-debugging-port=0",
  "--enable-unsafe-extension-debugging",
  "--proxy-server=http://127.0.0.1:1",
  "--proxy-bypass-list=127.0.0.1;localhost",
  // Edge otherwise relaunches itself and drops the inherited DevTools pipe.
  ...(channel === "msedge" ? ["--edge-skip-compat-layer-relaunch"] : []),
  `--user-data-dir=${profile}`,
  "about:blank",
], {
  // Chromium's pipe protocol uses child file descriptors 3 and 4.
  windowsHide: true,
  stdio: ["ignore", "ignore", "inherit", "pipe", "pipe"],
});

const timeout = setTimeout(() => {
  console.error("Browser extension installation timed out");
  browser.kill();
}, 12000);
process.stdin.resume();
process.stdin.on("end", () => {
  browser.stdio[3].write(JSON.stringify({ id: 2, method: "Browser.close" }) + "\0");
  setTimeout(() => browser.kill(), 5000).unref();
});
browser.on("exit", (code) => process.exit(code ?? 1));
browser.stdio[3].on("error", (error) => {
  console.error(error.message);
  browser.kill();
});
let input = "";
browser.stdio[4].setEncoding("utf8");
browser.stdio[4].on("data", (chunk) => {
  input += chunk;
  let end;
  while ((end = input.indexOf("\0")) !== -1) {
    const message = JSON.parse(input.slice(0, end));
    input = input.slice(end + 1);
    if (message.id !== 1) continue;
    clearTimeout(timeout);
    if (message.error) {
      console.error(message.error.message);
      browser.kill();
      return;
    }
    const [port] = readFileSync(path.join(profile, "DevToolsActivePort"), "utf8").split(/\r?\n/);
    console.log(JSON.stringify({ endpoint: `http://127.0.0.1:${port}`, id: message.result.id }));
  }
});
browser.stdio[3].write(JSON.stringify({
  id: 1, method: "Extensions.loadUnpacked", params: { path: extension },
}) + "\0");
