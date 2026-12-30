// Controller only. A single ephemeral key per job, in memory, never sent to the VM.
const net = require("node:net"),
  fs = require("node:fs"),
  crypto = require("node:crypto"),
  cp = require("node:child_process");
const [action, job, ip, arg] = process.argv.slice(2);
if (!/^job-[a-f0-9]{16}$/.test(job)) process.exit(2);
const root = process.env.XDG_STATE_HOME?.startsWith("/")
  ? process.env.XDG_STATE_HOME
  : process.env.HOME + "/.local/state";
const dir = root + "/boat-pool/jobs/" + job;
const socket = dir + "/worker.sock";
process.umask(0o077);
if (
  !root.startsWith("/") ||
  Buffer.byteLength(socket) > 101 ||
  fs.statSync(dir).mode & 63
)
  process.exit(2);
if (action === "launch") {
  // The operating system may leave a socket file after a crash. Never replace a live listener.
  function start() {
    const p = cp.spawn(process.execPath, [__filename, "hold", job, ip], {
      detached: true,
      stdio: ["ignore", "pipe", "ignore"],
      env: {
        HOME: process.env.HOME,
        XDG_STATE_HOME: root,
        PATH: process.env.PATH,
      },
    });
    p.stdout.pipe(process.stdout);
    p.unref();
  }
  if (!fs.existsSync(socket)) start();
  else {
    const st = fs.lstatSync(socket);
    if (!st.isSocket() || st.uid !== process.getuid()) process.exit(2);
    const check = net.createConnection(socket, () => check.end());
    check.on("error", (e) => {
      if (e.code !== "ECONNREFUSED") process.exit(2);
      if (fs.lstatSync(socket).ino !== st.ino) process.exit(2);
      fs.unlinkSync(socket);
      start();
    });
  }
} else if (action === "hold") {
  if (
    net.isIP(ip) !== 4 ||
    !/^100\.(?:6[4-9]|[7-9]\d|1[01]\d|12[0-7])\./.test(ip)
  )
    process.exit(2);
  const key = crypto.generateKeyPairSync("ed25519");
  let conn,
    ready = false,
    active,
    last = Date.now(),
    count = 0,
    stopped = false;
  function end() {
    if (stopped) return;
    stopped = true;
    if (conn) conn.destroy();
    server.close();
    process.exit(0);
  }
  const server = net.createServer({ allowHalfOpen: true }, (local) => {
    local.on("error", () => {});
    local.setTimeout(620000, () => local.destroy());
    let req = "";
    local.on("data", (d) => {
      req += d;
      if (req.length > 100) local.destroy();
    });
    local.on("end", () => {
      if (req === "stop") {
        local.end("ok", end);
        return;
      }
      if (req === "status") {
        local.end(JSON.stringify({ ready, count }));
        return;
      }
      if (
        !ready ||
        active ||
        !/^(activity|patch|digest|read [0-9]{1,12})$/.test(req)
      ) {
        local.end();
        return;
      }
      active = local;
      last = Date.now();
      conn.write(req + "\n");
    });
  });
  server.on("error", () => process.exit(2));
  server.listen(socket, () => {
    process.stdout.end(
      key.publicKey.export({ type: "spki", format: "der" }).toString("base64"),
    );
    dial();
  });
  function dial() {
    let input = "",
      auth = false;
    const c = (conn = net.createConnection({ host: ip, port: 3774 }));
    c.setNoDelay(true);
    c.setKeepAlive(true, 15000);
    c.setTimeout(2500, () => c.destroy());
    c.on("error", () => {});
    c.on("close", () => {
      if (ready || Date.now() - last > 45000) end();
      else setTimeout(dial, 300);
    });
    c.on("data", (d) => {
      input += d.toString();
      if (input.length > 1200000) return c.destroy();
      if (!input.endsWith("\n")) return;
      const msg = input.slice(0, -1);
      input = "";
      if (!auth) {
        if (!/^[a-f0-9]{64}$/.test(msg)) return c.destroy();
        auth = true;
        c.write(
          crypto
            .sign(
              null,
              Buffer.from("vm-pool-v1:" + job + ":" + msg),
              key.privateKey,
            )
            .toString("base64") + "\n",
        );
        return;
      }
      if (!ready) {
        if (msg !== "ready") return c.destroy();
        c.setTimeout(0);
        ready = true;
        return;
      }
      if (!active) return c.destroy();
      active.end(msg);
      active = undefined;
      count++;
      last = Date.now();
    });
  }
  setInterval(() => {
    if (!fs.existsSync(socket)) return end();
    if (ready && !active && Date.now() - last > 90000) {
      try {
        const j = JSON.parse(fs.readFileSync(dir + "/job.json", "utf8"));
        if (
          j.job !== job ||
          ["closed", "paused", "parking", "releasing"].includes(j.phase)
        )
          return end();
        active = { end: () => {} };
        last = Date.now();
        conn.write("ping\n");
      } catch {
        end();
      }
    }
    if (Date.now() - last > 650000) end();
  }, 15000);
  process.on("SIGTERM", end);
} else {
  const c = net.createConnection(socket);
  c.on("error", () => process.exit(1));
  c.on("connect", () => c.end(action === "read" ? "read " + arg : action));
  c.on("data", (d) => process.stdout.write(d));
  c.setTimeout(action === "stop" || action === "status" ? 1000 : 610000, () =>
    process.exit(1),
  );
}
