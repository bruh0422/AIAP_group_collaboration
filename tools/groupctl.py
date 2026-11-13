#!/usr/bin/env python3
"""
groupctl.py - Multi-Agent Group Collaboration CLI (Protocol Version 0.1)

A deterministic, dependency-free collaboration helper tool for human + AI pairs.
Provides mechanical Git inspection, member registration, immutable event publishing,
change inspection, test execution, and finalization bookkeeping.

Strictly follows specifications:
- specs/01_architecture_and_workflow.md
- specs/02_repository_contract.md
- specs/03_event_format_contract.md
- specs/05_command_procedures.md
- specs/06_agent_behavior_specification.md
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
import secrets
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

PROTOCOL_VERSION = "0.1"
DEFAULT_GROUP_JSON = ".group/group.json"
DEFAULT_ASSIGNMENT = ".group/assignment/assignment.md"


def get_repo_root() -> Path:
    """Locate the git repository root or fallback to current directory."""
    try:
        res = subprocess.run(
            ["git", "rev-parse", "--show-toplevel"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=True,
        )
        return Path(res.stdout.strip()).resolve()
    except (subprocess.CalledProcessError, FileNotFoundError):
        return Path.cwd().resolve()


REPO_ROOT = get_repo_root()
GROUP_DIR = REPO_ROOT / ".group"
MEMBERS_DIR = GROUP_DIR / "members"
EVENTS_DIR = GROUP_DIR / "events"
FINAL_DIR = GROUP_DIR / "final"
LOCAL_DIR = GROUP_DIR / "local"
GROUP_CONFIG_PATH = GROUP_DIR / "group.json"
LOCAL_CONFIG_PATH = LOCAL_DIR / "config.json"


# ============================================================================
# Git Utilities
# ============================================================================


def run_git(args: List[str], check: bool = False) -> Tuple[int, str, str]:
    """Execute git command within repository root."""
    try:
        proc = subprocess.run(
            ["git", "-C", str(REPO_ROOT)] + args,
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
        if check and proc.returncode != 0:
            raise RuntimeError(f"git {' '.join(args)} failed: {proc.stderr.strip()}")
        return proc.returncode, proc.stdout.strip(), proc.stderr.strip()
    except FileNotFoundError:
        return 127, "", "git executable not found"


def get_git_info(canonical_branch: str = "main") -> Dict[str, Any]:
    """Extract current git state, branch, commit, dirty status, and ahead/behind counts."""
    # Current branch or commit
    rc, branch, _ = run_git(["symbolic-ref", "--short", "-q", "HEAD"])
    if rc != 0:
        rc2, head_commit, _ = run_git(["rev-parse", "--short", "HEAD"])
        current_branch = f"detached-{head_commit}" if rc2 == 0 else "unknown"
    else:
        current_branch = branch

    _, full_commit, _ = run_git(["rev-parse", "HEAD"])
    _, short_commit, _ = run_git(["rev-parse", "--short", "HEAD"])

    # Dirty status
    _, status_out, _ = run_git(["status", "--porcelain"])
    dirty = bool(status_out.strip())
    dirty_files = [line.strip() for line in status_out.splitlines() if line.strip()]

    # Canonical branch info
    _, canonical_commit, _ = run_git(["rev-parse", canonical_branch])
    ahead, behind = 0, 0
    if canonical_commit and full_commit and canonical_commit != full_commit:
        rc_ab, ab_out, _ = run_git(
            ["rev-list", "--left-right", "--count", f"{canonical_branch}...HEAD"]
        )
        if rc_ab == 0 and ab_out:
            parts = ab_out.split()
            if len(parts) == 2:
                behind = int(parts[0])
                ahead = int(parts[1])

    return {
        "branch": current_branch,
        "commit": full_commit or None,
        "short_commit": short_commit or None,
        "dirty": dirty,
        "dirty_files_count": len(dirty_files),
        "dirty_files": dirty_files[:20],
        "canonical_branch": canonical_branch,
        "canonical_commit": canonical_commit or None,
        "ahead": ahead,
        "behind": behind,
    }


# ============================================================================
# Group Contract & Identity
# ============================================================================


def load_group_config() -> Dict[str, Any]:
    """Load .group/group.json configuration."""
    if not GROUP_CONFIG_PATH.exists():
        return {
            "protocol_version": PROTOCOL_VERSION,
            "group_id": "G-01",
            "canonical_branch": "main",
            "assignment_file": DEFAULT_ASSIGNMENT,
        }
    with open(GROUP_CONFIG_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def save_group_config(config: Dict[str, Any]) -> None:
    GROUP_CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(GROUP_CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(config, f, indent=2, ensure_ascii=False)
        f.write("\n")


def load_local_config() -> Dict[str, Any]:
    """Load local configuration (e.g. active person_id) from .group/local/config.json."""
    if not LOCAL_CONFIG_PATH.exists():
        return {}
    try:
        with open(LOCAL_CONFIG_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def save_local_config(config: Dict[str, Any]) -> None:
    LOCAL_CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(LOCAL_CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(config, f, indent=2, ensure_ascii=False)
        f.write("\n")


def get_active_person_id(override: Optional[str] = None) -> str:
    """Determine active person_id from argument, env var, local config, or member files."""
    if override:
        return override
    env_id = os.environ.get("GROUP_PERSON_ID")
    if env_id:
        return env_id
    local_cfg = load_local_config()
    if local_cfg.get("person_id"):
        return str(local_cfg["person_id"])
    members = list_members()
    if len(members) == 1:
        return members[0]["person_id"]
    return "UNKNOWN"


def list_members() -> List[Dict[str, Any]]:
    """List all registered members in .group/members/."""
    if not MEMBERS_DIR.exists():
        return []
    res = []
    for p in sorted(MEMBERS_DIR.glob("*.json")):
        try:
            with open(p, "r", encoding="utf-8") as f:
                data = json.load(f)
                res.append(data)
        except Exception:
            continue
    return res


# ============================================================================
# Event Storage & Validation
# ============================================================================

ALLOWED_EVENT_TYPES = {
    "change_published",
    "finding",
    "question",
    "answer",
    "review",
    "test_result",
    "integration_result",
    "blocker",
    "final_candidate",
    "final_result",
}

REVIEW_VERDICTS = {"accept", "accept_with_changes", "reject", "needs_more_evidence"}
TEST_AUTOMATED_RESULTS = {"pass", "fail", "partial", "not_available"}
INTEGRATION_RESULTS = {"success", "failed", "needs_human"}
FINAL_STATUSES = {"completed", "completed_with_known_limitations"}


def generate_event_id(person_id: str, timestamp_utc: Optional[datetime.datetime] = None) -> str:
    """Generate canonical event ID: E-<UTC timestamp>-<person_id>-<4-hex>."""
    if timestamp_utc is None:
        timestamp_utc = datetime.datetime.now(datetime.timezone.utc)
    ts_str = timestamp_utc.strftime("%Y%m%dT%H%M%SZ")
    suffix = secrets.token_hex(2)
    clean_person = person_id.replace("/", "_").replace(" ", "_")
    return f"E-{ts_str}-{clean_person}-{suffix}"


def validate_event(event: Dict[str, Any]) -> None:
    """Strictly validate an event against specs/03_event_format_contract.md."""
    # Common required fields
    common_fields = [
        "protocol_version",
        "event_id",
        "event_type",
        "group_id",
        "person_id",
        "created_at",
        "related_events",
    ]
    for field in common_fields:
        if field not in event:
            raise ValueError(f"Missing required envelope field: '{field}'")

    if event["protocol_version"] != PROTOCOL_VERSION:
        raise ValueError(
            f"Unsupported protocol_version: {event['protocol_version']} (expected {PROTOCOL_VERSION})"
        )

    event_type = event["event_type"]
    if event_type not in ALLOWED_EVENT_TYPES:
        raise ValueError(f"Invalid event_type: '{event_type}'. Allowed: {sorted(ALLOWED_EVENT_TYPES)}")

    if not isinstance(event.get("related_events"), list):
        raise ValueError("'related_events' must be a list of strings")

    # Specific event validations
    if event_type == "change_published":
        req = ["change_id", "branch", "commit", "summary", "files_changed", "interface_changes", "tests_run", "proposed_for_integration"]
        for r in req:
            if r not in event:
                raise ValueError(f"change_published missing required field: '{r}'")
        if not isinstance(event["files_changed"], list):
            raise ValueError("'files_changed' must be a list")
        if not isinstance(event["interface_changes"], list):
            raise ValueError("'interface_changes' must be a list")
        if not isinstance(event["tests_run"], list):
            raise ValueError("'tests_run' must be a list")
        if not isinstance(event["proposed_for_integration"], bool):
            raise ValueError("'proposed_for_integration' must be a boolean")

    elif event_type == "finding":
        if "summary" not in event:
            raise ValueError("finding missing required field: 'summary'")
        if "evidence" not in event or not isinstance(event["evidence"], list):
            raise ValueError("finding missing required list field: 'evidence'")

    elif event_type == "question":
        if "question_id" not in event or "text" not in event:
            raise ValueError("question missing required fields: 'question_id', 'text'")
        if not isinstance(event.get("blocking", False), bool):
            raise ValueError("'blocking' must be a boolean")

    elif event_type == "answer":
        if "question_id" not in event or "text" not in event:
            raise ValueError("answer missing required fields: 'question_id', 'text'")

    elif event_type == "review":
        req = ["change_id", "verdict", "summary", "issues", "tests_run"]
        for r in req:
            if r not in event:
                raise ValueError(f"review missing required field: '{r}'")
        if event["verdict"] not in REVIEW_VERDICTS:
            raise ValueError(f"Invalid review verdict '{event['verdict']}'. Allowed: {sorted(REVIEW_VERDICTS)}")
        if not isinstance(event["issues"], list) or not isinstance(event["tests_run"], list):
            raise ValueError("'issues' and 'tests_run' must be lists")

    elif event_type == "test_result":
        req = ["scope", "commit", "commands", "automated_result", "passed", "failed", "skipped", "summary"]
        for r in req:
            if r not in event:
                raise ValueError(f"test_result missing required field: '{r}'")
        if event["automated_result"] not in TEST_AUTOMATED_RESULTS:
            raise ValueError(f"Invalid automated_result '{event['automated_result']}'. Allowed: {sorted(TEST_AUTOMATED_RESULTS)}")
        for num_f in ["passed", "failed", "skipped"]:
            if not isinstance(event[num_f], int):
                raise ValueError(f"'{num_f}' in test_result must be an integer")
        if not isinstance(event["commands"], list):
            raise ValueError("'commands' must be a list")
        if not isinstance(event.get("human_checks_required", []), list):
            raise ValueError("'human_checks_required' must be a list")

    elif event_type == "integration_result":
        req = ["change_id", "target_branch", "result", "conflicts", "verification", "summary"]
        for r in req:
            if r not in event:
                raise ValueError(f"integration_result missing required field: '{r}'")
        if event["result"] not in INTEGRATION_RESULTS:
            raise ValueError(f"Invalid integration result '{event['result']}'. Allowed: {sorted(INTEGRATION_RESULTS)}")
        if not isinstance(event["conflicts"], list):
            raise ValueError("'conflicts' must be a list")
        if not isinstance(event["verification"], dict):
            raise ValueError("'verification' must be a dict (e.g. {'build': 'pass', 'tests': 'pass', 'semantic_review': 'pass'})")

    elif event_type == "blocker":
        if "summary" not in event or "requested_action" not in event:
            raise ValueError("blocker missing required fields: 'summary', 'requested_action'")

    elif event_type == "final_candidate":
        req = ["canonical_commit", "candidate_report_path", "tests_considered", "known_issues", "summary"]
        for r in req:
            if r not in event:
                raise ValueError(f"final_candidate missing required field: '{r}'")

    elif event_type == "final_result":
        req = ["canonical_commit", "final_report_path", "test_evidence", "known_limitations", "initiated_by", "summary"]
        for r in req:
            if r not in event:
                raise ValueError(f"final_result missing required field: '{r}'")


def write_event_file(event: Dict[str, Any]) -> Path:
    """Validate and write immutable event JSON to .group/events/<event_id>.json."""
    validate_event(event)
    EVENTS_DIR.mkdir(parents=True, exist_ok=True)
    filename = f"{event['event_id']}.json"
    file_path = EVENTS_DIR / filename
    if file_path.exists():
        raise FileExistsError(f"Event file '{filename}' already exists! Event files are strictly immutable.")
    with open(file_path, "w", encoding="utf-8") as f:
        json.dump(event, f, indent=2, ensure_ascii=False)
        f.write("\n")
    return file_path


def load_all_events() -> List[Dict[str, Any]]:
    """Load and parse all event files under .group/events/, sorted chronologically."""
    if not EVENTS_DIR.exists():
        return []
    events = []
    for p in sorted(EVENTS_DIR.glob("*.json")):
        try:
            with open(p, "r", encoding="utf-8") as f:
                data = json.load(f)
                events.append(data)
        except Exception as e:
            sys.stderr.write(f"Warning: could not parse event {p.name}: {e}\n")
    events.sort(key=lambda x: (x.get("created_at", ""), x.get("event_id", "")))
    return events


# ============================================================================
# CLI Command Implementations
# ============================================================================


def cmd_init(args: argparse.Namespace) -> int:
    """Initialize repository skeleton and .group directory contract."""
    GROUP_DIR.mkdir(parents=True, exist_ok=True)
    (GROUP_DIR / "assignment").mkdir(parents=True, exist_ok=True)
    MEMBERS_DIR.mkdir(parents=True, exist_ok=True)
    EVENTS_DIR.mkdir(parents=True, exist_ok=True)
    FINAL_DIR.mkdir(parents=True, exist_ok=True)
    LOCAL_DIR.mkdir(parents=True, exist_ok=True)

    # .gitkeep files
    for d in [MEMBERS_DIR, EVENTS_DIR, FINAL_DIR, LOCAL_DIR]:
        gk = d / ".gitkeep"
        if not gk.exists():
            gk.touch()

    # group.json
    cfg = load_group_config()
    if args.group_id:
        cfg["group_id"] = args.group_id
    if args.canonical_branch:
        cfg["canonical_branch"] = args.canonical_branch
    save_group_config(cfg)

    # assignment.md
    assign_path = REPO_ROOT / cfg.get("assignment_file", DEFAULT_ASSIGNMENT)
    if not assign_path.exists():
        assign_path.parent.mkdir(parents=True, exist_ok=True)
        with open(assign_path, "w", encoding="utf-8") as f:
            f.write("# Group Collaboration Assignment\n\nObjective: Multi-agent group collaboration (v0.1).\n")

    print(f"Initialized .group/ repository contract for group '{cfg['group_id']}'.")
    print(f"Canonical branch: {cfg['canonical_branch']}")
    return 0


def cmd_join(args: argparse.Namespace) -> int:
    """Register a team member in .group/members/<person_id>.json and set active local user."""
    person_id = args.person_id.strip()
    display_name = args.name.strip()
    if not person_id:
        sys.stderr.write("Error: --person-id cannot be empty.\n")
        return 1

    MEMBERS_DIR.mkdir(parents=True, exist_ok=True)
    member_file = MEMBERS_DIR / f"{person_id}.json"

    now_iso = datetime.datetime.now(datetime.timezone.utc).astimezone().isoformat()
    member_data = {
        "protocol_version": PROTOCOL_VERSION,
        "person_id": person_id,
        "display_name": display_name or person_id,
        "joined_at": now_iso,
    }
    if args.email:
        member_data["email"] = args.email

    with open(member_file, "w", encoding="utf-8") as f:
        json.dump(member_data, f, indent=2, ensure_ascii=False)
        f.write("\n")

    # Set as active local user
    save_local_config({"person_id": person_id, "display_name": display_name})
    print(f"Registered member '{person_id}' ({display_name}) -> {member_file.relative_to(REPO_ROOT)}")
    print(f"Saved active local identity: {person_id}")
    return 0


def cmd_status(args: argparse.Namespace) -> int:
    """Report repository, git, members, and event collaboration status."""
    if args.fetch:
        print("Fetching git remotes...")
        run_git(["fetch", "--all", "--prune"])

    group_cfg = load_group_config()
    canonical_branch = group_cfg.get("canonical_branch", "main")
    git_info = get_git_info(canonical_branch)
    members = list_members()
    events = load_all_events()
    active_person = get_active_person_id(args.person_id)

    # Analyze events
    changes_published = [e for e in events if e.get("event_type") == "change_published"]
    reviews = [e for e in events if e.get("event_type") == "review"]
    test_results = [e for e in events if e.get("event_type") == "test_result"]
    integrations = [e for e in events if e.get("event_type") == "integration_result"]
    blockers = [e for e in events if e.get("event_type") == "blocker"]
    final_results = [e for e in events if e.get("event_type") == "final_result"]

    # Pending changes: proposed for integration, but not in integrations
    integrated_change_ids = {
        e.get("change_id") for e in integrations if e.get("result") == "success"
    }
    pending_changes = [
        e for e in changes_published
        if e.get("proposed_for_integration") and e.get("change_id") not in integrated_change_ids
    ]

    status_data = {
        "protocol_version": PROTOCOL_VERSION,
        "group_id": group_cfg.get("group_id", "G-01"),
        "active_person_id": active_person,
        "canonical_branch": canonical_branch,
        "git": git_info,
        "members": [m.get("person_id") for m in members],
        "events_summary": {
            "total_events": len(events),
            "changes_published_count": len(changes_published),
            "pending_integration_count": len(pending_changes),
            "reviews_count": len(reviews),
            "test_results_count": len(test_results),
            "blockers_count": len(blockers),
            "finalized": len(final_results) > 0,
        },
        "pending_changes": [
            {
                "change_id": c.get("change_id"),
                "author": c.get("person_id"),
                "branch": c.get("branch"),
                "summary": c.get("summary"),
            }
            for c in pending_changes
        ],
        "active_blockers": [
            {
                "event_id": b.get("event_id"),
                "summary": b.get("summary"),
                "requested_action": b.get("requested_action"),
            }
            for b in blockers
        ],
        "latest_test_result": test_results[-1] if test_results else None,
        "recommended_action": "Everything is in sync."
    }

    # Determine recommended action
    if git_info["dirty"]:
        status_data["recommended_action"] = "Commit or stash local working tree changes."
    elif git_info["behind"] > 0:
        status_data["recommended_action"] = f"Run SYNC to incorporate {git_info['behind']} commits from {canonical_branch}."
    elif blockers:
        status_data["recommended_action"] = f"Address active blocker: {blockers[-1].get('summary')}."
    elif pending_changes:
        first_pending = pending_changes[0]
        status_data["recommended_action"] = (
            f"Review or integrate change {first_pending.get('change_id')} "
            f"from {first_pending.get('person_id')} (`INT {first_pending.get('change_id')}` or `REV {first_pending.get('change_id')}`)."
        )
    elif git_info["branch"] != canonical_branch and git_info["ahead"] > 0:
        status_data["recommended_action"] = "Publish your local feature branch using `PUB`."

    if args.json:
        print(json.dumps(status_data, indent=2, ensure_ascii=False))
        return 0

    # Human-readable output
    print(f"=== Group Collaboration Status [{group_cfg.get('group_id', 'G-01')}] ===")
    print(f"Protocol: {PROTOCOL_VERSION} | Active Member: {active_person}")
    print(f"Branch: {git_info['branch']} (Commit: {git_info['short_commit'] or 'none'})")
    print(f"Canonical: {canonical_branch} (Ahead: {git_info['ahead']}, Behind: {git_info['behind']})")
    print(f"Working tree: {'DIRTY (' + str(git_info['dirty_files_count']) + ' modified files)' if git_info['dirty'] else 'CLEAN'}")
    print(f"Events: {len(events)} total ({len(pending_changes)} pending integration, {len(blockers)} active blockers)")

    if pending_changes:
        print("\n[Pending Changes]")
        for pc in pending_changes:
            print(f"  - {pc.get('change_id')} by {pc.get('person_id')}: {pc.get('summary')} ({pc.get('branch')})")

    if blockers:
        print("\n[Active Blockers]")
        for b in blockers:
            print(f"  - [{b.get('event_id')}] {b.get('summary')} (Action needed: {b.get('requested_action')})")

    print(f"\nRecommended Action: {status_data['recommended_action']}")
    return 0


def cmd_emit(args: argparse.Namespace) -> int:
    """Emit a new immutable collaboration event file."""
    group_cfg = load_group_config()
    group_id = group_cfg.get("group_id", "G-01")
    person_id = get_active_person_id(args.person_id)

    if person_id == "UNKNOWN":
        sys.stderr.write("Error: Active person_id unknown. Use `groupctl join` or pass `--person-id`.\n")
        return 1

    event_type = args.event_type

    # If --from-file was provided, load raw event JSON template
    if getattr(args, "from_file", None):
        with open(args.from_file, "r", encoding="utf-8") as f:
            event = json.load(f)
    else:
        now_dt = datetime.datetime.now(datetime.timezone.utc)
        now_iso = now_dt.strftime("%Y-%m-%dT%H:%M:%SZ")
        event_id = generate_event_id(person_id, now_dt)

        related_events = []
        if getattr(args, "related_events", None):
            related_events = [r.strip() for r in args.related_events.split(",") if r.strip()]

        event = {
            "protocol_version": PROTOCOL_VERSION,
            "event_id": event_id,
            "event_type": event_type,
            "group_id": group_id,
            "person_id": person_id,
            "created_at": now_iso,
            "related_events": related_events,
        }

        # Populate type-specific fields from args
        if event_type == "change_published":
            git_info = get_git_info()
            event.update({
                "change_id": args.change_id or f"C-{secrets.token_hex(2).upper()}",
                "branch": args.branch or git_info["branch"],
                "commit": args.commit or git_info["short_commit"] or "unknown",
                "summary": args.summary or "Published changes",
                "files_changed": [f.strip() for f in args.files_changed.split(",")] if getattr(args, "files_changed", None) else [],
                "interface_changes": [i.strip() for i in args.interface_changes.split(";")] if getattr(args, "interface_changes", None) else [],
                "tests_run": [t.strip() for t in args.tests_run.split(";")] if getattr(args, "tests_run", None) else [],
                "known_issues": [k.strip() for k in args.known_issues.split(";")] if getattr(args, "known_issues", None) else [],
                "proposed_for_integration": not getattr(args, "not_proposed", False),
            })

        elif event_type == "finding":
            event.update({
                "summary": args.summary,
                "evidence": [e.strip() for e in args.evidence.split(";")] if getattr(args, "evidence", None) else [args.summary],
            })

        elif event_type == "question":
            event.update({
                "question_id": args.question_id or f"Q-{secrets.token_hex(2).upper()}",
                "text": args.text,
                "blocking": bool(getattr(args, "blocking", False)),
            })

        elif event_type == "answer":
            event.update({
                "question_id": args.question_id,
                "text": args.text,
            })

        elif event_type == "review":
            event.update({
                "change_id": args.change_id,
                "verdict": args.verdict,
                "summary": args.summary,
                "issues": [i.strip() for i in args.issues.split(";")] if getattr(args, "issues", None) else [],
                "tests_run": [t.strip() for t in args.tests_run.split(";")] if getattr(args, "tests_run", None) else [],
            })

        elif event_type == "test_result":
            git_info = get_git_info()
            event.update({
                "scope": args.scope or git_info["branch"],
                "commit": args.commit or git_info["short_commit"] or "HEAD",
                "commands": [c.strip() for c in args.commands.split(";")] if getattr(args, "commands", None) else ["pytest"],
                "automated_result": args.automated_result or "pass",
                "passed": int(getattr(args, "passed", 0)),
                "failed": int(getattr(args, "failed", 0)),
                "skipped": int(getattr(args, "skipped", 0)),
                "human_checks_required": [h.strip() for h in args.human_checks.split(";")] if getattr(args, "human_checks", None) else [],
                "summary": args.summary or "Automated test suite execution completed.",
            })

        elif event_type == "integration_result":
            git_info = get_git_info()
            verif = {
                "build": getattr(args, "build_status", "pass"),
                "tests": getattr(args, "tests_status", "pass"),
                "semantic_review": getattr(args, "semantic_review_status", "pass"),
            }
            event.update({
                "change_id": args.change_id,
                "target_branch": args.target_branch or git_info["branch"],
                "result": args.result or "success",
                "merge_commit": args.merge_commit or git_info["short_commit"],
                "conflicts": [c.strip() for c in args.conflicts.split(",")] if getattr(args, "conflicts", None) else [],
                "conflict_resolution_summary": getattr(args, "conflict_resolution_summary", ""),
                "verification": verif,
                "summary": args.summary or f"Integrated {args.change_id}",
            })

        elif event_type == "blocker":
            event.update({
                "summary": args.summary,
                "blocking_change_id": getattr(args, "blocking_change_id", None),
                "requested_action": args.requested_action,
            })

        elif event_type == "final_candidate":
            git_info = get_git_info()
            event.update({
                "canonical_commit": args.canonical_commit or git_info["commit"],
                "candidate_report_path": args.candidate_report_path or ".group/final/candidate.md",
                "tests_considered": [t.strip() for t in args.tests_considered.split(";")] if getattr(args, "tests_considered", None) else [],
                "known_issues": [k.strip() for k in args.known_issues.split(";")] if getattr(args, "known_issues", None) else [],
                "summary": args.summary or "Proposed group final candidate.",
            })

        elif event_type == "final_result":
            git_info = get_git_info()
            event.update({
                "canonical_commit": args.canonical_commit or git_info["commit"],
                "final_report_path": args.final_report_path or ".group/final/final_report.md",
                "test_evidence": [t.strip() for t in args.test_evidence.split(";")] if getattr(args, "test_evidence", None) else [],
                "known_limitations": [k.strip() for k in args.known_limitations.split(";")] if getattr(args, "known_limitations", None) else [],
                "initiated_by": person_id,
                "summary": args.summary or "Final group collaboration milestone accomplished.",
            })

    try:
        written_path = write_event_file(event)
        print(f"Emitted event: {event['event_id']} ({event['event_type']}) -> {written_path.relative_to(REPO_ROOT)}")

        # Optional git staging/commit
        if getattr(args, "git_commit", False):
            run_git(["add", str(written_path)])
            commit_msg = f"chore(group): emit event {event['event_id']} ({event['event_type']})"
            run_git(["commit", "-m", commit_msg])
            print(f"Committed event file: {commit_msg}")
        return 0
    except Exception as e:
        sys.stderr.write(f"Validation or write error: {e}\n")
        return 1


def cmd_inspect(args: argparse.Namespace) -> int:
    """Inspect a published change: display its event metadata and authoritative Git diff."""
    change_id = args.change_id.strip()
    events = load_all_events()

    # Find the change_published event
    change_event = None
    for e in events:
        if e.get("event_type") == "change_published" and e.get("change_id") == change_id:
            change_event = e
            break

    if not change_event:
        sys.stderr.write(f"Error: No change_published event found for change_id '{change_id}'.\n")
        return 1

    # Associated reviews and integrations
    related_reviews = [e for e in events if e.get("event_type") == "review" and e.get("change_id") == change_id]
    related_integrations = [e for e in events if e.get("event_type") == "integration_result" and e.get("change_id") == change_id]

    if args.json:
        out = {
            "change": change_event,
            "reviews": related_reviews,
            "integrations": related_integrations,
        }
        print(json.dumps(out, indent=2, ensure_ascii=False))
        return 0

    print(f"=== Change Inspection: {change_id} ===")
    print(f"Event ID: {change_event.get('event_id')}")
    print(f"Author:   {change_event.get('person_id')}")
    print(f"Branch:   {change_event.get('branch')}")
    print(f"Commit:   {change_event.get('commit')}")
    print(f"Summary:  {change_event.get('summary')}")
    print(f"Proposed: {'Yes' if change_event.get('proposed_for_integration') else 'No'}")

    files_changed = change_event.get("files_changed", [])
    if files_changed:
        print("\nDeclared Changed Files:")
        for fc in files_changed:
            print(f"  - {fc}")

    interface_changes = change_event.get("interface_changes", [])
    if interface_changes:
        print("\nDeclared Interface / Assumption Changes:")
        for ic in interface_changes:
            print(f"  - {ic}")

    tests_run = change_event.get("tests_run", [])
    if tests_run:
        print("\nTests Run:")
        for tr in tests_run:
            print(f"  - {tr}")

    if related_reviews:
        print("\nAssociated Reviews:")
        for rev in related_reviews:
            print(f"  - [{rev.get('verdict')}] by {rev.get('person_id')}: {rev.get('summary')}")

    if related_integrations:
        print("\nAssociated Integration Results:")
        for ir in related_integrations:
            print(f"  - [{ir.get('result')}] into {ir.get('target_branch')} by {ir.get('person_id')}: {ir.get('summary')}")

    # Authoritative Git diff
    commit = change_event.get("commit")
    if commit and commit != "unknown":
        print(f"\n--- Authoritative Git Diff ({commit}) ---")
        rc, diff_out, _ = run_git(["show", "--stat", "--patch", commit])
        if rc == 0 and diff_out:
            print(diff_out[:3000])
            if len(diff_out) > 3000:
                print(f"\n... [Diff truncated: total {len(diff_out)} characters. Run 'git show {commit}' for full output] ...")
        else:
            print("(Unable to load git diff for commit. Ensure commit is fetched locally.)")
    return 0


def cmd_list_events(args: argparse.Namespace) -> int:
    """List events with optional filtering by type, author, or change_id."""
    events = load_all_events()
    filtered = events

    if args.type:
        filtered = [e for e in filtered if e.get("event_type") == args.type]
    if args.person_id:
        filtered = [e for e in filtered if e.get("person_id") == args.person_id]
    if args.change_id:
        filtered = [e for e in filtered if e.get("change_id") == args.change_id]

    if args.json:
        print(json.dumps(filtered, indent=2, ensure_ascii=False))
        return 0

    print(f"Found {len(filtered)} event(s):")
    for e in filtered:
        etype = e.get("event_type", "unknown")
        cid = f" [{e.get('change_id')}]" if e.get("change_id") else ""
        summary = e.get("summary") or e.get("text") or ""
        print(f"{e.get('event_id')} | {e.get('created_at')} | {e.get('person_id')} | {etype}{cid} | {summary}")
    return 0


def cmd_test_runner(args: argparse.Namespace) -> int:
    """Run unittest suite and optionally emit a standardized test_result event."""
    test_scope = args.scope or "all"
    commands_run = ["python -m unittest discover tests"]

    print(f"Running automated test suite (scope: {test_scope})...")
    test_cmd = [sys.executable, "-m", "unittest", "discover", "tests"]
    proc = subprocess.run(test_cmd, capture_output=True, text=True, cwd=str(REPO_ROOT))

    stderr = proc.stderr
    stdout = proc.stdout
    combined_output = stdout + "\n" + stderr

    # Parse passed/failed from standard unittest output
    # e.g.: "Ran 12 tests in 0.05s\n\nOK" or "FAILED (failures=2, errors=1)"
    passed = 0
    failed = 0
    skipped = 0
    automated_result = "pass" if proc.returncode == 0 else "fail"

    import re
    ran_match = re.search(r"Ran (\d+) test", combined_output)
    total_ran = int(ran_match.group(1)) if ran_match else 0

    fail_match = re.search(r"failures=(\d+)", combined_output)
    err_match = re.search(r"errors=(\d+)", combined_output)
    skip_match = re.search(r"skipped=(\d+)", combined_output)

    if fail_match:
        failed += int(fail_match.group(1))
    if err_match:
        failed += int(err_match.group(1))
    if skip_match:
        skipped += int(skip_match.group(1))

    passed = max(0, total_ran - failed - skipped)

    print(f"Test Execution Result: {automated_result.upper()} (Ran {total_ran}: {passed} passed, {failed} failed, {skipped} skipped)")
    if proc.returncode != 0:
        print("\nTest Output Summary:")
        print(combined_output[-1500:])

    if args.emit:
        person_id = get_active_person_id(args.person_id)
        if person_id == "UNKNOWN":
            sys.stderr.write("Cannot emit: person_id unknown. Run `groupctl join` first.\n")
            return 1
        git_info = get_git_info()
        now_dt = datetime.datetime.now(datetime.timezone.utc)
        event = {
            "protocol_version": PROTOCOL_VERSION,
            "event_id": generate_event_id(person_id, now_dt),
            "event_type": "test_result",
            "group_id": load_group_config().get("group_id", "G-01"),
            "person_id": person_id,
            "created_at": now_dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "related_events": [],
            "scope": test_scope,
            "commit": git_info["short_commit"] or "HEAD",
            "commands": commands_run,
            "automated_result": automated_result,
            "passed": passed,
            "failed": failed,
            "skipped": skipped,
            "human_checks_required": [h.strip() for h in args.human_checks.split(";")] if getattr(args, "human_checks", None) else [],
            "summary": f"Executed unit test suite: {passed} passed, {failed} failed.",
        }
        written = write_event_file(event)
        print(f"Emitted test_result event -> {written.relative_to(REPO_ROOT)}")

    return proc.returncode


def cmd_final_prepare(args: argparse.Namespace) -> int:
    """Pre-finalization check: inspect canonical commit, pending changes, blockers, and draft candidate.md."""
    group_cfg = load_group_config()
    canonical_branch = group_cfg.get("canonical_branch", "main")
    git_info = get_git_info(canonical_branch)
    events = load_all_events()

    changes = [e for e in events if e.get("event_type") == "change_published"]
    integrations = {e.get("change_id") for e in events if e.get("event_type") == "integration_result" and e.get("result") == "success"}
    unintegrated = [c for c in changes if c.get("change_id") not in integrations]
    blockers = [b for b in events if b.get("event_type") == "blocker"]

    FINAL_DIR.mkdir(parents=True, exist_ok=True)
    candidate_path = FINAL_DIR / "candidate.md"

    content = f"""# Proposed Final Group Result Candidate

