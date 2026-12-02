// The same statistics as LumiCloud's status page, which computes them the way ComputeSDK's benchmarks do
// (github.com/computesdk/benchmarks packages/benchsdk-runner/src/scoring.ts and benchmarks/src/util/stats.ts at 34c3258).
//   node stats.mjs < out.json
//   node stats.mjs --runs [--days N]
import { parseArgs } from "node:util"

const ceilingMs = 10_000
const weights = { median: 0.6, p95: 0.25, p99: 0.15 }
const trim = 0.05

function percentile(sorted, p) {
  const k = Math.max(0, Math.ceil((p / 100) * sorted.length) - 1)
  return sorted[Math.min(k, sorted.length - 1)]
}

export function stats(r) {
  const ok = r.samples.length
  if (!ok || !r.iterations) return { ok, median: null, p95: null, p99: null, score: 0 }
  const sorted = [...r.samples].sort((a, b) => a - b)
  const cut = Math.floor(sorted.length * trim)
  const t = cut > 0 && sorted.length - 2 * cut > 0 ? sorted.slice(cut, sorted.length - cut) : sorted
  const mid = Math.floor(t.length / 2)
  const median = t.length % 2 === 0 ? (t[mid - 1] + t[mid]) / 2 : t[mid]
  const p95 = percentile(t, 95)
  const p99 = percentile(t, 99)
  const metric = (v) => 100 * (1 - Math.min(v, ceilingMs) / ceilingMs)
  const timing = weights.median * metric(median) + weights.p95 * metric(p95) + weights.p99 * metric(p99)
  return { ok, median, p95, p99, score: Math.round(timing * (ok / r.iterations) * 100) / 100 }
}

const ms = (v) => (v === null ? "-" : `${v.toFixed(1)} ms`)
const timings = (samples) => stats({ iterations: samples.length, samples })

function summary(input) {
  const samples = Array.isArray(input.samples) ? input.samples : []
  const iterations = Number.isInteger(input.iterations) ? input.iterations : samples.length
  const s = stats({ iterations, samples })
  const label = [input.workload ?? "tti", input.provider, input.template].filter(Boolean).join(" ")
  console.log(`${label}: ${s.ok}/${iterations} ok, median ${ms(s.median)}, p95 ${ms(s.p95)}, p99 ${ms(s.p99)}, score ${s.score}`)
  if (Array.isArray(input.pauseMs)) {
    const p = timings(input.pauseMs)
    console.log(`pause: median ${ms(p.median)}, p95 ${ms(p.p95)}, p99 ${ms(p.p99)}`)
  }
  if (Array.isArray(input.connectMs)) {
    const c = timings(input.connectMs)
    console.log(`resume call: median ${ms(c.median)}, p95 ${ms(c.p95)}, p99 ${ms(c.p99)}`)
  }
  const errors = Array.isArray(input.errors) ? input.errors : []
  if (errors.length) {
    console.log("errors:")
    const counts = new Map()
    for (const e of errors) counts.set(e, (counts.get(e) ?? 0) + 1)
    for (const [error, count] of [...counts].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]))) console.log(`  ${count} × ${error}`)
  }
}

const order = (list, v) => {
  const i = list.indexOf(v)
  return i === -1 ? list.length : i
}

async function runs(days) {
  const url = new URL("https://status.lumicloud.uk/api/bench/runs.json")
  if (days !== undefined) url.searchParams.set("days", String(days))
  const response = await fetch(url)
  if (!response.ok) throw new Error(`${url}: HTTP ${response.status}`)
  const body = await response.json()
  const latest = new Map()
  for (const r of body.runs ?? []) {
    const workload = r.workload ?? (String(r.tool ?? "").includes("resume") ? "resume" : "tti")
    const row = { ...r, workload }
    const key = [workload, r.region, r.provider, r.spec].join("\0")
    if (!latest.has(key) || r.started_at > latest.get(key).started_at) latest.set(key, row)
  }
  const rows = [...latest.values()].sort((a, b) =>
    a.workload.localeCompare(b.workload) ||
    order(["default", "md"], a.spec) - order(["default", "md"], b.spec) ||
    order(["sg", "us-central"], a.region) - order(["sg", "us-central"], b.region) ||
    order(["lumibox", "e2b", "daytona", "modal"], a.provider) - order(["lumibox", "e2b", "daytona", "modal"], b.provider) ||
    String(a.provider).localeCompare(String(b.provider)),
  )
  const table = [["workload", "region", "provider", "spec", "template", "started", "median", "p95", "p99", "ok"]]
  for (const r of rows) {
    const started = new Date(r.started_at * 1000).toISOString().slice(0, 16).replace("T", " ")
    const cell = (v) => (v === null || v === undefined ? "-" : v.toFixed(1))
    table.push([
      String(r.workload ?? ""), String(r.region ?? ""), String(r.provider ?? ""), String(r.spec ?? ""), String(r.template ?? ""),
      started, cell(r.median), cell(r.p95), cell(r.p99), `${r.ok}/${r.iterations}`,
    ])
  }
  const widths = table[0].map((_, c) => Math.max(...table.map((row) => row[c].length)))
  for (const row of table) console.log(row.map((v, c) => v.padEnd(widths[c])).join("  ").trimEnd())
}

async function stdin() {
  let text = ""
  for await (const chunk of process.stdin) text += chunk
  return JSON.parse(text)
}

async function main() {
  let args
  try {
    args = parseArgs({
      strict: true,
      allowPositionals: false,
      options: {
        runs: { type: "boolean", default: false },
        days: { type: "string" },
      },
    })
    if (args.values.days !== undefined && !args.values.runs) throw new Error("--days needs --runs")
  } catch (e) {
    console.error(`${e.message}\nusage: node stats.mjs [--runs [--days N]]`)
    process.exit(2)
  }
  if (args.values.runs) {
    let days
    if (args.values.days !== undefined) {
      if (!/^\d+$/.test(args.values.days) || Number(args.values.days) < 1 || Number(args.values.days) > 365) {
        console.error("days: an integer from 1 to 365")
        process.exit(2)
      }
      days = Number(args.values.days)
    }
    await runs(days)
    return
  }
  summary(await stdin())
}

if (import.meta.main) await main()
