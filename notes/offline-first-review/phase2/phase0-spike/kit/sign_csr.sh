#!/usr/bin/env bash
# MEMOSPIKE phase-0 CSR signing — protocol §3.2 (CSR mode).
#
# usage: sign_csr.sh <csr.pem> <out-leaf.pem>
#
# Signs a supplied PKCS#10 CSR into a TLS leaf from the CONSTRAINED CA:
#   - IGNORES any requested SANs in the CSR (openssl x509 -req copies no
#     requested extensions by default; we stamp our own extfile)
#   - stamps SAN IP:127.0.0.1 ONLY — "Core sets the leaf's SANs ITSELF"
#     (spec §4)
#   - replaces the subject with an opaque non-DNS one (CN=MEMOSPIKE-LEAF
#     <random-hex>) regardless of what the CSR carried
#   - EKU serverAuth, basicConstraints CA:FALSE critical, ~825 d
set -euo pipefail

if [[ $# -ne 2 ]]; then
  echo "usage: $0 <csr.pem> <out-leaf.pem>" >&2
  exit 2
fi

CSR="$(readlink -f "$1")"
OUT_LEAF="$(readlink -f "$2")"

if [[ ! -f "${CSR}" ]]; then
  echo "error: CSR not found: ${CSR}" >&2
  exit 1
fi

KIT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
OUT_DIR="${KIT_DIR}/out"
CA_CERT="${OUT_DIR}/ca.pem"
CA_KEY="${OUT_DIR}/ca-key.pem"
if [[ ! -f "${CA_CERT}" || ! -f "${CA_KEY}" ]]; then
  echo "error: ${CA_CERT} / ${CA_KEY} missing — run make_ca.sh first" >&2
  exit 1
fi

HEX="$(openssl rand -hex 6)"

openssl x509 -req -sha256 -days 825 \
  -in "${CSR}" \
  -CA "${CA_CERT}" -CAkey "${CA_KEY}" -CAcreateserial \
  -subj "/CN=MEMOSPIKE-LEAF ${HEX}" \
  -extfile <(printf '%s\n' \
    '[ext]' \
    'subjectAltName = IP:127.0.0.1' \
    'basicConstraints = critical,CA:FALSE' \
    'keyUsage = critical,digitalSignature' \
    'extendedKeyUsage = serverAuth') \
  -extensions ext \
  -out "${OUT_LEAF}"

echo "[sign_csr] wrote: ${OUT_LEAF}"
echo "[sign_csr] subject CN=MEMOSPIKE-LEAF ${HEX}; SAN stamped IP:127.0.0.1 only (requested SANs ignored)"
