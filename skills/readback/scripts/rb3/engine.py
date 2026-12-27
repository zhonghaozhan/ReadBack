"""A fresh, tool-restricted Codex process for each independent observation.

Nothing in this module downloads models. Running it uses the account of the
user's chosen CLI, which normally means sending the provided material to a
model service. Local-only preparation and report rendering do not call it.
"""

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
from pathlib import Path


# --web-search only controls the built-in tool. Account apps can expose a
# different search tool. Verify and disable BOTH surfaces, plus the old limits.
DISABLED_FEATURES = (
    "apps", "plugins", "shell_tool", "unified_exec", "host_skills_read", "shell_snapshot"
)
# On the locally inspected 0.180.0, unified_exec is a backend selection flag
# forced true even when shell_tool=false removes exec_command/write_stdin from
# the real model request. Keep its --disable flag; never waive a capability gate.
VERIFIED_BACKEND_VERSION = "codex-cli 0.180.0"
ITEM_EVENTS = frozenset(("item.started", "item.updated", "item.completed"))
PASSIVE_ITEMS = frozenset(("agent_message", "reasoning", "todo_list"))
TOOL_ITEMS = frozenset((
    "command_execution", "web_search", "mcp_tool_call", "dynamic_tool_call",
    "tool_call", "function_call", "custom_tool_call", "tool_search",
    "collab_tool_call", "file_change",
    "function_call_output", "custom_tool_call_output", "tool_search_output",
    "web_search_call", "image_generation_call", "local_shell_call", "sub_agent_activity",
))
EVENTS = frozenset((
    "thread.started", "turn.started", "turn.completed", "turn.failed", "error",
)) | ITEM_EVENTS
SAFETY_EVENTS = EVENTS | frozenset((
    "unknown_event", "invalid_event", "process_failed", "process_timeout",
    "process_error", "incomplete_response", "blocked_request",
))
UNKNOWN_TOOL = "<unknown-tool>"
TOOL_NAMES = {
    "search_service.web_run": "search_service.web_run",
    "mcp__codex_apps__search_service__web_run": "search_service.web_run",
    "mcp__codex_apps__search_service.web_run": "search_service.web_run",
    "mcp__codex_apps.search_service.web_run": "search_service.web_run",
    "web.run": "web.run", "web_run": "web.run",
    "tool_search": "tool_search", "tool_search.tool_search": "tool_search",
    "functions.tool_search": "tool_search",
    "shell": "shell", "shell_command": "shell", "exec_command": "exec_command",
    "apply_patch": "apply_patch",
}
SAFETY_MARKER = "tool-activity.json"
UNVERIFIED_MARKER = "reader-stop.json"
ERROR_CATEGORIES = frozenset((
    "authentication", "permission", "quota", "rate-limit", "model-unavailable",
    "schema-invalid", "model-configuration", "configuration-incompatible",
    "connection", "service-error", "timeout", "cancelled", "process-start-failed",
    "unclassified-provider-error",
))
PROVIDER_TYPES = frozenset((
    "invalid_request_error", "authentication_error", "rate_limit_error", "server_error",
    "api_error", "permission_error", "overloaded_error",
))


