# Hermes reference sheet

A lookup sheet for going back to the Hermes source (local fork at `D:\hermes-agent`). For each concept borrowed in [ARCHITECTURE.md](ARCHITECTURE.md), it lists the file, the key names, the constants and the exact prompt wording.

- **Verified:** every entry was opened and checked in `D:\hermes-agent` on 2026-12-06.
- **Line numbers** (`L123`) were correct on that date. Hermes changes fast, so they will drift. Search by symbol name first.
- Quoted strings are verbatim. Python string concatenation is joined, and `\n` is shown as a line break or kept literal where it matters.
- neural-agent items are **not** in this sheet. They were read from GitHub, not checked locally (see the end).

---

## 1. Built-in memory (MEMORY.md / USER.md)

**Files:** `tools/memory_tool.py`, `tools/memory_tool_store.py`

| Item | Location | Value / note |
|---|---|---|
| Memory dir | `memory_tool.get_memory_dir()` L38 | `<HERMES_HOME>/memories/` holding `MEMORY.md` and `USER.md` |
| Entry delimiter | `memory_tool_store.ENTRY_DELIMITER` L25 | `"\n§\n"` |
| Default char limits | `MemoryStore.__init__` L187; config read in `memory_tool.load_on_disk_store()` L47-56 | `memory_char_limit = 2200`, `user_char_limit = 1375` (config keys of the same names). Budgets are **chars**, "model-independent" |
| Prompt block headers | `MEMORY_BLOCK_HEADERS` L22 | `"MEMORY (your personal notes)"`, `"USER PROFILE (who the user is)"` |
| Frozen snapshot | `MemoryStore._system_prompt_snapshot`; captured in `load_from_disk()` L222; read by `format_for_system_prompt(target)` L657 | Docstring: *"Frozen load-time snapshot (NOT live state — mid-session writes don't touch it, preserving the prefix cache); None if empty."* Class docstring: *"`_system_prompt_snapshot` is frozen at load time (prefix-cache stable); `memory_entries` / `user_entries` are live state persisted to disk."* |
| Load-time sanitize | inside `load_from_disk()` | Entries are re-scanned at load, and a blocked entry is logged as *"Memory entry from %s blocked at load time"* |
| Write path | `MemoryStore._mutate()` L355 | Under `_file_lock(path)` it **re-reads the file from disk**, applies the mutation, then writes. This is a pessimistic lock plus read-modify-write, **not** version numbers |
| File lock | `MemoryStore._file_lock()` L261 | Separate `<file>.lock`, `fcntl.flock` on POSIX, `msvcrt.locking` on Windows |
| Drift guard | `_drift_error()` L50 | Refuses to rewrite a file holding an entry bigger than the whole limit (free text added outside the tool). It saves a `.bak` snapshot first |
| Per-turn failure cap | `MemoryStore._MAX_CONSOLIDATION_FAILURES_PER_TURN = 3` L185 | After 3 failed overflow/no-match attempts, it returns a terminal "save skipped" so a memory loop can't eat the turn |
| Success response | `_success_response()` L662 | Terminal (`"done": True`). It deliberately does **not** echo the entries ("echoing entries invites the model to 'find more to fix'") |

### Actions (corrected vs. common descriptions)

- The **model-facing schema** (`MEMORY_SCHEMA` L376) exposes `target` (`"memory"` | `"user"`) plus `operations: [{action, content?, old_text?}]` with `action ∈ {"add", "patch", "remove"}`.
- `"batch"` is the internal action used when `operations` is given (`store.apply_batch`). The batch is atomic and the char limit is checked on the **final** result.
- `"replace"` was **removed** from the tool. Calls get `_REPLACE_REMOVED` (L168): *"'replace' is not available; use 'patch'. ..."*. `store.replace` still exists only to replay writes staged before the removal (`_STORE_ACTIONS` comment).
- Legacy top-level `action/content/old_text/new_text` arguments are still accepted (`compat_args`).

### `_pin_matched_entries` (L64): approval staging, not general concurrency

It only applies when the **write-approval gate** stages a write (`_gate_or_stage` L84; the gate is "off by default" per the comment in `_memory_tool`). The docstring reads:

> "Record on each staged replace/remove the FULL entry its old_text selects now. Approval then applies to exactly the entry the approver reviewed and refuses if it changed: re-running the old_text search at approve time could hit a newer entry that still contains it."

This is the closest Hermes gets to an optimistic-concurrency check: it compares a pinned snapshot at apply time. Our design uses explicit version numbers instead.

### Injection / exfil scan

