#!/bin/sh
# Run ComputeSDK's sandbox TTI benchmark the way LumiCloud's status agent does.
#   run.sh <lumibox|e2b|daytona|modal> [default|md] [--iterations N] [--concurrency N]
set -eu

here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
commit=34c32581e4f3181cbe82799e238564642a6cbfd9
usage="usage: run.sh <lumibox|e2b|daytona|modal> [default|md] [--iterations N] [--concurrency N]"

fail() {
  echo "$1" >&2
  exit 2
}

[ $# -ge 1 ] || fail "$usage"
provider=$1
spec=default
spec_seen=0
iterations=100
concurrency=10
shift
while [ $# -gt 0 ]; do
  case "$1" in
    default|md)
      [ "$spec_seen" -eq 0 ] || fail "spec given twice"
      spec_seen=1
      spec=$1
      ;;
    --iterations)
      [ $# -ge 2 ] || fail "$usage"
      iterations=$2
      shift
      ;;
    --concurrency)
      [ $# -ge 2 ] || fail "$usage"
      concurrency=$2
      shift
      ;;
    *) fail "$usage" ;;
  esac
  shift
done
case "$provider" in lumibox|e2b|daytona|modal) ;; *) fail "$usage" ;; esac
case "$iterations" in *[!0-9]*|''|0) fail "iterations: a positive integer" ;; esac
case "$concurrency" in *[!0-9]*|''|0) fail "concurrency: a positive integer" ;; esac
if [ "$provider" = daytona ] && [ "$spec" = md ]; then
  fail "daytona md: the status agent does not run it"
fi

dir=${BENCH_DIR:-"$here/checkout"}
case "$dir" in /*) ;; *) dir=$(pwd)/$dir ;; esac
if [ ! -d "$dir" ]; then
  {
    mkdir -p "$dir"
    cd "$dir"
    git init -q
    git fetch -q --depth=1 https://github.com/computesdk/benchmarks.git "$commit"
    git checkout -q FETCH_HEAD
    node "$here/patch-benchmarks.mjs" benchmarks/sandbox/providers.ts
    # The image build also appends supportedArchitectures for multi-architecture pnpm installs; a local checkout does not need it.
    corepack pnpm install --frozen-lockfile --ignore-scripts
    corepack pnpm -r --filter './packages/**' run build
    touch .lumibox-ready
  } >&2
elif [ ! -f "$dir/.lumibox-ready" ]; then
  echo "$dir exists without .lumibox-ready; remove it and run again" >&2
  exit 1
fi

adapter=$provider
size_envs=
template=
case "$spec" in
  default)
    case "$provider" in
      lumibox|e2b)
        template=base
        size_envs=BENCH_E2B_TEMPLATE
        size_value=base
        ;;
      daytona)
        template="default snapshot"
        size_envs=BENCH_DAYTONA_SNAPSHOT
        size_value=default
        ;;
      modal)
        template=node:22
        size_envs=
        size_value=
        ;;
    esac
    ;;
  md)
    case "$provider" in
      lumibox|e2b)
        template=csdk-node22-2cpu-4gb
        size_envs=BENCH_SIZE
        size_value=md
        ;;
      modal)
        template="node:22 md"
        size_envs=BENCH_SIZE
        size_value=md
        ;;
    esac
    ;;
esac

case "$provider" in
  lumibox)
    [ "${LUMIBOX_API_KEY:-}" ] || fail "LUMIBOX_API_KEY is required"
    adapter=e2b
    ;;
  e2b)
    [ "${E2B_API_KEY:-}" ] || fail "E2B_API_KEY is required"
    adapter=e2b
    ;;
  daytona)
    [ "${DAYTONA_API_KEY:-}" ] || fail "DAYTONA_API_KEY is required"
    ;;
  modal)
    [ "${MODAL_TOKEN_ID:-}" ] || fail "MODAL_TOKEN_ID is required"
    [ "${MODAL_TOKEN_SECRET:-}" ] || fail "MODAL_TOKEN_SECRET is required"
    ;;
esac

rm -rf "$dir/results"
started_at=$(date +%s)

set -- env -i "PATH=$PATH" "HOME=$HOME" BENCHSDK_NO_INGEST=1
if [ "$size_envs" ]; then set -- "$@" "$size_envs=$size_value"; fi
case "$provider" in
  lumibox) set -- "$@" "E2B_API_KEY=$LUMIBOX_API_KEY" "E2B_DOMAIN=${LUMIBOX_DOMAIN:-lumicloud.dev}" ;;
  e2b) set -- "$@" "E2B_API_KEY=$E2B_API_KEY" ;;
  daytona) set -- "$@" "DAYTONA_API_KEY=$DAYTONA_API_KEY" ;;
  modal) set -- "$@" "MODAL_TOKEN_ID=$MODAL_TOKEN_ID" "MODAL_TOKEN_SECRET=$MODAL_TOKEN_SECRET" ;;
esac
set -- "$@" timeout 1800 "$dir/node_modules/.bin/tsx" packages/benchsdk-runner/dist/bin.js run benchmarks/sandbox/tti.bench.ts \
  --provider "$adapter" --iterations "$iterations" --concurrency "$concurrency" --no-ingest
(cd "$dir" && "$@" >&2)

node -e '
const fs = require("fs")
const [file, provider, spec, template, tool, started_at, iterations, concurrency] = process.argv.slice(1)
const out = JSON.parse(fs.readFileSync(file, "utf8"))
const list = out.results[0]?.iterations
if (!Array.isArray(list) || list.length !== Number(iterations)) throw new Error("the results file lacks the iterations")
const ok = (i) => typeof i.ttiMs === "number" && !i.error
console.log(JSON.stringify({
  provider,
  spec,
  template,
  tool,
  started_at: Number(started_at),
  iterations: Number(iterations),
  concurrency: Number(concurrency),
  samples: list.flatMap((i) => (ok(i) ? [i.ttiMs] : [])),
  errors: list.flatMap((i) => (ok(i) ? [] : [String(i.error ?? "no measurement")])),
}))
' "$dir/results/burst_tti/latest.json" "$provider" "$spec" "$template" "computesdk/benchmarks@$commit benchmarks/sandbox/tti.bench.ts" "$started_at" "$iterations" "$concurrency"
