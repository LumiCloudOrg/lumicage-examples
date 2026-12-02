// A copy of the patch LumiCloud's status agent applies (the agent's source is not public). It applies to
// benchmarks/sandbox/providers.ts of github.com/computesdk/benchmarks at
// 34c32581e4f3181cbe82799e238564642a6cbfd9; run.sh applies it.
// The changes to github.com/computesdk/benchmarks' benchmarks/sandbox/providers.ts the agent runs with (at 34c3258):
// - BENCH_SIZE (a ComputeSDK size class, e.g. md = 2 vCPU / 4 GiB): e2b, daytona and modal boot that size the way
//   ComputeSDK's adapters do (e2b: its csdk-node22-* team template; modal: cpu/memory; daytona: node:22 with cpu and
//   memory, without the adapter's disk);
// - otherwise each one's default: e2b BENCH_E2B_TEMPLATE (base), daytona its default snapshot when
//   BENCH_DAYTONA_SNAPSHOT=default, modal unchanged (node:22).
// Usage: node patch-benchmarks.mjs <path to providers.ts>. Fails when the file is not the one it knows.
import { readFileSync, writeFileSync } from 'node:fs'

const file = process.argv[2]
let s = readFileSync(file, 'utf8')
const swap = (from, to) => {
  if (!s.includes(from)) throw new Error(`${file}: not found: ${from}`)
  s = s.replace(from, to)
}
swap(
  "sandboxOptions: { templateId: 'base-8cpu-16gb', timeout: 600_000 },",
  "sandboxOptions: process.env.BENCH_SIZE ? { sizeClass: process.env.BENCH_SIZE as any, timeout: 600_000 } : { templateId: process.env.BENCH_E2B_TEMPLATE || 'base-8cpu-16gb', timeout: 600_000 },",
)
swap(
  "sandboxOptions: { autoStopInterval: 15, autoDeleteInterval: 0, snapshotId: 'daytona-8cpu-16gb' },",
  // Daytona: what its adapter's sizeClass does (node:22 with cpu and memory) but without the disk it adds (md: 20 GiB),
  // which a free-tier account may not have; the disk does not change how fast a sandbox starts.
  "sandboxOptions: { autoStopInterval: 15, autoDeleteInterval: 0, ...(process.env.BENCH_SIZE ? { image: 'node:22', resources: ({ sm: { cpu: 1, memory: 2 }, md: { cpu: 2, memory: 4 }, lg: { cpu: 4, memory: 8 } } as any)[process.env.BENCH_SIZE] } : process.env.BENCH_DAYTONA_SNAPSHOT === 'default' ? {} : { snapshotId: process.env.BENCH_DAYTONA_SNAPSHOT || 'daytona-8cpu-16gb' }) },",
)
swap(
  "createCompute: () => modal({ tokenId: process.env.MODAL_TOKEN_ID!, tokenSecret: process.env.MODAL_TOKEN_SECRET! }),\n  },",
  "createCompute: () => modal({ tokenId: process.env.MODAL_TOKEN_ID!, tokenSecret: process.env.MODAL_TOKEN_SECRET! }),\n    ...(process.env.BENCH_SIZE ? { sandboxOptions: { sizeClass: process.env.BENCH_SIZE as any } } : {}),\n  },",
)
writeFileSync(file, s)
console.log(`patched ${file}`)
