#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
CERTS_DIR="${PROJECT_ROOT}/certs"

cd "${CERTS_DIR}"

echo "=== Generating local CA ==="
openssl genrsa -out ca.key 3072
openssl req -x509 -new -nodes -key ca.key -sha256 -days 3650 \
  -out ca.crt -subj "/CN=CN Research Local CA"

echo "=== Generating resolver key & CSR ==="
openssl genrsa -out resolver.key 2048
openssl req -new -key resolver.key -out resolver.csr \
  -subj "/CN=resolver.lab.test"

cat > resolver.ext <<'EOF'
subjectAltName=DNS:resolver.lab.test,DNS:www.lab.test,IP:10.10.0.2
extendedKeyUsage=serverAuth
keyUsage=digitalSignature,keyEncipherment
EOF

echo "=== Signing resolver certificate ==="
openssl x509 -req -in resolver.csr -CA ca.crt -CAkey ca.key \
  -CAcreateserial -out resolver.crt -days 825 -sha256 \
  -extfile resolver.ext

chmod 600 ca.key resolver.key
chmod 644 ca.crt resolver.crt

echo "=== Installing CA certificate into Ubuntu trust store ==="
sudo cp ca.crt /usr/local/share/ca-certificates/cn-research-ca.crt
sudo update-ca-certificates

echo "=== Recording certificate fingerprints ==="
{
  echo "ca_cert_sha256=$(openssl x509 -in ca.crt -noout -fingerprint -sha256 | cut -d= -f2)"
  echo "resolver_cert_sha256=$(openssl x509 -in resolver.crt -noout -fingerprint -sha256 | cut -d= -f2)"
} > "${CERTS_DIR}/fingerprints.txt"

cat "${CERTS_DIR}/fingerprints.txt"
echo "Certificates generated and trusted."