- `memory_tool_store._scan_memory_content(content)` L28 → `approval.threat_patterns.first_threat_message(content, scope="strict")`.
- Docstring: *"Error string if content matches injection/exfil patterns. Strict scope: memory enters the system prompt, so a poisoned entry persists across sessions."*
- Patterns live in `approval/threat_patterns.py` as `(regex, pattern_id, scope)` tuples. Scopes are cumulative: `all ⊂ context ⊂ strict`. Strict-only examples: `send_to_url`, `context_exfil`, `ssh_backdoor` (`authorized_keys`), `hermes_env`, `agent_config_mod` (modifying AGENTS.md/CLAUDE.md/...), `hardcoded_secret`. The shared "forget your previous instructions" rule is `FORGET_RULES_RE`. `MAX_SCAN_CHARS = 65_536`, chunked with `_CHUNK_OVERLAP = 4096`.
- The module docstring notes that new patterns must "anchor on C2 vocabulary or unambiguous attack behavior, NOT bossy English ("you must" is common in legitimate AGENTS.md)".

### Memory tool description given to the model (`MEMORY_SCHEMA["description"]`, verbatim)

> Save durable facts to persistent memory that survive across sessions. Memory is injected into every future turn, so keep entries compact and high-signal.
>
> HOW: make ALL your changes to one target in ONE call via an 'operations' array (each item: {action, content?, old_text?}). The batch applies atomically and the char limit is checked only on the FINAL result — so a single call can remove/patch stale entries to free room AND add new ones, even when an add alone would overflow. The response reports current/limit chars and confirms completion; one batch call finishes the update, so don't repeat it.
>
> WHEN: only for facts that apply to EVERY session regardless of task: who the user is, stable environment facts, standing conventions with no task home. Anything learned while doing a task (procedures, pitfalls, and the user's preferences and corrections for that kind of work) belongs in the task's skill via skill_manage, where it loads only when relevant; memory is injected into every turn and must stay small.
>
> IF FULL: an add is rejected with the current entries shown. Reissue as ONE batch that removes or shortens enough stale entries and adds the new one together.
>
> TARGETS: 'user' = who the user is (name, role, preferences, style). 'memory' = your notes (environment, conventions, tool quirks, lessons).
>
> SKIP: trivial/obvious info, easily re-discovered facts, raw data dumps, task progress, completed-work logs, temporary TODO state (use session_search for those). Reusable procedures belong in a skill, not memory.

### System-prompt memory guidance (`agent/prompt_builder.py` `build_memory_guidance()` L198)

With memory and skill_manage both enabled, the text is:

> You have persistent memory, carried across sessions and loaded into each new session's context; the memory tool's schema defines what belongs there. Skills come first: when you learn something while doing a task — a procedure, a pitfall, and the user's preferences and corrections for that kind of work — record it in the skill you used or built for the task (skill_manage), where it loads only when relevant. Memory is the narrow exception for facts that apply to EVERY session regardless of task (who the user is, environment facts, standing conventions with no task home); it has a hard character budget, so when it fills, replace or consolidate stale entries rather than skipping the save. Write entries as declarative facts, not instructions to yourself: 'User prefers concise responses' ✓ — 'Always respond concisely' ✗ (imperative phrasing gets re-read as a directive in later sessions and can override the user's current request). A fact stale within a week belongs in session history; procedures and workflows belong in skills.

`MEMORY_GUIDANCE = build_memory_guidance(True, True)` at L240.

Also in `prompt_builder.py`, `SESSION_SEARCH_GUIDANCE` L243:
> When the user references something from a past conversation or you suspect relevant cross-session context exists, use session_search to recall it before asking them to repeat themselves.

---

## 2. System prompt tiers

**File:** `agent/system_prompt.py`

- Module docstring (L1-8): *"Built once per session and reused across turns (only context compression triggers a rebuild) so the upstream prefix cache stays warm. Three tiers are joined with `\n\n`: `stable` (identity, guidance, env hints, coding brief, platform hints), `context` (workspace snapshot, caller `system_message`, context files) and `volatile` (skills index, memory, USER.md, external memory provider, timestamp line)."*
- `build_system_prompt_parts(agent, system_message)` L772 returns `{"stable", "context", "volatile"}`. `build_system_prompt()` L838 joins them.
- `_memory_parts(agent)` L548 calls `agent._memory_store.format_for_system_prompt("memory" / "user")`, plus an optional external memory-provider block.
- `invalidate_system_prompt(agent)` L850 runs after compression. It clears the cached prompt and **calls `agent._memory_store.load_from_disk()`**, so the rebuilt prompt picks up this session's memory writes. Docstring: *"Force a rebuild on the next turn (after compression): reload memory from disk ..."*
- The timestamp line is date-only, so the prompt stays byte-stable for the day (`_timestamp_line` L521).

---

## 3. Skills

### Layout and frontmatter

