#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
cd "${PROJECT_ROOT}"

echo "=== [1/6] Normalizing shell script line endings and permissions ==="
sed -i 's/\r$//' scripts/*.sh certs/*.sh environment/*.sh 2>/dev/null || true
chmod +x scripts/*.sh certs/*.sh environment/*.sh

echo "=== [2/6] Installing Ubuntu base packages ==="
sudo apt-get update
sudo apt-get install -y \
  build-essential git curl wget unzip ca-certificates openssl \
  iproute2 iputils-ping net-tools tcpdump tshark \
  dnsmasq-base knot-dnsutils iperf3 jq procps psmisc \
  python3 python3-pip python3-venv python3-dev

# Ensure sch_netem kernel module is loaded (install linux-modules-extra-$(uname -r) if missing)
if ! sudo modprobe sch_netem 2>/dev/null; then
  echo "sch_netem not loaded yet; attempting to install linux-modules-extra-$(uname -r)..."
  sudo apt-get install -y "linux-modules-extra-$(uname -r)" || true
  sudo modprobe sch_netem || echo "WARN: modprobe sch_netem failed; check kernel netem support."
fi

echo "=== [3/6] Checking kdig capabilities ==="
kdig -V | tee logs/kdig-version.txt
kdig -h > logs/kdig-help.txt
for flag in "+tls" "+https" "+quic" "+keepopen" "+timeout" "+retry"; do
  if grep -q -- "${flag}" logs/kdig-help.txt; then
    echo "  [OK] kdig supports ${flag}"
  else
    echo "  [WARN] kdig help did not list ${flag}! Check logs/kdig-help.txt or install a Knot DNS build with QUIC/DoQ enabled."
  fi
done

echo "=== [4/6] Installing AdGuard dnsproxy ==="
# Default pinned release; override via DNSPROXY_VERSION=vX.Y.Z if needed.
DNSPROXY_VERSION="${DNSPROXY_VERSION:-v0.73.2}"
ARCH="$(uname -m)"
case "${ARCH}" in
  x86_64|amd64) DP_ARCH="amd64" ;;
  aarch64|arm64) DP_ARCH="arm64" ;;
  *)
    echo "Unsupported architecture: ${ARCH}"
    exit 1
    ;;
esac

if ! command -v dnsproxy >/dev/null 2>&1; then
  TMP_DIR="$(mktemp -d)"
  TAR_NAME="dnsproxy-linux-${DP_ARCH}-${DNSPROXY_VERSION}.tar.gz"
  URL="https://github.com/AdguardTeam/dnsproxy/releases/download/${DNSPROXY_VERSION}/${TAR_NAME}"
  echo "Downloading ${URL} ..."
  curl -fsSL -o "${TMP_DIR}/${TAR_NAME}" "${URL}"
  tar -xzf "${TMP_DIR}/${TAR_NAME}" -C "${TMP_DIR}"
  BIN_PATH="$(find "${TMP_DIR}" -type f -name dnsproxy | head -n 1)"
  if [[ -z "${BIN_PATH}" ]]; then
    echo "ERROR: dnsproxy binary not found in archive ${TAR_NAME}"
    exit 1
  fi
  sudo install -m 0755 "${BIN_PATH}" /usr/local/bin/dnsproxy
  rm -rf "${TMP_DIR}"
fi

dnsproxy --version | tee logs/dnsproxy-version.txt
dnsproxy --help > logs/dnsproxy-help.txt 2>&1 || true

echo "=== [5/6] Setting up Python virtual environment ==="
if [[ ! -d ".venv" ]]; then
  python3 -m venv .venv
fi
# shellcheck disable=SC1091
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install pandas numpy matplotlib scipy

echo "=== [6/6] Recording environment manifests ==="
pip freeze > environment/environment-pip-freeze.txt
dpkg-query -W > environment/environment-packages.txt

cat > environment/versions.txt <<EOF
recorded_at_utc=$(date -u +"%Y-%m-%dT%H:%M:%SZ")
os_pretty_name=$(grep PRETTY_NAME /etc/os-release | cut -d= -f2- | tr -d '"')
kernel_version=$(uname -r)
cpu_model=$(lscpu | awk -F: '/Model name/{gsub(/^[ \t]+/, "", $2); print $2; exit}')
cpu_cores=$(nproc)
memory_total=$(free -h | awk '/^Mem:/{print $2}')
iproute2_version=$(ip -V 2>&1)
tc_version=$(tc -V 2>&1)
tcpdump_version=$(tcpdump --version 2>&1 | head -n 1)
tshark_version=$(tshark --version 2>&1 | head -n 1)
dnsmasq_version=$(dnsmasq --version 2>&1 | head -n 1)
kdig_version=$(kdig -V 2>&1 | head -n 1)
dnsproxy_version=$(dnsproxy --version 2>&1 | head -n 1)
python_version=$(python --version 2>&1)
openssl_version=$(openssl version 2>&1)
EOF

echo "=== Done! Review environment/versions.txt and logs/kdig-help.txt ==="