class ReaderError(ValueError):
    """Only fixed categories, public tool aliases, numeric status and booleans."""

    classification = "provider-error"

    def __init__(self, records=(), *, diagnostics=(), events=(), returncode=None, finished=False):
        safe = []
        for event, item, tool in records:
            row = (
                event if isinstance(event, str) and event in SAFETY_EVENTS else "unknown_event",
                item if isinstance(item, str) and item in TOOL_ITEMS else "<unknown-item>",
                tool if isinstance(tool, str) and tool in TOOL_NAMES.values() else UNKNOWN_TOOL,
            )
            if row not in safe and len(safe) < 8:
                safe.append(row)
        self.records = tuple(safe)
        self.diagnostics = []
        for row in diagnostics:
            code, status = row.get("category"), row.get("status")
            value = dict(category=code if isinstance(code, str) and code in ERROR_CATEGORIES else "unclassified-provider-error",
                         status=status if type(status) is int and 100 <= status <= 599 else None,
                         retryNotice=row.get("retryNotice") is True)
            if value not in self.diagnostics and len(self.diagnostics) < 8:
                self.diagnostics.append(value)
        self.event_categories = tuple(sorted({e for e in events if isinstance(e, str) and e in SAFETY_EVENTS} | {r[0] for r in safe}))
        self.returncode = returncode if type(returncode) is int and -255 <= returncode <= 255 else None
        self.finished = finished is True
        detail = "; ".join(f"event={e} item={i} tool={t}" for e, i, t in self.records)
        diagnosis = "; ".join(f"category={r['category']} status={r['status'] if r['status'] is not None else '<unknown-status>'}" for r in self.diagnostics)
        context = (" events=" + ",".join(self.event_categories) +
                   f" cli_exit={self.returncode if self.returncode is not None else '<unknown-exit>'} completed={str(self.finished).lower()}")
        if self.classification == "provider-error":
            message = ("ReadBack could not finish because the Codex service returned an error. No tool use was seen. "
                       "It will not retry on its own: fix the cause, then run the same command with --resume. "
                       "Codex 服务出错，没能读完；没有发现使用工具。它不会自动重试，解决后用同一条命令加 --resume 继续。 "
                       "Details: provider failure, tool=<none-observed>. " + diagnosis + context)
        else:
            confirmed = self.classification == "tool-activity"
            message = (("ReadBack stopped because a reader used a tool. " if confirmed else
                        "ReadBack stopped because a response could not be checked, so tool use cannot be ruled out. ") +
                       "Your paper may already have been passed to a tool. Do not resend, resume or start another run. " +
                       ("已停止：有读者使用了工具。" if confirmed else "已停止：有一次回答无法核对，不能排除使用了工具。") +
                       "论文内容可能已经传出去，请不要重发、恢复，也不要换文件夹重跑。 "
                       "Details: " + ("Tool activity rejected: " if confirmed else "Unverifiable response: ") +
                       (detail or "tool=<unknown-tool>") + ". " + diagnosis + context)
        super().__init__(message)


class ToolSafetyError(ReaderError):
    classification = "tool-activity"


class UnverifiableResponseError(ReaderError):
    classification = "unverifiable-response"


class ProviderError(ReaderError):
    classification = "provider-error"


def check_safety(root):
    # Never read a pre-existing marker: it could be a link or contain hostile text.
    if any(os.path.lexists(Path(root) / name) for name in (SAFETY_MARKER, UNVERIFIED_MARKER)):
        error = UnverifiableResponseError(events=("blocked_request",))
        print(error, file=sys.stderr, flush=True)
        raise error


def guarded_call(engine, root, prompt, images, schema):
    """Persist a content-free stop across CLI restarts, including repair calls.

    No configurable audit destination, tool-derived paths, append, or raw stream
    storage. Exclusive mode refuses links/hardlinks and never changes old files.
    """
    check_safety(root)
    try:
        return engine.call(prompt, images, schema)
    except (ToolSafetyError, UnverifiableResponseError) as exc:
        marker = Path(root) / (SAFETY_MARKER if isinstance(exc, ToolSafetyError) else UNVERIFIED_MARKER)
        payload = encode({"status": "blocked", "classification": exc.classification, "events": [
            dict(event=e, item=i, tool=t) for e, i, t in exc.records
        ], "event_categories": exc.event_categories, "diagnostics": exc.diagnostics,
           "cli_exit": exc.returncode, "completed": exc.finished}) + b"\n"
        try:
            fd = os.open(marker, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), 0o600)
            with os.fdopen(fd, "wb") as stream:
                stream.write(payload)
        except FileExistsError:
            pass
        except OSError:
            print("ReadBack: safety marker could not be saved; stop this run. "
                  "安全停止标记无法保存，请停止此运行。", file=sys.stderr, flush=True)
        raise


def digest(data):
    return hashlib.sha256(data).hexdigest()


def encode(data):
    return json.dumps(
        data, ensure_ascii=False, sort_keys=True, allow_nan=False, separators=(",", ":")
    ).encode()


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write(path, data):
    """Use exclusive creation. A retry must never silently replace evidence."""
    payload = encode(data)
    with Path(path).open("xb") as f:
        f.write(payload + b"\n")


