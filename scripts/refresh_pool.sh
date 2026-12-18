#!/usr/bin/env bash
# Regenerate the JP pool + inline FlClash script on this VM.
# Official VPN Gate list first; verified public mirror snapshot as fallback.
set -uo pipefail
cd "$(dirname "$0")/.." || exit 1

UPSTREAM=.upstream
PIN=22afd23295d6735fd9be7f64cd8d55418b427feb
if [ ! -f "$UPSTREAM/scripts/build_clash.py" ]; then
  rm -rf "$UPSTREAM"
  git clone --quiet https://github.com/erick-hj010/vpngate-auto-sub.git "$UPSTREAM" || exit 1
  git -C "$UPSTREAM" checkout --quiet "$PIN" || exit 1
fi

build() {
  python3 "$UPSTREAM/scripts/build_clash.py" \
    --country JP --tcp-only --top-n 24 --no-ur "$@"
}

if timeout 60 bash -c "$(declare -f build); build --out /tmp/jp-pool-full.yaml" 2>/tmp/jp-build.err; then
  echo "source=official"
else
  echo "official list failed, trying verified mirror snapshot" >&2
  python3 - <<'PY' || exit 1
import hashlib, json, urllib.request

def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read()

latest = json.loads(get(
    "https://raw.githubusercontent.com/GeorgeXie2333/vpngate-list-mirror/main/latest.json"))
commit = latest["data_commit"]
expected = latest["files"]["data/vpngate.csv"]["sha256"]
data = get(f"https://cdn.jsdelivr.net/gh/GeorgeXie2333/vpngate-list-mirror@{commit}/data/vpngate.csv")
if hashlib.sha256(data).hexdigest() != expected:
    raise SystemExit("mirror sha256 mismatch")
open("/tmp/vpngate.csv", "wb").write(data)
print(f"mirror verified fetched_at={latest.get('fetched_at')}")
PY
  build --csv /tmp/vpngate.csv --out /tmp/jp-pool-full.yaml 2>/tmp/jp-build.err || {
    cat /tmp/jp-build.err >&2; exit 1; }
  echo "source=mirror"
fi

python3 scripts/split_pool.py /tmp/jp-pool-full.yaml || exit 1
python3 scripts/make_inline_script.py || exit 1
python3 scripts/make_inline_script.py --client verge --out clash-verge-jp-inline.js || exit 1
node --check flclash-jp-inline.js || exit 1
node --check clash-verge-jp-inline.js || exit 1
cat providers/report.json
echo "OK flclash-jp-inline.js + clash-verge-jp-inline.js regenerated"