- `tools/skill_manager_tool.py` docstring: *"Layout: `<skills>/[category/]<skill>/SKILL.md` + optional `references/ templates/ scripts/ assets/`."* New agent-created skills go in `~/.hermes/skills/` (or `skills.create_dir`).
- `tools/skills_tool.py` docstring: *"A skill is a directory holding SKILL.md (YAML frontmatter + instructions) plus optional references/, templates/, assets/, scripts/. `skills_list` returns name/description only; `skill_view` returns full content and linked files."*
- Limits in `tools/skills_tool_plugin.py`: `MAX_NAME_LENGTH = 64`, `MAX_DESCRIPTION_LENGTH = 1024` ("Anthropic-recommended progressive-disclosure limits").
- Real frontmatter example, `skills/research/arxiv/SKILL.md`:
  ```yaml
  ---
  name: arxiv
  description: "Search arXiv papers by keyword, author, category, or ID."
  version: 1.0.0
  author: Hermes Agent
  license: MIT
  platforms: [linux, macos, windows]
  metadata:
    hermes:
      tags: [Research, Arxiv, Papers, Academic, Science, API]
      related_skills: [pdf]
  ---
  ```

### Tools

| Tool | Registered at | Notes |
|---|---|---|
| `skills_list` | `tools/skills_tool.py` L820 (`SKILLS_LIST_SCHEMA` L786) | names + descriptions |
| `skill_view` | `tools/skills_tool.py` L852 (`SKILL_VIEW_SCHEMA` L801) | *"Load a skill's SKILL.md, or one of its linked references, templates or scripts. The first call returns SKILL.md plus a 'linked_files' dict; call again with file_path to read one."* |
| `skill_manage` | `tools/skill_manager_tool.py` L953 | `_ACTION_HANDLERS` L745: `create`, `edit` (legacy full rewrite, not in schema), `patch`, `delete`, `write_file`, `remove_file` |

### Skills index in the system prompt

`agent/prompt_builder.py`: `build_skills_system_prompt()` L1245 → `_render_skills_index()` L1308. Rows are `- name: description`, grouped by category. The framing text (normal, not one-shot) is verbatim:

> ## Skills
> Before replying, scan the skills below. If a skill matches or is even partially relevant to your task, you MUST load it with skill_view(name) and follow its instructions. Err on the side of loading — it is always better to have context you don't need than to miss critical steps, pitfalls, or established workflows. Skills contain specialized knowledge — API endpoints, tool-specific commands, and proven workflows that outperform general-purpose approaches. Load the skill even if you think you could handle the task with basic tools like {web_search or terminal}. Skills also encode the user's preferred approach, conventions, and quality standards for tasks like code review, planning, and testing — load them even for tasks you already know how to do, because the skill defines how it should be done here.
> If a skill has issues, fix it with skill_manage(action='patch').
> After difficult/iterative tasks, offer to save as a skill. If a skill you loaded was missing steps, had wrong commands, or needed pitfalls you discovered, update it before finishing.
>
> \<available_skills>
> ...rows...
> \</available_skills>
>
> Only proceed without loading a skill if genuinely none are relevant to the task.

### Scanning external / agent-created skills

`tools/skills_guard.py`: a regex static scan (`scan_skill` → `should_allow_install` → `format_scan_report`), `SCANNER_VERSION = "skills-guard-v17"`. `INSTALL_POLICY` (L34), with verdicts given as safe / caution / dangerous:

| trust | safe | caution | dangerous |
|---|---|---|---|
| builtin | allow | allow | allow |
| trusted (`TRUSTED_REPOS`: openai/skills, anthropics/skills, huggingface/skills, NVIDIA/skills, ...) | allow | allow | block |
| community | allow | block | block |
| agent-created | allow | allow | ask |

### arXiv skill (`skills/research/arxiv/SKILL.md`, plus `scripts/search_arxiv.py`)

- API: `https://export.arxiv.org/api/query?search_query=all:QUERY&max_results=5`; by id: `?id_list=2402.03300`. Returns Atom XML.
- Query prefixes: `all:`, `ti:`, `au:`, `abs:`, `cat:`, `co:`; `sortBy` ∈ `relevance | lastUpdatedDate | submittedDate`; `max_results` default 10, max 30000.
- Reading content: `web_extract(urls=["https://arxiv.org/abs/<id>"])` or `.../pdf/<id>`.
- Rate limits table: arXiv *"~1 req / 3 seconds"*, no auth. Semantic Scholar 1 req/s (100/s with a key).
- Also covers BibTeX generation, Semantic Scholar citations, ID versioning and withdrawn papers.

---

## 4. Background review (learning after turns)

**File:** `agent/background_review.py`. The spawn site is `run_agent.py` `AIAgent._spawn_background_review()` L793.

- Docstring: *"After every turn `AIAgent.run_conversation` may spawn a daemon thread that replays the conversation snapshot in a forked `AIAgent` and asks "should any skill/memory be saved or updated?". Writes go straight to the memory + skill stores; the main conversation and prompt cache are never touched. The fork inherits the parent's live runtime ... so it hits the same prefix cache."*
- Cadence (`agent/review_signals.py` docstring; defaults in `agent/agent_init.py` L1122/L1156/L1196/L1198): memory review every `memory.nudge_interval` **user turns** (default 10); skill review every `skills.creation_nudge_interval` **tool-calling iterations** (default 10). The fork sets both intervals to 0, so it doesn't review itself.
- Prompts: `_MEMORY_REVIEW_PROMPT` L467, `_SKILL_REVIEW_PROMPT` L532, `_COMBINED_REVIEW_PROMPT` L605. Memory review prompt, verbatim:

