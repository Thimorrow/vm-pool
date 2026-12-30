// Inlined as a fixed worker command. The only wire inputs are verbs and a block offset.
const net = require("node:net"),
  crypto = require("node:crypto"),
  cp = require("node:child_process"),
  fs = require("node:fs");
const [job, base, pub] = process.argv.slice(1);
if (!/^job-[a-f0-9]{16}$/.test(job) || !/^([a-f0-9]{40})$/.test(base))
  process.exit(2);
const home = process.env.HOME,
  ts = home + "/.local/boat-ts",
  bin = home + "/.local/bin/vm-pool-worker";
process.chdir(home);
const marker = home + "/.boat-pool/" + job + "/checkout";
const path = fs.readFileSync(marker, "utf8").trim();
const key = crypto.createPublicKey({
  key: Buffer.from(pub, "base64"),
  type: "spki",
  format: "der",
});
const env = {
  HOME: home,
  PATH: home + "/.local/bin:/usr/local/bin:/usr/bin:/bin",
  GIT_TERMINAL_PROMPT: "0",
  LANG: "C.UTF-8",
};
function serve(...args) {
  return (
    cp.spawnSync(
      ts + "/tailscale",
      ["--socket=" + ts + "/tailscaled.sock", "serve", ...args],
      { env, timeout: 6000, stdio: "ignore" },
    ).status === 0
  );
}
function invoke(verb, params) {
  const o = cp.spawnSync(
    bin,
    ["worker", verb, JSON.stringify({ job, ...params })],
    { env, encoding: "utf8", timeout: 570000, maxBuffer: 1200000 },
  );
  if (o.status !== 0) throw Error("worker");
  const data = JSON.parse(o.stdout);
  if (data.error) throw Error("worker");
  return data;
}
let taken = false,
  served = false;
function quit() {
  if (served) serve("--tcp=3774", "off");
  process.exit(0);
}
const pending = setTimeout(quit, 45000);
const server = net.createServer((c) => {
  if (taken) return c.destroy();
  const challenge = crypto.randomBytes(32).toString("hex");
  c.setTimeout(4000, () => c.destroy());
  c.setNoDelay(true);
  c.setKeepAlive(true, 15000);
  let auth = false,
    line = "";
  c.on("error", () => {});
  c.on("close", () => {
    if (auth) quit();
  });
  c.write(challenge + "\n");
  c.on("data", (d) => {
    line += d.toString();
    if (line.length > 120) return c.destroy();
    if (!line.endsWith("\n")) return;
    const op = line.slice(0, -1);
    line = "";
    if (!auth) {
      if (
        taken ||
        !crypto.verify(
          null,
          Buffer.from("vm-pool-v1:" + job + ":" + challenge),
          key,
          Buffer.from(op, "base64"),
        )
      )
        return c.destroy();
      auth = taken = true;
      server.close();
      clearTimeout(pending);
      c.setTimeout(730000);
      c.write("ready\n");
      return;
    }
    try {
      if (fs.readFileSync(marker, "utf8").trim() !== path) return c.destroy();
      let r;
      if (op === "ping") {
        c.write("{}\n");
        return;
      }
      if (op === "activity") r = invoke("activity", {});
      else if (op === "patch" || op === "digest") {
        r = invoke("patch", { path, base });
        if (op === "patch" && r.size)
          r.data = invoke("read", { offset: 0, length: 524288 }).data;
      } else if (/^read [0-9]{1,12}$/.test(op))
        r = invoke("read", { offset: Number(op.slice(5)), length: 524288 });
      else return c.destroy();
      c.write(JSON.stringify(r) + "\n");
    } catch {
      c.write('{"error":"worker operation failed"}\n');
    }
  });
});
server.on("error", () => process.exit(1));
server.listen(14774, "127.0.0.1", () => {
  served = serve("--bg", "--tcp=3774", "tcp://127.0.0.1:14774");
  if (!served) quit();
});
process.on("SIGTERM", quit);