## Assignment
Group Collaboration Software (Version 0.1)

## Canonical State
- Group ID: {group_cfg.get('group_id')}
- Canonical Branch: {canonical_branch}
- Canonical Commit: {git_info['canonical_commit'] or git_info['commit']}
- Generated At: {datetime.datetime.now(datetime.timezone.utc).isoformat()}

## Integrated Changes
{len(integrations)} changes integrated into canonical branch.

## Unintegrated or Separate Changes
"""
    if unintegrated:
        for u in unintegrated:
            content += f"- **{u.get('change_id')}** by {u.get('person_id')}: {u.get('summary')} (Branch: {u.get('branch')})\n"
    else:
        content += "None. All published changes accounted for.\n"

    content += "\n## Active Blockers\n"
    if blockers:
        for b in blockers:
            content += f"- [{b.get('event_id')}] {b.get('summary')} (Requested: {b.get('requested_action')})\n"
    else:
        content += "None. No active blockers recorded.\n"

    content += """
## Next Steps
1. Initiating member reviews this candidate with the group.
2. Confirm validation tests pass on the canonical branch.
3. Once confirmed, finalize using `groupctl emit final_result` and create `.group/final/final_report.md` & `final.json`.
"""

    with open(candidate_path, "w", encoding="utf-8") as f:
        f.write(content)

    print(f"Generated candidate report -> {candidate_path.relative_to(REPO_ROOT)}")
    if unintegrated:
        print(f"Warning: {len(unintegrated)} change(s) remain unintegrated.")
    if blockers:
        print(f"Warning: {len(blockers)} active blocker(s) remain unresolved.")
    return 0


# ============================================================================
# Argument Parser Construction
# ============================================================================


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="groupctl",
        description="Multi-Agent Group Collaboration CLI (Version 0.1)",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    # init
    p_init = subparsers.add_parser("init", help="Initialize or verify .group repository contract")
    p_init.add_argument("--group-id", help="Group identifier (default: G-01)")
    p_init.add_argument("--canonical-branch", help="Canonical branch name (default: main)")

    # join
    p_join = subparsers.add_parser("join", help="Register a group member identity")
    p_join.add_argument("--person-id", required=True, help="Person identifier (e.g. P01, P17)")
    p_join.add_argument("--name", required=True, help="Human or agent display name")
    p_join.add_argument("--email", help="Optional contact email")

    # status
    p_status = subparsers.add_parser("status", help="Show working tree, canonical branch, and collaboration events status")
    p_status.add_argument("--person-id", help="Override active person identity")
    p_status.add_argument("--fetch", action="store_true", help="Fetch remote branches before reporting")
    p_status.add_argument("--json", action="store_true", help="Output machine-readable JSON")

    # emit
    p_emit = subparsers.add_parser("emit", help="Emit an immutable collaboration event JSON")
    p_emit.add_argument("event_type", choices=sorted(ALLOWED_EVENT_TYPES), help="Type of event to emit")
    p_emit.add_argument("--person-id", help="Author person identifier")
    p_emit.add_argument("--from-file", help="Load raw event JSON payload from file")
    p_emit.add_argument("--git-commit", action="store_true", help="Git add and commit the generated event file")
    p_emit.add_argument("--related-events", help="Comma-separated list of related event IDs")

    # Specific arguments for emit
    p_emit.add_argument("--change-id", help="Change ID (e.g. C-01)")
    p_emit.add_argument("--branch", help="Work branch")
    p_emit.add_argument("--commit", help="Commit hash")
    p_emit.add_argument("--summary", help="Brief summary or description")
    p_emit.add_argument("--files-changed", help="Comma-separated list of changed files")
    p_emit.add_argument("--interface-changes", help="Semicolon-separated list of interface/assumption changes")
    p_emit.add_argument("--tests-run", help="Semicolon-separated list of tests executed")
    p_emit.add_argument("--known-issues", help="Semicolon-separated list of known issues")
    p_emit.add_argument("--not-proposed", action="store_true", help="Mark change as NOT proposed for integration")

    # finding / question / answer / blocker
    p_emit.add_argument("--evidence", help="Semicolon-separated evidence items")
    p_emit.add_argument("--question-id", help="Question identifier (e.g. Q-01)")
    p_emit.add_argument("--text", help="Question or answer text")
    p_emit.add_argument("--blocking", action="store_true", help="Mark question as blocking")
    p_emit.add_argument("--blocking-change-id", help="Associated change ID for blocker")
    p_emit.add_argument("--requested-action", help="Action requested to unblock")

    # review
    p_emit.add_argument("--verdict", choices=sorted(REVIEW_VERDICTS), help="Review verdict")
    p_emit.add_argument("--issues", help="Semicolon-separated review issues found")

    # test_result
    p_emit.add_argument("--scope", help="Test scope (e.g. current_branch, main, C-01)")
    p_emit.add_argument("--commands", help="Semicolon-separated test commands executed")
    p_emit.add_argument("--automated-result", choices=sorted(TEST_AUTOMATED_RESULTS), help="Automated test result")
    p_emit.add_argument("--passed", type=int, default=0, help="Number of passed tests")
    p_emit.add_argument("--failed", type=int, default=0, help="Number of failed tests")
    p_emit.add_argument("--skipped", type=int, default=0, help="Number of skipped tests")
    p_emit.add_argument("--human-checks", help="Semicolon-separated human checks required")

    # integration_result
    p_emit.add_argument("--target-branch", help="Target branch being integrated into")
    p_emit.add_argument("--result", choices=sorted(INTEGRATION_RESULTS), help="Integration result")
    p_emit.add_argument("--merge-commit", help="Merge commit hash")
    p_emit.add_argument("--conflicts", help="Comma-separated conflicting files")
    p_emit.add_argument("--conflict-resolution-summary", help="Description of conflict resolution")
    p_emit.add_argument("--build-status", default="pass", help="Build status (pass/fail/na)")
    p_emit.add_argument("--tests-status", default="pass", help="Tests status (pass/fail/na)")
    p_emit.add_argument("--semantic-review-status", default="pass", help="Semantic review status (pass/fail/na)")

    # final
    p_emit.add_argument("--canonical-commit", help="Canonical commit hash")
    p_emit.add_argument("--candidate-report-path", help="Path to candidate report")
    p_emit.add_argument("--final-report-path", help="Path to final report")
    p_emit.add_argument("--tests-considered", help="Semicolon-separated tests considered")
    p_emit.add_argument("--test-evidence", help="Semicolon-separated test evidence items")
    p_emit.add_argument("--known-limitations", help="Semicolon-separated limitations")

    # inspect
    p_inspect = subparsers.add_parser("inspect", help="Inspect a published change event and its git diff")
    p_inspect.add_argument("change_id", help="Change ID (e.g. C-17)")
    p_inspect.add_argument("--json", action="store_true", help="Output raw JSON data")

    # list-events
    p_list = subparsers.add_parser("list-events", help="List and filter collaboration events")
    p_list.add_argument("--type", choices=sorted(ALLOWED_EVENT_TYPES), help="Filter by event type")
    p_list.add_argument("--person-id", help="Filter by author person ID")
    p_list.add_argument("--change-id", help="Filter by associated change ID")
    p_list.add_argument("--json", action="store_true", help="Output raw JSON list")

    # test-run
    p_test = subparsers.add_parser("test-run", help="Run test suite and optionally record test_result event")
    p_test.add_argument("--scope", default="all", help="Scope description")
    p_test.add_argument("--person-id", help="Person ID emitting the result")
    p_test.add_argument("--emit", action="store_true", help="Emit a test_result event upon completion")
    p_test.add_argument("--human-checks", help="Semicolon-separated human checks required")

    # final-prepare
    p_final = subparsers.add_parser("final-prepare", help="Prepare .group/final/candidate.md report")

    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()

    dispatch = {
        "init": cmd_init,
        "join": cmd_join,
        "status": cmd_status,
        "emit": cmd_emit,
        "inspect": cmd_inspect,
        "list-events": cmd_list_events,
        "test-run": cmd_test_runner,
        "final-prepare": cmd_final_prepare,
    }

    handler = dispatch.get(args.command)
    if not handler:
        parser.print_help()
        return 1
    return handler(args)


if __name__ == "__main__":
    sys.exit(main())
