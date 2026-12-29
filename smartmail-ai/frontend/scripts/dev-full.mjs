import { spawn } from "node:child_process";
import fs from "node:fs";
import http from "node:http";
import net from "node:net";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const frontendDir = path.resolve(__dirname, "..");
const backendDir = path.resolve(frontendDir, "../backend");
const viteBin = path.join(frontendDir, "node_modules", "vite", "bin", "vite.js");

const BACKEND_HOST = "127.0.0.1";
const BACKEND_PORT = 8000;
const BIND_HOST = "0.0.0.0";

function resolveBackendPython() {
  const candidates = [
    path.join(backendDir, ".venv", "bin", "python"),
    path.join(backendDir, ".venv", "Scripts", "python.exe"),
  ];
  for (const candidate of candidates) {
    if (fs.existsSync(candidate)) {
      return candidate;
    }
  }
  return process.platform === "win32" ? "python" : "python3";
}

function isPortOpen(host, port, timeoutMs = 400) {
  return new Promise((resolve) => {
    const socket = net.createConnection({ host, port });
    const done = (result) => {
      socket.removeAllListeners();
      socket.destroy();
      resolve(result);
    };
    socket.setTimeout(timeoutMs);
    socket.once("connect", () => done(true));
    socket.once("timeout", () => done(false));
    socket.once("error", () => done(false));
  });
}

function isHealthReady(host, port, timeoutMs = 800) {
  return new Promise((resolve) => {
    const req = http.get(
      { host, port, path: "/api/v1/health", timeout: timeoutMs },
      (res) => {
        res.resume();
        resolve(res.statusCode === 200);
      }
    );
    req.on("timeout", () => {
      req.destroy();
      resolve(false);
    });
    req.on("error", () => resolve(false));
  });
}

async function waitForHealth(host, port, maxWaitMs = 25000) {
  const deadline = Date.now() + maxWaitMs;
  while (Date.now() < deadline) {
    if (await isHealthReady(host, port)) {
      return true;
    }
    await new Promise((resolve) => setTimeout(resolve, 300));
  }
  return false;
}

let backendProc = null;
let viteProc = null;
let shuttingDown = false;

function shutdown(exitCode = 0) {
  if (shuttingDown) return;
  shuttingDown = true;

  if (viteProc && !viteProc.killed) {
    viteProc.kill("SIGTERM");
  }
  if (backendProc && !backendProc.killed) {
    backendProc.kill("SIGTERM");
  }

  setTimeout(() => {
    if (viteProc && !viteProc.killed) {
      viteProc.kill("SIGKILL");
    }
    if (backendProc && !backendProc.killed) {
      backendProc.kill("SIGKILL");
    }
    process.exit(exitCode);
  }, 1500).unref();
}

process.on("SIGINT", () => shutdown(0));
process.on("SIGTERM", () => shutdown(0));

async function main() {
  const alreadyUp = await isPortOpen(BACKEND_HOST, BACKEND_PORT);

  if (alreadyUp) {
    console.log(
      `[smartmail-dev] Backend already running on http://${BACKEND_HOST}:${BACKEND_PORT} — reusing it.`
    );
  } else if (fs.existsSync(backendDir)) {
    const pythonExe = resolveBackendPython();
    console.log(
      `[smartmail-dev] Starting FastAPI backend using ${pythonExe}...`
    );
    backendProc = spawn(
      pythonExe,
      [
        "-m",
        "uvicorn",
        "app.main:app",
        "--reload",
        "--host",
        BIND_HOST,
        "--port",
        String(BACKEND_PORT),
      ],
      {
        cwd: backendDir,
        stdio: "inherit",
        env: { ...process.env },
      }
    );

    backendProc.on("error", (err) => {
      console.error(
        `[smartmail-dev] Failed to start backend process: ${err.message}`
      );
    });

    backendProc.on("exit", (code, signal) => {
      if (!shuttingDown && code !== 0 && code !== null) {
        console.error(
          `[smartmail-dev] Backend exited unexpectedly (code=${code}, signal=${signal}).`
        );
      }
    });

    const ready = await waitForHealth(BACKEND_HOST, BACKEND_PORT, 25000);
    if (ready) {
      console.log(
        `[smartmail-dev] Backend is ready on http://${BACKEND_HOST}:${BACKEND_PORT}`
      );
    } else {
      console.warn(
        `[smartmail-dev] Backend did not respond 200 on /api/v1/health within 25s; starting Vite anyway.`
      );
    }
  } else {
    console.warn(
      `[smartmail-dev] Backend directory not found at ${backendDir}; starting Vite only.`
    );
  }

  console.log("[smartmail-dev] Starting Vite frontend on http://localhost:5173 ...");
  viteProc = spawn(process.execPath, [viteBin], {
    cwd: frontendDir,
    stdio: "inherit",
    env: { ...process.env },
  });

  viteProc.on("exit", (code) => {
    shutdown(code ?? 0);
  });
}

main().catch((err) => {
  console.error("[smartmail-dev] Startup error:", err);
  shutdown(1);
});
