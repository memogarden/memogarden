"""One-off probe (2026-12-10): why do cold chats fail scan_chat's 6s
pane-switch wait? Reproduces the click path with a LONG poll window and
per-poll prints, so render latency vs click-miss is distinguishable.

  MEMOGARDEN_DATA_DIR is NOT needed (scraper holds no Core creds).
  PYTHONPATH=providers/whatsapp-importer:$HOME/memogarden/memogarden-sessions \
    python scripts/probe_wa_pane_switch_20261210.py "<chat name>" [<chat2> ...]
"""

import os
import sys
import time

sys.path.insert(0, os.path.expanduser("~/memogarden/memogarden-sessions"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..",
                                "providers", "whatsapp-importer"))

from whatsapp_importer.scan import ensure_open, park, _row_refs, _wait_for_tab, wait_for_state  # noqa: E402
from memogarden_sessions.bridge_agent import BridgeAgent  # noqa: E402


def main():
    names = sys.argv[1:]
    agent = BridgeAgent()
    we_opened = ensure_open("whatsapp")
    try:
        tab = _wait_for_tab(agent, "whatsapp")
        state = wait_for_state(agent, session="whatsapp", tab=tab)
        print("dom state:", state)
        refs = _row_refs(agent, "whatsapp", tab)
        print("snapshot rows visible:", len(refs))
        for name in names:
            print(f"\n=== {name!r} — row_ref resolved: {refs.get(name) is not None}")
            target = refs.get(name) or f'#pane-side span[title="{name}"]'
            t0 = time.time()
            try:
                agent.click("whatsapp", tab, target, real_click=False)
                print(f"click ok at +{time.time()-t0:.1f}s (target={'ref' if refs.get(name) else 'css'})")
            except Exception as e:
                print(f"click FAILED at +{time.time()-t0:.1f}s: {type(e).__name__}: {e}")
                continue
            named_at = None
            for i in range(25):
                time.sleep(1)
                raw = agent.content("whatsapp", tab)
                text = raw.get("text", "") if isinstance(raw, dict) else str(raw)
                found = text.rfind(name)
                head = text[text.rfind(name):][:80].replace("\n", "|") if found >= 0 else ""
                print(f"  +{i+1:2d}s rfind={found} len={len(text)} {head[:70]}")
                if found > 0 and named_at is None:
                    named_at = i + 1
            print(f"  → header named at +{named_at}s" if named_at else
                  "  → NEVER named within 25s")
    finally:
        if we_opened:
            park("whatsapp")


if __name__ == "__main__":
    main()
