#!/usr/bin/env bash
# MEMOSPIKE phase-0 leaves — protocol §3.2.
#
# Issues from the CONSTRAINED CA (out/ca.pem + out/ca-key.pem, must exist):
#   host-leaf-key.pem / host-leaf.pem        SAN IP:127.0.0.1 ONLY
#   nc-violation-leaf-key.pem / nc-violation-leaf.pem
#                                            SAN IP:127.0.0.1, DNS:nc-probe.example.invalid
#   host-leaf.csr / nc-violation-leaf.csr    intermediate CSRs (kept; no deletions)
#
# Leaf contract: EC P-256 key, opaque non-DNS subject, EKU serverAuth,
# basicConstraints CA:FALSE critical, ~825 d validity. The nc-violation leaf
# keeps the IP SAN matching the hostname the browser uses, so any rejection
# isolates nameConstraints enforcement, NOT a hostname mismatch.
set -euo pipefail

KIT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
OUT_DIR="${KIT_DIR}/out"
mkdir -p "${OUT_DIR}"

CA_CERT="${OUT_DIR}/ca.pem"
CA_KEY="${OUT_DIR}/ca-key.pem"
if [[ ! -f "${CA_CERT}" || ! -f "${CA_KEY}" ]]; then
  echo "error: ${CA_CERT} / ${CA_KEY} missing — run make_ca.sh first" >&2
  exit 1
fi

issue_leaf() {
  # issue_leaf <csr> <out-cert> <days> <san-list>
  local csr="$1" out="$2" days="$3" san="$4"
  openssl x509 -req -sha256 -days "${days}" \
    -in "${csr}" \
    -CA "${CA_CERT}" -CAkey "${CA_KEY}" -CAcreateserial \
    -extfile <(printf '%s\n' \
      '[ext]' \
      "subjectAltName = ${san}" \
      'basicConstraints = critical,CA:FALSE' \
      'keyUsage = critical,digitalSignature' \
      'extendedKeyUsage = serverAuth') \
    -extensions ext \
    -out "${out}"
}

new_leaf_csr() {
  # new_leaf_csr <out-key> <out-csr> <cn>
  local key="$1" csr="$2" cn="$3"
  openssl genpkey -algorithm EC -pkeyopt ec_paramgen_curve:P-256 -out "${key}"
  chmod 600 "${key}"
  openssl req -new -sha256 \
    -key "${key}" \
    -subj "/CN=${cn}" \
    -config <(printf '%s\n' '[req]' 'distinguished_name = dn' '[dn]') \
    -out "${csr}"
}

# --- host leaf (for the host spike server, port 7401) ---
HEX_HOST="$(openssl rand -hex 6)"
new_leaf_csr "${OUT_DIR}/host-leaf-key.pem" "${OUT_DIR}/host-leaf.csr" "MEMOSPIKE-HOST ${HEX_HOST}"
issue_leaf "${OUT_DIR}/host-leaf.csr" "${OUT_DIR}/host-leaf.pem" 825 'IP:127.0.0.1'
echo "[make_leaves] wrote: ${OUT_DIR}/host-leaf.pem (subject CN=MEMOSPIKE-HOST ${HEX_HOST}, SAN IP:127.0.0.1)"

# --- nc-violation leaf (for port 7403) ---
HEX_NC="$(openssl rand -hex 6)"
new_leaf_csr "${OUT_DIR}/nc-violation-leaf-key.pem" "${OUT_DIR}/nc-violation-leaf.csr" "MEMOSPIKE-NC ${HEX_NC}"
issue_leaf "${OUT_DIR}/nc-violation-leaf.csr" "${OUT_DIR}/nc-violation-leaf.pem" 825 'IP:127.0.0.1, DNS:nc-probe.example.invalid'
echo "[make_leaves] wrote: ${OUT_DIR}/nc-violation-leaf.pem (subject CN=MEMOSPIKE-NC ${HEX_NC}, SAN IP:127.0.0.1, DNS:nc-probe.example.invalid)"
