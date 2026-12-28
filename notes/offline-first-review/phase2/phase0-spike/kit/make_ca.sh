#!/usr/bin/env bash
# MEMOSPIKE phase-0 spike internal CA — protocol §3.1.
#
# Emits into <this-script-dir>/out/:
#   ca-key.pem                  EC P-256 CA private key (shared by both CAs below)
#   ca.pem                      CONSTRAINED CA: nameConstraints permitted IP:127.0.0.1 ONLY
#   ca-noconstraints.pem        DIAGNOSTIC CA variant WITHOUT nameConstraints
#   ca-noconstraints.DIAGNOSTIC.txt  marker explaining the diagnostic variant
#   ca.srl                      openssl serial bookkeeping (created on leaf signing)
#
# Design notes (protocol §3.1):
#   - Subject OPAQUE and non-DNS: CN=MEMOSPIKE <random-hex>; NO O/OU.
#   - basicConstraints CA:TRUE critical; keyUsage critical keyCertSign.
#   - nameConstraints critical, permitted subtree IP:127.0.0.1 ONLY — no DNS
#     subtrees, so any DNS SAN in a leaf is a violation (what test (nc) probes).
#   - The diagnostic variant shares the SAME key and subject as ca.pem and
#     differs ONLY in omitting nameConstraints — so already-issued leaves
#     chain to either CA, isolating the nameConstraints effect exactly.
#
# Re-running regenerates a FRESH key + subject: re-run make_leaves.sh after,
# or earlier leaves will no longer chain. No deletions are performed (§App B).
set -euo pipefail

KIT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
OUT_DIR="${KIT_DIR}/out"
mkdir -p "${OUT_DIR}"

CA_KEY="${OUT_DIR}/ca-key.pem"
CA_CERT="${OUT_DIR}/ca.pem"
CA_NC_CERT="${OUT_DIR}/ca-noconstraints.pem"
NC_MARKER="${OUT_DIR}/ca-noconstraints.DIAGNOSTIC.txt"

HEX="$(openssl rand -hex 6)"
SUBJECT="/CN=MEMOSPIKE ${HEX}"

echo "[make_ca] subject: ${SUBJECT}"

openssl genpkey -algorithm EC -pkeyopt ec_paramgen_curve:P-256 -out "${CA_KEY}"
chmod 600 "${CA_KEY}"

# --- CONSTRAINED CA (the CA of record) ---
# nameConstraints IP uses CIDR form (REQUIRED by OpenSSL >= 4; plain
# "IP:127.0.0.1" is rejected as a bad ip address); /32 = the single-host
# subtree, identical to permitted IP:127.0.0.1.
openssl req -x509 -new -sha256 -days 3650 \
  -key "${CA_KEY}" \
  -subj "${SUBJECT}" \
  -config <(printf '%s\n' \
    '[req]' \
    'distinguished_name = dn' \
    '[dn]' \
    '[ext]' \
    'basicConstraints = critical,CA:TRUE' \
    'keyUsage = critical,keyCertSign' \
    'nameConstraints = critical,permitted;IP:127.0.0.1/255.255.255.255') \
  -extensions ext \
  -out "${CA_CERT}"

# --- DIAGNOSTIC CA variant: no nameConstraints, same key + subject ---
openssl req -x509 -new -sha256 -days 3650 \
  -key "${CA_KEY}" \
  -subj "${SUBJECT}" \
  -config <(printf '%s\n' \
    '[req]' \
    'distinguished_name = dn' \
    '[dn]' \
    '[ext]' \
    'basicConstraints = critical,CA:TRUE' \
    'keyUsage = critical,keyCertSign') \
  -extensions ext \
  -out "${CA_NC_CERT}"

cat > "${NC_MARKER}" <<'EOF'
DIAGNOSTIC ONLY — ca-noconstraints.pem

This CA variant has NO nameConstraints (same key + subject as ca.pem,
differs only in the missing extension). It is NOT used unless test (a)
fails under the constrained CA — install it instead to discriminate a
nameConstraints bug from an (a) failure. Already-issued leaves chain to
both CAs, so no re-issuance is needed.
EOF

echo "[make_ca] wrote: ${CA_CERT}"
echo "[make_ca] wrote: ${CA_NC_CERT}  (DIAGNOSTIC ONLY — see ${NC_MARKER})"