def cli_version(binary):
    try:
        version = subprocess.check_output(
            [binary, "--version"], text=True, stderr=subprocess.DEVNULL, timeout=15
        ).strip()
        if not re.fullmatch(r"codex-cli [0-9]+\.[0-9]+\.[0-9]+(?:[-.+][A-Za-z0-9.-]{1,40})?", version):
            raise ValueError()
        return version
    except (ValueError, OSError, subprocess.SubprocessError, UnicodeError):
        raise ValueError("Cannot verify Codex CLI version; reading refused before any model request. "
                         "没能确认 Codex CLI 的版本，所以没有开始读，论文没有发出。") from None


def find_cli(binary=None):
    candidates = (
        [binary]
        if binary
        else [
            str(Path(p) / "codex")
            for p in os.get_exec_path()
            if p and Path(p).is_absolute()
        ]
    )
    skipped, reason = False, "cli-not-found"
    for name in dict.fromkeys(candidates):
        exe = shutil.which(name)
        if not exe:
            continue
        required = (
            "--no-read-memories",
            "--no-subagents",
            "--ignore-user-config",
            "--web-search",
            "--output-schema",
            "--ephemeral",
            "--json",
            "--disable",
            "--sandbox",
            "--skip-git-repo-check",
            "--effort",
        )
        try:
            # These two commands are local capability checks, with no prompt,
            # images, schema or source path. Never probe by submitting a paper.
            with tempfile.TemporaryDirectory(prefix="rb-cli-check-") as temp:
                info = subprocess.run(
                    [exe, "exec", "--help"], cwd=temp,
                    stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                    text=True, timeout=20,
                )
                if info.returncode or not all(k in info.stdout for k in required):
                    reason = "required-options-missing"
                    if binary:
                        break
                    skipped = True
                    continue
                flags = [part for f in DISABLED_FEATURES for part in ("--disable", f)]
                features = subprocess.run(
                    [exe, "features", "list", *flags], cwd=temp,
                    stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                    text=True, timeout=20,
                )
                states = {}
                duplicate = False
                for line in features.stdout.splitlines():
                    parts = line.split()
                    if len(parts) >= 3 and parts[0] in DISABLED_FEATURES:
                        # Duplicate, missing, or still-enabled flags fail closed.
                        if parts[0] in states:
                            duplicate = True
                            break
                        states[parts[0]] = parts[-1]
                valid = (not features.returncode and not duplicate and
                         all(states.get(f) in ("false", "true") for f in DISABLED_FEATURES))
                capabilities_off = all(states.get(f) == "false" for f in DISABLED_FEATURES if f != "unified_exec")
                backend_ok = states.get("unified_exec") == "false" or (
                    states.get("unified_exec") == "true" and cli_version(exe) == VERIFIED_BACKEND_VERSION
                )
                if valid and capabilities_off and backend_ok:
                    if skipped:
                        print("ReadBack: skipped incompatible PATH CLI before reading; selected a capability-checked CLI. "
                              "Use --codex PATH to pin it. No open-tool fallback. "
                              "跳过了一个不兼容的 Codex CLI，改用另一个检查合格的版本；可以用 --codex 指定。", file=sys.stderr, flush=True)
                    return str(Path(exe).absolute())
                reason = "required-feature-state-unverified"
        except (OSError, subprocess.SubprocessError, UnicodeError, ValueError):
            reason = "local-capability-check-failed"
        # An explicit --codex never selects a different executable. PATH search
        # only selects a compatible CLI, with a visible notice after any skip.
        if binary:
            break
        skipped = True
    raise ValueError(
        "Read refused: cannot verify isolated Codex exec and --disable apps / --disable plugins "
        "(locally inspected: 0.180.0). No model request sent; no open-tool fallback. "
        "Use --codex PATH with a compatible CLI, or prepare/report offline. "
        "没有开始读，论文没有发出：没能确认 Codex CLI 可以关掉联网和插件。请换用兼容的版本，或用 --codex 指定。 "
        "reason=" + reason
    )


def _tool_name(item):
    # Exact aliases only. A syntactically valid tool name may itself be a query,
    # identity, URL or terminal escape; never echo an arbitrary name or server.
    if item.get("server") == "search_service" and item.get("tool") == "web_run":
        return "search_service.web_run"
    for key in ("tool", "tool_name", "name"):
        value = item.get(key)
        if isinstance(value, str) and value in TOOL_NAMES:
            return TOOL_NAMES[value]
        if isinstance(value, dict):
            name = value.get("name")
            if isinstance(name, str) and name in TOOL_NAMES:
                return TOOL_NAMES[name]
    function = item.get("function")
    if isinstance(function, dict):
        name = function.get("name")
        if isinstance(name, str) and name in TOOL_NAMES:
            return TOOL_NAMES[name]
    return UNKNOWN_TOOL


