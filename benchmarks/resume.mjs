// Measure the first resume after a pause: write a nonce, pause, wait, connect again, run node -v, read the nonce back.
//   E2B_DOMAIN=lumicloud.dev E2B_API_KEY=... node resume.mjs [--template base] [--iterations 20] [--concurrency 1] [--timeout-ms 60000] [--wait-ms 30000]
// E2B_DOMAIN unset measures E2B's own service. Uses e2b 2.64.0: `sandbox.pause()` (POST /sandboxes/{id}/pause;
// `betaPause()` is its deprecated alias) and `Sandbox.connect(id)`, which resumes a paused sandbox
// (POST /v2/sandboxes/{id}/connect).
import { randomUUID } from "node:crypto"
import { parseArgs } from "node:util"
import { Sandbox } from "e2b"

const usage = "usage: node resume.mjs [--template base] [--iterations 20] [--concurrency 1] [--timeout-ms 60000] [--wait-ms 30000]"
const file = "/home/user/resume-nonce.txt"

const round = (n) => Math.round(n * 10) / 10
const oneLine = (s) => String(s).replace(/\s+/g, " ").trim()

function errorLine(step, e) {
  const message = oneLine(e instanceof Error ? e.message : e)
  const line = message.startsWith(`${step}: `) ? message : `${step}: ${message || "failed"}`
  return line.slice(0, 200)
}

async function timed(step, timeout, fn) {
  let timer
  try {
    return await Promise.race([
      fn(),
      new Promise((_, reject) => {
        timer = setTimeout(() => reject(new Error(`${step}: timed out after ${timeout} ms`)), timeout)
      }),
    ])
  } catch (e) {
    throw new Error(errorLine(step, e))
  } finally {
    clearTimeout(timer)
  }
}

function parse(argv) {
  let args
  try {
    args = parseArgs({
      args: argv,
      strict: true,
      allowPositionals: false,
      options: {
        template: { type: "string", default: "base" },
        iterations: { type: "string", default: "20" },
        concurrency: { type: "string", default: "1" },
        "timeout-ms": { type: "string", default: "60000" },
        "wait-ms": { type: "string", default: "30000" },
      },
    })
  } catch (e) {
    throw new Error(e.message)
  }
  const integer = (name, value, min, max) => {
    if (!/^\d+$/.test(value)) throw new Error(`${name}: an integer from ${min} to ${max}`)
    const n = Number(value)
    if (n < min || n > max) throw new Error(`${name}: an integer from ${min} to ${max}`)
    return n
  }
  const template = args.values.template
  if (!template) throw new Error("template: a non-empty string")
  return {
    template,
    iterations: integer("iterations", args.values.iterations, 1, 2000),
    concurrency: integer("concurrency", args.values.concurrency, 1, 1000),
    timeout: integer("timeout-ms", args.values["timeout-ms"], 1000, Number.MAX_SAFE_INTEGER),
    wait: integer("wait-ms", args.values["wait-ms"], 0, 3_600_000),
  }
}

async function iteration(template, timeout, wait, live) {
  let id
  let step = "create"
  try {
    let sandbox
    try {
      sandbox = await Sandbox.create(template, {
        timeoutMs: 600_000,
        metadata: { workload: "resume" },
        requestTimeoutMs: timeout,
      })
    } catch (e) {
      throw new Error(errorLine("create", e))
    }
    id = sandbox.sandboxId
    live.add(id)

    const nonce = randomUUID()
    step = "write"
    await timed("write", timeout, () => sandbox.files.write(file, nonce, { requestTimeoutMs: timeout }))

    step = "pause"
    const pauseStart = performance.now()
    const paused = await timed("pause", timeout, () => sandbox.pause({ requestTimeoutMs: timeout }))
    const pauseMs = round(performance.now() - pauseStart)
    if (!paused) throw new Error("pause: the sandbox was not running")
    // An agent's sandbox stays paused between its turns; resuming the instant a pause returns measures something else.
    await new Promise((resolve) => setTimeout(resolve, wait))

    step = "resume"
    const start = performance.now()
    const resumed = await timed("resume", timeout, () =>
      Sandbox.connect(id, { timeoutMs: 600_000, requestTimeoutMs: timeout }),
    )
    const connectMs = round(performance.now() - start)
    step = "command"
    const result = await timed("command", timeout, () => resumed.commands.run("node -v", { requestTimeoutMs: timeout }))
    if (result.exitCode !== 0) throw new Error(`command: exited with ${result.exitCode}`)
    const sample = round(performance.now() - start)

    step = "read"
    const read = await timed("read", timeout, () => resumed.files.read(file, { requestTimeoutMs: timeout }))
    if (read !== nonce) throw new Error("read: the file does not hold the nonce")

    return { sample, pauseMs, connectMs }
  } catch (e) {
    const message = oneLine(e instanceof Error ? e.message : e)
    return { error: (message.startsWith(`${step}: `) ? message : errorLine(step, e)).slice(0, 200) }
  } finally {
    if (id) {
      try {
        await Sandbox.kill(id, { requestTimeoutMs: timeout })
      } catch (e) {
        console.error(`kill ${id}: ${oneLine(e instanceof Error ? e.message : e)}`)
      }
      live.delete(id)
    }
  }
}

export async function main() {
  let cfg
  try {
    cfg = parse(process.argv.slice(2))
  } catch (e) {
    console.error(`${e.message}\n${usage}`)
    process.exit(2)
  }
  if (!process.env.E2B_API_KEY) {
    console.error(`E2B_API_KEY is required\n${usage}`)
    process.exit(2)
  }

  const started_at = Math.floor(Date.now() / 1000)
  const live = new Set()
  const results = Array(cfg.iterations)
  let next = 0
  let stopping = false

  const stop = async () => {
    if (stopping) return
    stopping = true
    await Promise.allSettled([...live].map((id) => Sandbox.kill(id, { requestTimeoutMs: cfg.timeout })))
    process.exit(130)
  }
  process.on("SIGINT", stop)
  process.on("SIGTERM", stop)

  async function worker() {
    while (!stopping) {
      const index = next
      next += 1
      if (index >= cfg.iterations) return
      const out = await iteration(cfg.template, cfg.timeout, cfg.wait, live)
      results[index] = out
      const n = index + 1
      if (out.error) console.error(`resume ${cfg.template} #${n}: ${out.error}`)
      else console.error(`resume ${cfg.template} #${n}: ${out.sample.toFixed(1)} ms (pause ${out.pauseMs.toFixed(1)} ms)`)
    }
  }

  await Promise.all(Array.from({ length: Math.min(cfg.concurrency, cfg.iterations) }, () => worker()))

  const good = results.flatMap((r) => (r && !r.error ? [r] : []))
  const errors = results.flatMap((r) => (r && r.error ? [r.error] : []))
  console.log(JSON.stringify({
    workload: "resume",
    tool: "LumiCloudOrg/lumibox-examples benchmarks/resume.mjs",
    template: cfg.template,
    started_at,
    iterations: cfg.iterations,
    concurrency: cfg.concurrency,
    waitMs: cfg.wait,
    samples: good.map((r) => r.sample),
    errors,
    pauseMs: good.map((r) => r.pauseMs),
    connectMs: good.map((r) => r.connectMs),
  }))
}

if (import.meta.main) await main()
