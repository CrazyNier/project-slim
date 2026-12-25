"""Project Slim inventory, selective copying and comparison tools. Python 3.9+."""
import argparse
import hashlib
import json
import ntpath
import os
from pathlib import Path, PureWindowsPath
import stat
import sys
from collections import Counter

VERSION = 1
VCS = {".git", ".svn", ".hg", ".bzr"}
SENSITIVE = {
    ".ssh", ".gnupg", ".aws", ".kube", ".azure", ".docker", ".netrc", "_netrc",
    ".pypirc", ".npmrc", ".yarnrc", ".envrc", ".secrets", ".pgpass", ".htpasswd",
    "id_rsa", "id_dsa", "id_ed25519", "id_ecdsa", "secrets", "credentials",
    "keystore", "auth.json", "kubeconfig", ".git-credentials", ".terraform",
}
PRIVATE_SUFFIX = (".p12", ".pfx", ".pem", ".key", ".kdbx", ".jks", ".keystore",
                  ".sqlite", ".sqlite3", ".db", ".tfstate", ".tfstate.backup")
TEMPLATES = (".example", ".sample", ".template", ".dist")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def relative(name):
    """Require literal, portable, project-relative paths. No glob expansion."""
    require(isinstance(name, str) and name, "Empty or non-string path")
    parts = name.split("/")
    for item in parts:
        reserved = ntpath.isreserved(item) if hasattr(ntpath, "isreserved") else PureWindowsPath(item).is_reserved()
        require(item not in ("", ".", "..") and not item.endswith((" ", "."))
                and not any(c in item for c in '\\:*?"<>|\0')
                and not reserved,
                f"Unsafe or nonportable path: {name!r}")
    return name


def outside(root, path, protect=None):
    """Only a fresh leaf under an existing parent. Never resolve the leaf link."""
    p = Path(path).expanduser()
    relative(p.name)
    parent = p.parent.resolve(strict=True)
    require(parent.is_dir() and not parent.is_relative_to(root),
            "Destination must be outside the source tree")
    if protect:
        original = Path(protect).expanduser().resolve(strict=True)
        require(original.is_dir() and not parent.is_relative_to(original),
                "Destination must be outside the original project")
    dest = parent / p.name
    require(not os.path.lexists(dest), f"Refusing existing destination: {dest}")
    return dest


def blocked(name, info):
    lower = name.lower()
    if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400:
        return "link-or-reparse-point"
    if not (stat.S_ISREG(info.st_mode) or stat.S_ISDIR(info.st_mode)):
        return "special-file"
    if lower in VCS:
        return "version-control"
    if lower in SENSITIVE or lower.endswith(PRIVATE_SUFFIX):
        return "sensitive-name"
    config = lower.endswith((".json", ".ini", ".txt", ".toml", ".yml", ".yaml", ".xml", ".properties"))
    protected = lower.startswith(("credentials.", "secret.", "secrets.", "service-account",
                                  "service_account", "client_secret", "token.", "tokens."))
    if config and protected:
        return "sensitive-name"
    if (lower == ".env" or lower.startswith((".env.", ".env-"))
            or lower.endswith(".env")) and not lower.endswith(TEMPLATES):
        return "sensitive-name"
    return None


def signature(info):
    return [info.st_size, info.st_mtime_ns, stat.S_IMODE(info.st_mode)]


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def inventory(root, skip, hashes):
    items = {}
    omitted = {}
    skipped = set(map(relative, skip))
    require(len(skip) == len(skipped), "Duplicate skip paths")

    def visit(folder, prefix):
        with os.scandir(folder) as scan:
            children = sorted(scan, key=lambda e: e.name)
        if prefix and not children:
            items[prefix] = {"type": "empty-dir"}
        for child in children:
            path = Path(child.path)
            key = relative(prefix + "/" + child.name if prefix else child.name)
            info = child.stat(follow_symlinks=False)
            reason = "explicit-skip" if key in skipped else blocked(child.name, info)
            if reason:
                omitted[key] = reason
            elif stat.S_ISDIR(info.st_mode):
                visit(path, key)
            else:
                record = {"type": "file", "stat": signature(info)}
                if hashes:
                    record["sha256"] = digest(path)
                    require(signature(path.lstat()) == record["stat"], f"Changed during scan: {key}")
                items[key] = record
    visit(root, "")
    require(skipped <= omitted.keys(), f"Skip paths not found: {sorted(skipped - omitted.keys())[:10]}")
    return {"version": VERSION, "root": str(root), "skip": skip, "items": items, "omitted": omitted}


def unique(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "Duplicate JSON key")
        result[key] = value
    return result


def load(path):
    with Path(path).open(encoding="utf-8-sig") as f:
        return json.load(f, object_pairs_hook=unique)


def read_inventory(path):
    inv = load(path)
    require(inv["version"] == VERSION, "Unknown inventory version")
    root = Path(inv["root"]).resolve(strict=True)
    require(str(root) == inv["root"] and root.is_dir(), "Original source path changed")
    for key in inv["items"]:
        relative(key)
    return root, inv