def provider_diagnostic(event):
    """Classify only error fields in memory. Never return their original text."""
    parts, status = [], None
    for value in (event, event.get("error")):
        if isinstance(value, str):
            parts.append(value)
        elif isinstance(value, dict):
            for key in ("message", "code"):
                if isinstance(value.get(key), str):
                    parts.append(value[key][:40000])
            # Parameter names are only inspected against this fixed set; no
            # parameter or value is returned to diagnostics or written to disk.
            if value.get("param") in ("reasoning.effort", "text.format", "response_format", "json_schema"):
                parts.append(value["param"])
            for key in ("status", "status_code", "http_status"):
                if type(value.get(key)) is int and 100 <= value[key] <= 599:
                    status = value[key]
    text = " ".join(parts).lower()
    if status is None:
        match = re.search(r"\b(?:http(?:/\d(?:\.\d)?)?\s+|status(?: code)?\s*[:=]?\s*)([1-5]\d{2})\b", text)
        if match:
            status = int(match[1])
    category = "unclassified-provider-error"
    rules = (
        ("quota", r"insufficient_quota|usage.limit|quota|billing|credits|payment required"),
        ("authentication", r"unauthorized|authentication|not.logged.in|log.in.again|login.required|invalid.api.key|account.deactivated"),
        ("rate-limit", r"rate.limit|too.many.requests"),
        ("schema-invalid", r"invalid_json_schema|invalid.{0,60}schema|schema.{0,80}(?:invalid|required|unsupported)|(?:unsupported|unknown).{0,80}(?:response_format|json_schema|text\.format)|(?:response_format|json_schema|text\.format).{0,80}(?:not.supported|incompatible)"),
        ("model-configuration", r"reasoning.{0,50}effort|effort.{0,80}(?:not.supported|unsupported)|context_length_exceeded"),
        ("model-unavailable", r"model_not_found|model.{0,100}(?:not.found|not.available|does.not.exist|not.supported|not.recognized)|unsupported.model"),
        ("configuration-incompatible", r"unknown.option|unknown.feature|invalid.config|config.{0,70}not.supported|unsupported_parameter"),
        ("permission", r"permission.denied|access.denied|not.authorized"),
        ("connection", r"reconnect|connection|connect.error|error.sending.request|stream.disconnected|transport.error|timed.out|timeout|tls.error|dns.error"),
        ("service-error", r"internal.server.error|service.unavailable"),
    )
    for label, pattern in rules:
        if re.search(pattern, text):
            category = label
            break
    if category == "unclassified-provider-error":
        category = {401: "authentication", 402: "quota", 403: "permission", 429: "rate-limit",
                    500: "service-error", 502: "connection", 503: "service-error", 504: "connection"}.get(status, category)
    retry = category in ("connection", "rate-limit", "service-error") and bool(re.search(r"reconnect|retrying|will retry", text))
    return dict(category=category, status=status, retryNotice=retry)


