# LumiCage benchmarks

The workloads behind [lumicage.com/benchmarks](https://lumicage.com/benchmarks), and the commands that reproduce them. LumiCage's status agent runs the TTI workload daily from Singapore (AWS ap-southeast-1) and US Central (GCE us-central1).

## What is measured

**TTI** is ComputeSDK's sandbox time-to-interactive workload (`benchmarks/sandbox/tti.bench.ts` of [computesdk/benchmarks](https://github.com/computesdk/benchmarks)): create a sandbox through the first `node -v` exiting 0. Destroy is excluded. Each iteration uses a fresh sandbox. The status agent runs 100 iterations at concurrency 10.

**Resume** is `resume.mjs` in this directory; Each iteration uses a fresh sandbox, so every sample is the first resume after a pause: create it, write a random nonce to `/home/user/resume-nonce.txt`, pause it, leave it paused for `--wait-ms` (default 30 s, the gap between an agent's turns; resuming the instant a pause returns would measure the end of the pause too), connect to it (which resumes it), run `node -v`, and read the file back. The sample is the time from the resume call until `node -v` exits 0. The pause is timed separately and reported in `pauseMs`, and the resume call alone (until `connect` returns) in `connectMs`; an iteration fails when the file does not hold the nonce. The defaults are 20 iterations at concurrency 1, a 30 second wait while paused, and a 60 second timeout on each step.

The same resume script and the same SDK (e2b 2.64.0) run against LumiCage and E2B, because both serve the same API; only `E2B_DOMAIN` and `E2B_API_KEY` differ. The workload runs against LumiCage and E2B only.

## Sizes

`default` is what each provider boots when nothing is chosen: LumiCage `base`, E2B `base`, Daytona's default snapshot, Modal `node:22`.

`md` is ComputeSDK's standard size md, 2 vCPU / 4 GiB: LumiCage and E2B `csdk-node22-2cpu-4gb`, Modal `node:22` with 2 CPU / 4 GiB. Daytona runs the default size only; its free tier holds only two md sandboxes at once.

Upstream ComputeSDK boots E2B `base-8cpu-16gb` and Daytona snapshot `daytona-8cpu-16gb`. The patch in `computesdk/patch-benchmarks.mjs` chooses the sizes above instead.

ComputeSDK's e2b adapter (`@computesdk/e2b` 1.7.77) maps size class md to the team template named `csdk-node22-2cpu-4gb`. ComputeSDK provisions that template per account, outside its repository. To run md on your own E2B team, build it once the way ComputeSDK's `build-e2b-template.ts` does its 8 vCPU tier:

```js
import { Template } from "e2b"
await Template.build(Template().fromImage("node:22"), "csdk-node22-2cpu-4gb", { cpuCount: 2, memoryMB: 4096 })
```

## Statistics

`stats.mjs` computes the statistics the way ComputeSDK's benchmarks do: 5% trimmed from each end when enough samples remain, median and nearest-rank p95/p99 of the trimmed samples, and a score of 100 × (1 − min(value, 10 s) / 10 s), weighted 0.6 / 0.25 / 0.15 over median / p95 / p99 and multiplied by the share of iterations that succeeded. Failed iterations are excluded from the samples and counted in the score.

## Reproduce

Requirements: Node.js 24 or later, git, and corepack (pnpm).

```sh
cd benchmarks
npm install
```

Resume on LumiCage:

```sh
E2B_DOMAIN=lumicage.dev E2B_API_KEY=<your LumiCage key> node resume.mjs | node stats.mjs
E2B_DOMAIN=lumicage.dev E2B_API_KEY=<your LumiCage key> node resume.mjs --template csdk-node22-2cpu-4gb | node stats.mjs
```

Resume on E2B (`E2B_DOMAIN` unset):

```sh
E2B_API_KEY=<your E2B key> node resume.mjs | node stats.mjs
E2B_API_KEY=<your E2B key> node resume.mjs --template csdk-node22-2cpu-4gb | node stats.mjs
```

Options: `--template base`, `--iterations 20`, `--concurrency 1`, `--timeout-ms 60000`.

TTI, with the same provider variables the status agent uses:

```sh
LUMIBOX_API_KEY=<your LumiCage key> computesdk/run.sh lumibox | node stats.mjs
E2B_API_KEY=<your E2B key> computesdk/run.sh e2b | node stats.mjs
DAYTONA_API_KEY=<your Daytona key> computesdk/run.sh daytona | node stats.mjs
MODAL_TOKEN_ID=<id> MODAL_TOKEN_SECRET=<secret> computesdk/run.sh modal | node stats.mjs
```

Use the second argument `md` for the md size (`daytona` has no md run), `--iterations N` and `--concurrency N` to change the defaults of 100 and 10. `LUMIBOX_DOMAIN` defaults to `lumicloud.dev`.

The first TTI run clones `computesdk/benchmarks` at commit `34c32581e4f3181cbe82799e238564642a6cbfd9` into `computesdk/checkout`, applies the patch, and builds the packages. Later runs reuse the checkout.

## Raw data

The status API returns the runs:

- <https://status.lumicage.com/api/bench/runs.json> (`?days=N`, 1–365, default 30)
- `https://status.lumicage.com/api/bench/runs/<id>.json` (adds `samples`)

Print the latest run per workload, region, provider and size as a table:

```sh
node stats.mjs --runs
node stats.mjs --runs --days 3
```

## Disclosure

LumiCloud operates LumiCage and runs these benchmarks against itself and the other providers. The workloads and the raw samples are public so the numbers can be checked.