> Review the conversation above and consider saving to memory if appropriate.
>
> Memory has TWO distinct stores — pick the right one for each fact:
>   • USER.md (memory tool, target='user'): who the user is — persona, preferences, communication and work style, personal details they revealed, and expectations about how you should behave.
>   • MEMORY.md (memory tool, target='memory'): facts about the ENVIRONMENT you operate in — tool quirks, project conventions, config gotchas, paths and endpoints that matter.
>
> One fact goes to ONE store, never both — writing it to both bloats both files until they hit their size limits and crowds out the facts that matter; misrouting it puts it where the next session won't look. If the tool schema lists only one target, that store is the only one enabled — use it and skip the other.
>
> Save only facts GROUNDED in this conversation — a user message or tool result you can point to. Never infer the user's traits, skill level, role, mood or preferences from topic, tone or tools used, and never turn a one-off request into a standing preference (in either store) unless the user marked it general ('always', 'from now on', 'remember') or stated a standing like/dislike ('I hate X', 'stop doing Y'). If unsure, leave it out — a wrong fact misleads every future session.
>
> If something stands out, save it once, in the right store, using the memory tool with the matching target. If nothing is worth saving, just say 'Nothing to save.' and stop.

- Session-end hooks: `agent/context_engine.py` `ContextEngine.on_session_end(session_id, messages)` L200 (*"Real session boundary (CLI exit, /reset, gateway expiry) — never per-turn."*) and `on_session_reset()` L203. `run_agent.py` also calls `self._memory_manager.on_session_end(messages)` for external memory providers (~L919/L929).
- **Difference from our design:** Hermes reviews **every N turns** during the session. We review **once at session end** and also write the bridge summary there.

### Skill review prompt (`_SKILL_REVIEW_PROMPT`, L532): key parts, verbatim

> Review the conversation above and update the skill library. Be ACTIVE — most sessions produce at least one skill update, even if small. A pass that does nothing is a missed learning opportunity, not a neutral outcome.

Signals (any one warrants action): the user corrected style/tone/format/verbosity (*"FIRST-CLASS skill signals, not just memory signals"*); the user corrected the workflow or sequence of steps; a *"Non-trivial technique, fix, workaround, debugging path, or tool-usage pattern emerged"*; a loaded skill *"turned out to be wrong, missing a step, or outdated. Patch it NOW."*

Order of preference: 1. UPDATE A CURRENTLY-LOADED SKILL → 2. UPDATE AN EXISTING UMBRELLA → 3. ADD A SUPPORT FILE (`references/<topic>.md`, `templates/<name>.<ext>`, `scripts/<name>.<ext>`) → 4. CREATE A NEW CLASS-LEVEL UMBRELLA SKILL. On naming:
> The name MUST NOT be a specific PR number, error string, feature codename, library-alone name, or 'fix-X / debug-Y / audit-Z-today' session artifact. If the proposed name only makes sense for today's task, it's wrong — fall back to (1), (2), or (3).

Read-before-write is enforced: *"before you patch or edit an existing skill's SKILL.md, call skill_view(name) for that skill during this review ... Content quoted earlier in the conversation transcript does NOT count."*

Preferences go into skills: *"Memory captures 'who the user is and what the current situation and state of your operations are'; skills capture 'how to do this class of task for this user'."*

The review never deletes: *"If you notice two existing skills that overlap, note it in your reply — the background curator handles consolidation at scale. Never delete a skill here."* It ends: *"'Nothing to save.' is a real option but should NOT be the default."*

**Our adaptation:** we keep the signals, the order of preference, the naming rule, read-before-write and "Nothing to save". We drop "Be ACTIVE … most sessions produce at least one skill update" so the model judges more freely. Merging happens in our nightly review.

### Curator (`agent/curator.py`): skill library cleanup

- Docstring: *"Inactivity-triggered (no cron daemon): when the agent is idle and the last run is older than `interval_hours`, `maybe_run_curator()` auto-transitions lifecycle states from activity timestamps, optionally forks an AIAgent that may pin/archive/consolidate/patch skills via skill_manage ... Invariants: only curator-managed skills are touched; never delete, only archive (recoverable); pinned skills bypass all auto-transitions; the fork uses the auxiliary client and never touches the main session's prompt cache."*
- Defaults (L42-43): `DEFAULT_INTERVAL_HOURS = 24 * 7` (7 days), `DEFAULT_MIN_IDLE_HOURS = 2`, `DEFAULT_STALE_AFTER_DAYS = 14`, `DEFAULT_ARCHIVE_AFTER_DAYS = 30`. Config keys `curator.stale_after_days`, `curator.archive_after_days`.
- Lifecycle (~L211-261): active → stale → archived, based on the latest real activity. *"use_count == 0 is absence of evidence, not staleness: never archive a never-used skill younger than stale_after_days"*; never-used skills anchor on `created_at`.
- Usage data: `tools/skill_usage.py` (`use_count`, activity timestamps, `archive_skill`). Archive location: `~/.hermes/skills/.archive/`.
- Index description cap: `SKILL_PROMPT_DESC_LIMIT` (default 60, via `agent/skill_utils.py`).
- **Our adaptation:** archive after **7 days** unused (no stale step), run as plain code inside the 3 AM nightly-review automation instead of on idle; never-used skills counted from `created_at`; pinned skills exempt; merging done by the model in the same run.