def check(root, inv, hashes=True):
    fresh = inventory(root, inv["skip"], hashes)
    before, now = inv["items"], fresh["items"]
    changes = set(before) ^ set(now)
    for key in before.keys() & now.keys():
        if hashes:
            same = before[key] == now[key]
        else:
            same = {k: v for k, v in before[key].items() if k != "sha256"} == now[key]
        if not same:
            changes.add(key)
    prev, current = inv["omitted"], fresh["omitted"]
    changes.update(k for k in prev.keys() | current.keys() if prev.get(k) != current.get(k))
    require(not changes, f"Inventory changed ({len(changes)}). Rescan: {sorted(changes)[:12]}")


def classify(inv, plan):
    rules = {}
    for row in load(plan):
        category = row["class"]
        why = row["why"]
        require(category in ("A", "B", "C", "D", "E") and isinstance(why, str) and why.strip(),
                "Each rule needs class A/B/C/D/E and a reason")
        require(isinstance(row["paths"], list) and row["paths"], "Rule requires a paths array")
        for name in row["paths"]:
            relative(name)
            require(name not in rules, f"Duplicate rule: {name}")
            rules[name] = category
    labels = {}
    used = set()
    missing = []
    for key in inv["items"]:
        cursor = key
        while cursor:
            if cursor in rules:
                used.add(cursor)
                labels[key] = rules[cursor]
                break
            cursor = cursor.rpartition("/")[0]
        else:
            missing.append(key)
    require(not missing, f"Unclassified ({len(missing)}): {missing[:15]}")
    unused = sorted(rules.keys() - used)
    require(not unused, f"Unknown, shadowed or blocked paths: {unused[:15]}")
    return labels


def stats(items):
    files = [x for x in items.values() if x["type"] == "file"]
    return {"files": len(files), "bytes": sum(x["stat"][0] for x in files),
            "empty_dirs": len(items) - len(files)}


def summary(groups, full):
    """Keep long lists out of the default context. Never print observed payloads."""
    return {name: {"count": len(keys), "ids": sorted(keys)[:None if full else 12]}
            for name, keys in groups.items() if keys}


def review_candidate(inv, labels, candidate, full):
    old, new = inv["items"], candidate["items"]
    expected = {key for key, label in labels.items() if label in ("A", "B", "E")}
    # The inventory lists only empty directories. Infer nonempty ones from their children.
    directories = set()
    for key in new:
        parent = key.rpartition("/")[0]
        while parent and parent not in directories:
            directories.add(parent)
            parent = parent.rpartition("/")[0]
    present = new.keys() | directories
    wrong_type = {k for k in expected & present
                  if (old[k]["type"] == "file") != (k in new and new[k]["type"] == "file")}
    problems = {
        "missing": expected - present,
        "excluded_returned": (old.keys() - expected) & present,
        "omitted_in_candidate": set(candidate["omitted"]),
        "type_changed": wrong_type,
    }
    edits = {k for k in expected & new.keys() if old[k]["type"] == new[k]["type"] == "file"
             and (old[k]["sha256"] != new[k]["sha256"]
                  or old[k]["stat"][2] & 0o111 != new[k]["stat"][2] & 0o111)}
    manual = {"added": new.keys() - old.keys()}
    for label in "ABE":
        manual["edited_" + label] = {k for k in edits if labels[k] == label}
    return {"paths_match_plan": not any(problems.values()), "conflicts": summary(problems, full),
            "review": summary(manual, full)}


def observations(path):
    records = load(path)
    require(isinstance(records, dict) and records, "Expected a non-empty case map")
    result = {}
    for name, row in records.items():
        require(name.strip() and isinstance(row, dict) and set(row) <= {"status", "observed"}
                and row.get("status") in ("pass", "fail", "skip"),
                "Each case needs a stable ID, status (pass/fail/skip) and optional observed value")
        # Compare actual JSON types, including true versus 1, ignoring object key order.
        result[name] = (row["status"], json.dumps(row, sort_keys=True, allow_nan=False))
    return result


def compare(args):
    paths = [Path(p) for p in (args.baseline, args.trial, args.repeat) if p]
    for index, path in enumerate(paths):
        require(not any(path.samefile(other) for other in paths[:index]), "Use distinct run reports")
    base, trial = observations(args.baseline), observations(args.trial)
    repeat = observations(args.repeat) if args.repeat else base
    issues = {}
    matched = 0
    for name in base.keys() | trial.keys() | repeat.keys():
        if base.get(name) != repeat.get(name):
            group = "unstable_baseline"
        elif name not in base:
            group = "added"
        elif name not in trial:
            group = "missing"
        elif base[name][0] == "pass" and trial[name][0] != "pass":
            group = "new_failure" if trial[name][0] == "fail" else "new_skip"
        elif base[name] != trial[name]:
            group = "changed"
        elif base[name][0] != "pass":
            group = "preexisting_failure" if base[name][0] == "fail" else "already_skipped"
        else:
            matched += 1
            continue
        issues.setdefault(group, []).append(name)
    return {"all_cases_pass_and_match": not issues, "matched": matched,
            "issues": summary(issues, args.full)}