def audit_events(stdout, stderr=""):
    """Scan the whole stream, keeping tool evidence separate from failures.

    Only structured event/item envelopes are traversed. JSON-looking prose is
    never reparsed; provider text is used solely for fixed, in-memory diagnostics.
    """
    events = []
    report = dict(tools=[], unknown=set(), diagnostics=[], supplemental=[], categories=set())

    def unknown(category):
        report["unknown"].add(category)
        report["categories"].add(category)

    def tool(kind, item, name):
        row = (kind, item, name)
        if row not in report["tools"] and len(report["tools"]) < 8:
            report["tools"].append(row)

    def diagnose(value, key="diagnostics"):
        row = provider_diagnostic(value)
        if row not in report[key] and len(report[key]) < 8:
            report[key].append(row)

    for source, strict in ((stdout, True), (stderr, False)):
        if isinstance(source, bytes):
            source = source.decode("utf-8", errors="replace")
        for line in (source or "").splitlines():
            if not line.strip():
                continue
            try:
                event = json.loads(line)
            except (ValueError, RecursionError):
                if strict:
                    unknown("invalid_event")
                else:
                    value = provider_diagnostic(dict(message=line))
                    if value["category"] != "unclassified-provider-error" and value not in report["supplemental"] and len(report["supplemental"]) < 8:
                        report["supplemental"].append(value)
                continue
            if not isinstance(event, dict):
                if strict:
                    unknown("invalid_event")
                continue
            raw = event.get("type")
            kind = raw if isinstance(raw, str) and raw in EVENTS else "unknown_event"
            report["categories"].add(kind)
            if strict:
                events.append(event)
            if kind == "unknown_event" and (strict or "type" in event):
                unknown(kind)
            if kind in ("turn.failed", "error"):
                diagnose(event)
            if kind in ITEM_EVENTS:
                item = event.get("item")
                if not isinstance(item, dict) or not isinstance(item.get("type"), str) or item["type"] not in PASSIVE_ITEMS | TOOL_ITEMS | {"error"}:
                    unknown(kind)
            pending, count = [(event, False, kind in ("error", "turn.failed"))], 0
            while pending:
                value, item_position, provider_blob = pending.pop()
                count += 1
                if count > 50000:
                    unknown("invalid_event")
                    break
                if isinstance(value, list):
                    pending.extend((v, item_position, provider_blob) for v in value if isinstance(v, (dict, list)))
                elif isinstance(value, dict):
                    raw_type = value.get("type")
                    item_type = raw_type if isinstance(raw_type, str) else ""
                    if item_type in TOOL_ITEMS:
                        tool(kind, item_type, _tool_name(value))
                    elif item_type in ("error", "turn.failed") and value is not event:
                        diagnose(value)
                    elif (item_position or (item_type and value is not event and not provider_blob)) and item_type not in (
                        PASSIVE_ITEMS | EVENTS | PROVIDER_TYPES | {"text", "input_text", "output_text", "summary_text", "reasoning_text"}
                    ):
                        unknown(kind)
                    elif not provider_blob and any(key in value for key in ("tool", "tool_name", "function")):
                        unknown(kind)
                    for key, child in value.items():
                        if key in ("tool_call", "tool_calls", "function_call", "function_calls") and child:
                            if provider_blob:
                                unknown(kind)
                            else:
                                tool(kind, "function_call" if key.startswith("function") else "tool_call",
                                     _tool_name(child) if isinstance(child, dict) else UNKNOWN_TOOL)
                        if isinstance(child, (dict, list)):
                            envelope = key in ("item", "event", "events") or (key == "items" and item_type != "todo_list")
                            pending.append((child, envelope, False if envelope else provider_blob or
                                            (key == "error" and item_type in ("error", "turn.failed"))))
    return events, report


def audited_failure(events, report, *, returncode=None, extra_category=None, extra_event=None):
    finished = any(e.get("type") == "turn.completed" for e in events)
    categories = set(report["categories"])
    diagnostics = list(report["diagnostics"])
    if extra_category:
        diagnostics.append(dict(category=extra_category))
    if extra_event:
        categories.add(extra_event)
    if returncode:
        categories.add("process_failed")
    provider_failed = (bool(returncode) or bool(extra_category) or "turn.failed" in categories or
                       (bool(diagnostics) and (not finished or not all(d.get("retryNotice") for d in diagnostics))))
    if provider_failed:
        diagnostics.extend(report["supplemental"])
    context = dict(diagnostics=diagnostics, events=categories, returncode=returncode, finished=finished)
    # Tool evidence always comes first, but all later types and error categories
    # remain in the fixed summary, regardless of their order in the stream.
    if report["tools"]:
        return ToolSafetyError(report["tools"], **context)
    if report["unknown"]:
        return UnverifiableResponseError(**context)
    if provider_failed:
        return ProviderError(**context)
    return None