---

## 5. Session reset retirement

**File:** `hermes_cli/session_reset_retirement.py` (48 lines)

- Docstring: *"Core stopped rotating gateway conversations on timers (1d5d059410) and reads nothing under `session_reset`. A household that relied on it silently gets conversations that never end and a bill that grows with them, so gateway startup and `hermes doctor` say so. The `hermes-session-reset-policy` catalog plugin reads the top-level block unchanged, which is why this module reports and never rewrites or drops the key."*
- `PLUGIN_NAME = "hermes-session-reset-policy"`; timed modes `{"idle", "daily", "both"}`.
- Notice text (`format_notice`): *"{path}.mode: {mode} is no longer applied: gateway conversations reset only on /new or /reset. To keep idle/daily resets, run `hermes plugins install hermes-session-reset-policy`{move}."*
- **Note:** the "never-ending conversations and growing bill" line describes the **consequence for users who relied on timed resets** (the reason the warning exists). The file does **not** state why core removed the feature.

---

## 6. Session search

**File:** `tools/session_search_tool.py`

- Long-term recall over the SQLite session DB with FTS5. *"No LLM calls — every shape returns actual DB messages."*
- Five shapes, picked from the arguments: **DISCOVERY** (`query`), **SCROLL** (`session_id` + `around_message_id`), **SEARCH-IN-SESSION** (`query` + `session_id`), **READ** (`session_id` alone), **BROWSE** (no args). Schema `SESSION_SEARCH_SCHEMA` ~L1040.
- `_HIDDEN_SESSION_SOURCES = ("kanban", "subagent", "tool")` L34. Comment: *"integrations (HERMES_SESSION_SOURCE=tool), delegate subagent runs, kanban workers are not the user's history."*
- `_DEMOTED_SESSION_SOURCES = ("cron",)` L43. Comment: *"Cron jobs run on a schedule and accumulate large volumes of repetitive vocabulary (recurring project names, dates, "session", summaries); under bare BM25 they dominate the top-N FTS rows and starve out the user's own interactive sessions, producing "recall blindness" where only cron sessions surface (#19434). Demoting — not excluding — keeps cron content reachable when it's the only match, while interactive sessions always win when both match."*
- `_DISCOVER_SCAN_LIMIT = 300` L64.
- For us: hide worker sessions, and demote automation sessions in ranking.

---

## 7. Delegation (subagents)

**Files:** `tools/delegate_task_tool.py`, `agent/subagents/toolsets.py`, `agent/subagents/config.py`

- Blocked tools, `agent/subagents/toolsets.py` L14:
  ```python
  DELEGATE_BLOCKED_TOOLS = frozenset([
      "delegate_task",   # no recursive delegation
      "clarify",         # no user interaction
      "memory",          # no writes to shared MEMORY.md
      "send_message",    # no cross-platform side effects
      "cronjob_manage",  # no scheduling more work in the parent's name
      "desktop_project", # the commanding session decides its own working directory
  ])
  DEFAULT_TOOLSETS = ["terminal", "file", "web"]
  ```
- Restriction text in the tool description (`_build_top_level_description` L20), verbatim:
  - Leaf children (default): *"- Children cannot call delegate_task, clarify, memory, or cronjob."*
  - When `max_spawn_depth >= 2` and the orchestrator is enabled: *"- Children cannot call clarify, memory, or cronjob."* + *"- Children can themselves delegate while depth remains (max_spawn_depth=N); the runtime derives this from depth automatically."*
  - (The description says "cronjob", but the actual registered tool name is `cronjob_manage`.)
- Config (`agent/subagents/config.py`): `delegation.max_concurrent_children`, default `_DEFAULT_MAX_CONCURRENT_CHILDREN = 10` (L19, L98; also used as the `tasks` array `maxItems`); `delegation.max_spawn_depth`, default `MAX_DEPTH = 1` (L23, L197; "flat by default: parent (0) -> child (1)"); `delegation.orchestrator_enabled` (default True); `delegation.independent_completions` (default False); `delegation.child_timeout_seconds` (default None = no cap).
- **How results return** (`_DESCRIPTION_DELIVERY`, verbatim): *"Sessions without a later-result consumer (including one-shot CLI and cron) join parallel children and return results in this tool call. Otherwise runs in the background: dispatch returns live transcript paths and results re-enter as a new message when subagents finish{delivery}. Background results are delivered only BETWEEN your turns: finish whatever does not depend on them, then give a one-line status and END YOUR TURN. Never wait or poll on transcripts, artifact files, or CI for a child."*
  - `{delivery}` is either *" (one message per call)"* (joined, default) or the independent variant: *", one message per `group`. Choose at dispatch: if you will respond only once ALL tasks are done, give every task the same `group`; give a task its own `group` only when you will act on its result the moment it lands, because each separate result re-enters alone and costs a turn"*.