def materialize(root, dest, chosen):
    """Create ordinary files only. Refuse collisions and changed inputs."""
    require(any(v["type"] == "file" for v in chosen.values()), "No files selected")
    dest.mkdir(mode=0o700)
    for key, item in chosen.items():
        target = dest / key
        src = root / key
        info = src.lstat()
        require(not blocked(src.name, info) and src.resolve(strict=True) == src,
                f"Unsafe source path: {key}")
        target.parent.mkdir(parents=True, exist_ok=True)
        require(target.parent.resolve(strict=True) == target.parent, "Destination parent changed")
        if item["type"] == "empty-dir":
            require(stat.S_ISDIR(info.st_mode), f"Expected empty directory: {key}")
            target.mkdir()
            continue
        require(stat.S_ISREG(info.st_mode) and signature(info) == item["stat"],
                f"Source changed: {key}")
        with src.open("rb") as fin, target.open("xb") as fout:
            for chunk in iter(lambda: fin.read(1024 * 1024), b""):
                fout.write(chunk)
        require(digest(target) == item["sha256"], f"Content mismatch: {key}")
        if os.name == "posix":
            target.chmod(stat.S_IMODE(info.st_mode) & 0o777)
    return {"created": str(dest), **stats(chosen), "file_contents_verified": True}


def run(args):
    action = args.action
    if action == "compare":
        return compare(args)
    if action == "scan":
        root = Path(args.source).expanduser().resolve(strict=True)
        require(root.is_dir(), "Expected a project directory")
        output = outside(root, args.inventory, args.protect)
        inv = inventory(root, args.skip, True)
        with output.open("x", encoding="utf-8") as f:
            json.dump(inv, f, ensure_ascii=False, indent=1)
        return {"inventory": str(output), **stats(inv["items"]),
                "omitted": dict(Counter(inv["omitted"].values()))}
    root, inv = read_inventory(args.inventory)
    if action == "check":
        check(root, inv)
        return {"unchanged_in_scope": True, **stats(inv["items"]),
                "omitted": dict(Counter(inv["omitted"].values()))}
    if action == "replica":
        require(not inv["omitted"], "Review omissions and rebuild a clean candidate before replication")
        chosen = inv["items"]
    else:
        labels = classify(inv, args.plan)
        if action == "plan":
            by_class = {c: stats({k: v for k, v in inv["items"].items() if labels[k] == c})
                        for c in "ABCDE"}
            result = {"classes": by_class, "omitted": dict(Counter(inv["omitted"].values()))}
            if args.candidate:
                draft, candidate = read_inventory(args.candidate)
                require(not draft.is_relative_to(root) and not root.is_relative_to(draft),
                        "Candidate and source must be separate trees")
                result.update(review_candidate(inv, labels, candidate, args.full))
            return result
        keep = ("A", "B", "C", "E") if args.baseline else ("A", "B", "E")
        chosen = {k: v for k, v in inv["items"].items() if labels[k] in keep}
    dest = outside(root, args.destination, args.protect)
    check(root, inv, hashes=False)
    return materialize(root, dest, chosen)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    comparison = sub.add_parser("compare", help="Compare behavior reports by test ID without running project code")
    comparison.add_argument("baseline")
    comparison.add_argument("trial")
    comparison.add_argument("--repeat", help="Second baseline run to identify unstable cases")
    comparison.add_argument("--full", action="store_true", help="Show all affected IDs")
    for command, description in [
        ("scan", "Inventory ordinary files and empty directories without following links"),
        ("plan", "Check rule coverage and summarize decisions"),
        ("copy", "Build an independent candidate, or a broader baseline"),
        ("check", "Recheck inventory paths, metadata and ordinary file contents"),
        ("replica", "Reproduce a reviewed candidate with no omitted entries"),
    ]:
        p = sub.add_parser(command, help=description)
        if command == "scan":
            p.add_argument("source")
            p.add_argument("--skip", action="append", default=[], metavar="RELATIVE_PATH")
        p.add_argument("inventory", help="Inventory JSON outside the source")
        if command in ("plan", "copy"):
            p.add_argument("plan", help="Reviewed JSON rules")
        if command == "plan":
            p.add_argument("--candidate", help="Review frozen candidate inventory against decisions")
            p.add_argument("--full", action="store_true", help="Show all affected paths")
        if command in ("copy", "replica"):
            p.add_argument("destination", help="New directory under an existing parent")
        if command in ("scan", "copy", "replica"):
            p.add_argument("--protect", required=command == "replica", metavar="ORIGINAL",
                           help="Also forbid output inside the original project")
        if command == "copy":
            p.add_argument("--baseline", action="store_true", help="Include historical candidates (C)")
    utf8 = (sys.stdout.encoding or "").lower().replace("-", "") == "utf8"
    result = run(parser.parse_args())
    print(json.dumps(result, ensure_ascii=not utf8))
    if not result.get("paths_match_plan", True) or not result.get("all_cases_pass_and_match", True):
        sys.exit(1)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, TypeError, KeyError, AttributeError, RuntimeError) as exc:
        print(f"project-slim: {exc}", file=sys.stderr)
        sys.exit(2)