def parse_events(stdout, stderr="", *, returncode=0):
    events, report = audit_events(stdout, stderr)
    failure = audited_failure(events, report, returncode=returncode)
    if failure:
        raise failure
    thread, messages = None, []
    finished = any(e.get("type") == "turn.completed" for e in events)
    try:
        for event in events:
            kind = event.get("type")
            if kind == "thread.started":
                if thread is not None or not isinstance(event.get("thread_id"), str) or not event["thread_id"]:
                    raise ValueError()
                thread = event["thread_id"]
            elif kind == "item.completed":
                item = event["item"]
                if item["type"] == "agent_message" and item.get("phase") != "commentary":
                    messages.append(item.get("text"))
        if not finished or not thread or len(messages) != 1 or not isinstance(messages[0], str):
            raise ValueError()
        answer = json.loads(messages[0])
    except (ValueError, TypeError, RecursionError, KeyError):
        raise UnverifiableResponseError(events=(*report["categories"], "incomplete_response"),
                                        diagnostics=report["diagnostics"], returncode=returncode, finished=finished) from None
    if report["diagnostics"]:
        notice = ProviderError(diagnostics=report["diagnostics"], events=report["categories"], returncode=returncode, finished=True)
        detail = "; ".join(f"category={r['category']} status={r['status'] if r['status'] is not None else '<unknown-status>'}" for r in notice.diagnostics)
        print("ReadBack: the Codex service had a brief problem and then finished normally. No tool use was seen. "
              "Codex 服务中途短暂出错，随后正常完成，没有发现使用工具。 "
              "Details: recovered provider notice, " + detail + " cli_exit=0 completed=true tool=<none-observed>.", file=sys.stderr, flush=True)
    return thread, answer


def start_reader(cmd, root):
    """The only place a reader process is started."""
    return subprocess.Popen(cmd, cwd=root, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, encoding="utf-8", errors="replace")


class Codex:
    def __init__(self, model=None, binary=None):
        self.binary = find_cli(binary)
        self.model = model
        self._lock = threading.Lock()
        self._unsafe = None
        self.version = cli_version(self.binary)
        self.spec = {
            "provider": "codex",
            "model": model,
            "version": self.version,
            "effort": "medium",
        }

    def _run(self, cmd, prompt, root):
        # The last stop check and the launch share the lock, so no reader can start
        # once another one has recorded a stop. Waiting for the answer is outside it.
        with self._lock:
            if self._unsafe:
                raise self._unsafe
            process = start_reader(cmd, root)
        with process:
            try:
                stdout, stderr = process.communicate(prompt, timeout=480)
            except BaseException:
                process.kill()
                raise
        return stdout, stderr, process.returncode

    def call(self, prompt, images, schema):
        with self._lock:
            if self._unsafe:
                print(self._unsafe, file=sys.stderr, flush=True)
                raise self._unsafe
        # Never provide the manuscript path, run directory, evaluations, or project context.
        with tempfile.TemporaryDirectory(prefix="rb-reader-") as temp:
            root = Path(temp)
            write(root / "format.json", schema)
            cmd = [
                self.binary,
                "exec",
                "--no-subagents",
                "--ignore-user-config",
                "--no-read-memories",
                "--web-search",
                "disabled",
                "--ephemeral",
                "--skip-git-repo-check",
                "--sandbox",
                "read-only",
                "--json",
                "--output-schema",
                "format.json",
                "--effort",
                self.spec["effort"],
            ]
            for feature in DISABLED_FEATURES:
                cmd += ["--disable", feature]
            if self.model:
                cmd += ["--model", self.model]
            for i, data in enumerate(images):
                name = f"image-{i + 1:02}.png"
                (root / name).write_bytes(data)
                cmd += ["--image", name]
            try:
                stdout, stderr, returncode = self._run(cmd + ["-"], prompt, root)
                answer = parse_events(stdout, stderr, returncode=returncode)
                with self._lock:
                    if self._unsafe:
                        raise self._unsafe
                return answer
            except subprocess.TimeoutExpired as exc:
                events, report = audit_events(exc.stdout, exc.stderr)
                error = audited_failure(events, report, extra_category="timeout", extra_event="process_timeout")
            except subprocess.SubprocessError as exc:
                events, report = audit_events(getattr(exc, "stdout", ""), getattr(exc, "stderr", ""))
                error = audited_failure(events, report, returncode=getattr(exc, "returncode", None),
                                        extra_category="unclassified-provider-error", extra_event="process_error")
            except OSError:
                error = ProviderError(diagnostics=[dict(category="process-start-failed")], events=("process_error",))
            except KeyboardInterrupt:
                error = ProviderError(diagnostics=[dict(category="cancelled")], events=("process_error",))
            except ReaderError as exc:
                error = exc
            with self._lock:
                # Confirmed tool activity is never replaced by a later, weaker error.
                if self._unsafe is None or isinstance(error, ToolSafetyError):
                    self._unsafe = error
            print(error, file=sys.stderr, flush=True)
            raise error from None