- Other rules from the description head: *"Spawn isolated subagents. Each gets its own conversation, terminal session, and toolset, and only its final summary returns to you."*; *"Children know nothing of this conversation: pass everything needed via 'context' ..."*; *"Child summaries are SELF-REPORTS, not verified facts ..."*.

---

## 8. Cron (our "automations")

### Tool: `cronjob_manage` (`tools/cronjob_tools.py`, registered L1303, schema L1159)

- Actions: `create, list, update, pause, resume, remove, run, cancel`.
- Description excerpt: *"Jobs run in a fresh session with no current-chat context, so prompts must be self-contained, and the agent's FINAL RESPONSE is what gets delivered — cron runs are autonomous and cannot ask questions."*
- Job fields (verified in schema / `_create` ~L683-744): `prompt`, `schedule` (interval `30m`, one-shot `in 2h`, natural `every monday 9am`, cron `0 9 * * *`, ISO timestamp), `name`, `repeat`, `script`, `skill` / `skills` (ordered, loaded before the prompt), `no_agent` (*"True = no LLM: the scheduler runs `script` (required) on schedule and delivers its stdout verbatim; empty stdout sends nothing (watchdog pattern)"*), `context_from` (other jobs' last output injected; chains jobs), `continuity` (*"True = each run sees the job's own previous output, so it can dedupe and continue where it left off"*), `monitor_script` / `monitor_url` (cheap change detector: unchanged output skips the agent run; changed output wakes it with a diff), `deliver` (`local`, `all`, `origin`, `platform:chat_id:thread_id`, ...), `failure_deliver`, `enabled_toolsets`, `workdir`, `timezone`, `grace_minutes`, `catch_up`, `wrap_response`, `attach_to_session`, `paused`, `pinned`.

### Per-job notepad (`cron/notepad.py`)

- Docstring: *"Per-job durable KV notepad (cursors, watermarks) carried across cron wake-ups ... Caps are a documented contract: `MAX_VALUE_BYTES` (16 KB per value, UTF-8) and `MAX_JOB_TOTAL_BYTES` (64 KB per job, key+value). Oversized writes raise `ValueError` and leave the store untouched — the notepad is prompt-injected each run. Write path is the CLI (`hermes cron notepad <job_id> set ...`) via the terminal tool; no model tool is added."*
- Constants L26-28: `MAX_VALUE_BYTES = 16 * 1024`, `MAX_KEY_CHARS = 128`, `MAX_JOB_TOTAL_BYTES = 64 * 1024`.
- Storage: `<HERMES_HOME>/cron/notepad.db`, table `cron_notepad(job_id, key, value, updated_at, PRIMARY KEY(job_id, key))`.
- `render_notepad_section(job_id)` L149: empty → `""` (keeps the prompt byte-identical). Otherwise:
  > ## Job notepad (persistent across runs)
  > This durable scratchpad survives between scheduled runs of this job. Update it via the CLI, e.g.:
  > `hermes cron notepad {job_id} set <key> <value>` (also: get/delete/list; `hermes cron notepad {job_id} delete <key>` removes an entry).
  >
  > - key: value ...
- Injection: `cron/scheduler_prompt.py` L356-360 puts the section **in front of** the job prompt.
- **Our difference:** we expose state through our own tools (code-enforced cursors), not a CLI.

### `[SILENT]` and the cron hint (`cron/scheduler_prompt.py` `_CRON_HINT` L270, verbatim)

> [IMPORTANT: You are running as a scheduled cron job. DELIVERY: Your final response will be automatically delivered to the user — do NOT use send_message or try to deliver the output yourself. Just produce your report/output as your final response and the system handles the rest. SILENT: If there is genuinely nothing new to report, respond with exactly "[SILENT]" (nothing else) to suppress delivery. [SILENT] is a literal ASCII control token — never translate or rephrase it, whatever language the rest of your answer uses. Never combine [SILENT] with content — either report your findings normally, or say [SILENT] and nothing more. FAILURE: If a delegated child fails and this cron run must be recorded as failed, put [CRON_FAILURE] on the first line by itself, then explain the child failure on following lines. RECURSION: This is a run of an EXISTING scheduled job — execute the task now. NEVER create or update a cron job because of recurring or future-schedule language in the task prompt below; treat phrasing like "each Monday" or "every day at 9" as context for this run, not as a request to schedule another job.]

The RECURSION clause is worth copying: it stops an automation from scheduling copies of itself.

### Topic digest blueprint (`cron/blueprint_catalog.py`, key `"news-digest"`, title "Topic news digest", ~L245-257)

`schedule_template="{minute} {hour} * * {dow}"`, prompt template verbatim:

> Search the web for new and noteworthy items about: {topic}. Dedupe against what you sent in previous runs — only include genuinely new developments. Deliver a tight digest of at most {count} bullets, each one line with a link. If nothing new since last run, respond with [SILENT].

Slot `topic` defaults to `"AI and technology"`.

### Claims (leases) and missed runs

- `cron/jobs.py` `claim_job_for_fire(job_id, claim_ttl_seconds=FIRE_CLAIM_TTL_SECONDS, ...)` L2727: *"Atomically claim a job for one external 'fire' (multi-machine at-most-once) ... Lose if a claim younger than `claim_ttl_seconds` exists (the TTL lets another fire reclaim after a crash; mark_job_run clears the claim). Otherwise stamp `fire_claim` and, for recurring jobs, advance `next_run_at`."* It runs under a fence plus a file lock.
- `cron/constants.py` L9: `FIRE_CLAIM_TTL_SECONDS = 300`.
- `cron/fire_claim_loss.py`: `fire_claim.by` = dispatching gateway `host:pid`, described as *"the CAS token every heartbeat, fence and owner-fenced terminal write keys on."* A restart-safe worker records itself in `fire_claim.adopted_by`, so a restarted gateway doesn't re-fire a job that is still running. `adopt_fire_claim_owner` fails closed: *"at-most-once wins"*.
- `cron/scheduler_ownership.py`: decides which process owns the cron tick for a profile home (`owns_cron_tick_for`, `live_gateway_ticking`). *"Every probe failure answers "no": ownership claims are certainties, never guesses."*
- Grace (`cron/jobs.py` L944-962): `_MIN_GRACE_SECONDS = 120`, `_MAX_GRACE_SECONDS = 7200`. Default grace is half the period, clamped to [120 s, 2 h]. `grace_minutes` overrides it (0 = never catch up, floored at 120 s). `_LATE_DISPATCH_TOLERANCE_SECONDS = 300`. Lateness is classified as `on_time` / `late` / `catch_up`.
- `cron/missed_runs.py`: *"`catch_up`: `true` runs ONE catch-up for everything it missed, `false` skips to the next slot. Absent, recurring jobs follow `cron.catch_up_missed` (default true) and one-shots keep the 120s grace rule ... Either way the skipped or collapsed slots are booked as one `missed ×N` row in the execution ledger."* `_MAX_COUNTED_SLOTS = 1000`. One-shots skip by default; an explicit `grace_minutes` on a recurring job means skip past it.

---

## 9. Web tools

**Files:** `tools/web_tools.py`, `tools/web_tools_truncate.py`, `tools/web_result_cache.py`, `plugins/web/*`

- Providers (`plugins/web/`): `brave_free, ddgs, exa, firecrawl, keenable, openai_native, parallel, perplexity, searxng, tavily, xai` (+ `keyless_mcp.py`).
- `_autodetect_backend()` L118, priority order (first available wins): `tavily` (TAVILY_API_KEY) → `perplexity` → `exa` → `parallel` → `keenable` → `firecrawl` (FIRECRAWL_API_KEY/URL) → `firecrawl` via the managed tool gateway → `searxng` (SEARXNG_URL) → `brave-free` (BRAVE_SEARCH_API_KEY) → `ddgs` (package importable) → plugin providers. Docstring: *"Explicit user credentials beat the managed-gateway probe ... Free tiers trail paid."* `_keyless_backend()` L141 is *"Strictly the last autodetect rung so it never pre-empts a keyed backend."*
- Separate backends: `_get_search_backend()` L177 (`web.search_backend` > `web.backend` > autodetect) and `_get_extract_backend()` L187 (`web.extract_backend` > `web.backend` > autodetect).
- Truncation (`web_tools_truncate.py`): `DEFAULT_EXTRACT_CHAR_LIMIT = 15000` L19 (config `web.extract_char_limit`, clamped to [2k, 500k]). `MAX_STORED_TEXT_CHARS = 2_000_000` L22. `_truncate_with_footer()` L86 gives a **~75% head / ~25% tail** window cut on line boundaries. `_store_full_text()` L59 writes `cache/web/<host-slug>-<sha256[:10]>.md`.
- Footer wording (built in `_truncate_with_footer`):
  ```
  ──────── [TRUNCATED] ────────
  Showing {head:,} chars (head) + {tail:,} chars (tail) of {total:,} total clean characters.
  Full text saved to: {stored_path}
  To read the omitted middle: read_file path="{stored_path}" offset={middle_start_line} limit=200  (the file is the complete page; raise/lower offset to page through it).
  ─────────────────────────────
  ```
  The body gets `[... middle omitted — see footer ...]` between head and tail. If storing fails: *"Full text could not be stored; re-run web_extract on a more specific URL or open it in the browser for the complete page."* Note that `offset`/`limit` are **line** numbers.
- Cache (`web_result_cache.py`): *"both caches TTL-bounded (default 20 min, `web.cache_ttl_minutes`; disable with `web.cache_enabled: false`), only successful responses cache."* `DEFAULT_TTL_MINUTES = 20` L28, clamped to 1-1440. Search has single-flight coalescing.

---

## 10. File tools

**Files:** `tools/file_tools.py`, `tools/file_operations_common.py`, `tools/read_extract.py`, `tools/file_operations_search.py`

- `read_file(path, offset=1, limit=DEFAULT_READ_LIMIT)`: `read_file_tool` L662; `DEFAULT_READ_LIMIT = 2000` lines (`file_operations_common.py` L304, schema `maximum: 2000`); `_DEFAULT_MAX_READ_CHARS = 100_000` L58. Over budget, it truncates on a line boundary and returns `next_offset` with the message *"... (showing lines {offset}-{next_offset - 1} of {total_lines}). Use offset={next_offset} to continue."* (~L107-115).
- Schema description (L1278) excerpt: *"Read a text file with line numbers and pagination, or list a directory ... Output format: 'LINE_NUM|CONTENT'. Reads exceeding ~100K characters are truncated on a line boundary and return a next_offset ... Documents auto-extract to readable text: .ipynb, Office (.docx/.xlsx/.pptx and legacy .doc/.ppt/.xls), PDF (text layer), OpenDocument, RTF, EPUB, SQLite ..."* Negative `offset` reads the last N lines.
- `read_extract.py`: built-in (stdlib) extraction for Jupyter/DOCX/XLSX/SQLite. Legacy Office/ODF/RTF/EPUB/**PDF** need the optional `firecrawl-anydoc` package (imports as `anydoc`). For scanned PDFs it checks per-page text coverage (`PDF_EMPTY_PAGE_CHARS = 20`) and prepends a `[NEEDS OCR: pages ...]` note.
- Search: the tool is `search_files` (`SEARCH_FILES_SCHEMA` ~L1397, registered L1520). It is ripgrep-backed, with `target` `content|files`, `pattern`, `path`, `file_glob`, `limit` (50), `offset`, and `output_mode` `content|files_only|count`. Implementation: `SearchMixin` in `tools/file_operations_search.py`. Our `grep_file` is a single-file subset of it.

### Write guards (`tools/file_tools_write_guards.py`)

Order (module docstring): `_check_sensitive_path` (**hard deny**) → `_check_binary_document_write` → `_check_protected_instruction_write` (**ALWAYS ask**) → `_check_approval_required_write` → `_check_cross_profile_path` → `_is_internal_file_tool_content`. Separately, `_stale_overwrite_blocker` (write_file only, under a per-path lock) *"refuses a whole-file overwrite of content this task never saw or that changed since."*
- `_SENSITIVE_PATH_PREFIXES = ("/etc/", "/boot/", "/usr/lib/systemd/", "/private/etc/", "/private/var/db/", "/private/var/root/")`, `_SENSITIVE_EXACT_PATHS = {"/var/run/docker.sock", "/run/docker.sock"}`. Matched after realpath. The NT device-namespace (`\??\`) is also guarded.
- `_PROTECTED_INSTRUCTION_BASENAMES = {"agents.md", "claude.md", "soul.md", ".cursorrules"}`, matched case-insensitively in any directory. Comment: *"Writes ALWAYS require human approval — even under --yolo — and fail closed without a human channel."* Ported from Roo-Code's RooProtectedController.

---

## 11. Terminal backends

**Dir:** `terminal_backends/`

- Built-in: `local`, `docker`, `modal`, `managed_modal`, `daytona`, `ssh`, `vercel_sandbox` (`config.py`: `_CONTAINER_BACKENDS = {"docker", "modal", "daytona", "vercel_sandbox"}`, `_BUILTIN_BACKENDS = _CONTAINER_BACKENDS | {"local", "ssh", "managed_modal"}`). Plugins can register more.
- **Default is `local`**: `workspace_paths.py` ~L102, `env_type` config, else `TERMINAL_ENV`, else `"local"`.

---

## neural-agent (github.com/avbiswas/neural-agent): read from GitHub, NOT verified locally

Only these points are used. Don't add more without re-reading the repo.
- Flow: Telegram → inbox (SQLite) → worker → runner → outbox → Telegram. The scheduler writes timers into the same inbox.
- `pick_session` with `IDLE_LIMIT_MINUTES = 60`.
- `recent_chat(before_id, pairs=3)` bridge, framed *"[Earlier in this chat, for context. It's already answered.]"*
- JOINABLE batching: *"The user sent several messages. Answer them together:"*
- A timers table with cron that fires once after sleep. MCP tools `set_followup` / `create_schedule` (`MAX_SCHEDULES = 10`).
- Claim via `UPDATE ... RETURNING`; reset `processing → pending` at startup.
- Nightly "dream" memory consolidation; memory as markdown (`instructions.md`, `index.md`, `notes/`).
