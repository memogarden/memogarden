"""claude-importer: Claude Code session ingestion for MemoGarden.

Syncs ~/.claude/projects/ JSONL transcripts into Soil/Core as Message
facts, ToolCall facts (the schema's first minter), ConversationLog
entities (sidechains as children), and byte-exact raw-archival File
facts in the AttachmentStore. Spec: providers/claude-importer/README.md.

Modules: reader (discovery walk + line grammar), mapping (§4 payload
tables), state (per-file cursor store), importer (Provider Protocol
implementation).
"""

from claude_importer.importer import ClaudeImporter

__all__ = ["ClaudeImporter"]
