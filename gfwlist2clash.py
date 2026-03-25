#!/usr/bin/env python3
import argparse
import base64
import datetime as dt
import re
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Iterable, List, Optional, Set, Tuple


DOMAIN_RE = re.compile(r"^(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$", re.IGNORECASE)
GOOGLE_PLAY_PROCESS_NAMES = [
    "com.android.vending",
    "com.google.android.gms",
    "com.google.android.gsf",
    "com.google.android.gsf.login",
]


@dataclass
class ParsedGFWList:
    block_domains: List[str]
    allow_domains: List[str]


def fetch_bytes(url: str, timeout: int = 30) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "gfwlist2clash/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def decode_text(raw: bytes) -> str:
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.decode("latin-1", errors="ignore")


def decode_gfwlist(content: str) -> str:
    cleaned = "".join(content.strip().split())
    try:
        decoded = base64.b64decode(cleaned + "===", validate=False)
        text = decoded.decode("utf-8")
        if "||" in text or "@@" in text or "!" in text:
            return text
    except Exception:
        pass
    return content


def normalize_domain(value: str) -> Optional[str]:
    domain = value.strip().lower().strip(".")
    domain = domain.split(":", 1)[0]
    if domain.startswith("*"):
        domain = domain.lstrip("*.")
    if DOMAIN_RE.match(domain):
        return domain
    return None


def extract_domain(rule: str) -> Optional[str]:
    target = rule.strip()
    if target.startswith("@@"):
        target = target[2:]

    if not target or target.startswith("!") or target.startswith("["):
        return None
    if target.startswith("/") and target.endswith("/"):
        return None

    if target.startswith("||"):
        candidate = target[2:]
        candidate = re.split(r"[/^*]", candidate, maxsplit=1)[0]
        return normalize_domain(candidate)

    if target.startswith("|"):
        target = target[1:]

    if "://" in target:
        parsed = urllib.parse.urlparse(target)
        if parsed.hostname:
            return normalize_domain(parsed.hostname)
        return None

    candidate = re.split(r"[/^*]", target, maxsplit=1)[0]
    return normalize_domain(candidate)


def parse_gfwlist(lines: Iterable[str]) -> ParsedGFWList:
    blocked: Set[str] = set()
    allowed: Set[str] = set()

    for raw_line in lines:
        line = raw_line.strip()
        if not line or line.startswith("!") or line.startswith("["):
            continue

        is_allow = line.startswith("@@")
        domain = extract_domain(line)
        if not domain:
            continue

        if is_allow:
            allowed.add(domain)
        else:
            blocked.add(domain)

    blocked -= allowed
    return ParsedGFWList(block_domains=sorted(blocked), allow_domains=sorted(allowed))


def expand_output_path(path: str) -> str:
    today = dt.datetime.now().strftime("%Y%m%d")
    return path.replace("{date}", today)


def split_csv_rule(rule: str) -> List[str]:
    return [part.strip() for part in rule.split(",") if part.strip()]


def infer_proxy_policy(existing_rules: Iterable[str]) -> str:
    for rule in existing_rules:
        parts = split_csv_rule(rule)
        if not parts:
            continue
        keyword = parts[0].upper()
        if keyword == "MATCH" and len(parts) >= 2:
            return parts[1]
        if keyword.startswith("DOMAIN") and len(parts) >= 3 and parts[2].upper() != "DIRECT":
            return parts[2]
    return "PROXY"


def parse_existing_rules_from_clash_yaml(text: str) -> Tuple[List[str], int, int, str]:
    lines = text.splitlines()
    start = -1
    for i, line in enumerate(lines):
        if line.strip() == "rules:":
            start = i
            break
    if start < 0:
        raise ValueError("The Clash config has no top-level 'rules:' section")

    end = len(lines)
    for i in range(start + 1, len(lines)):
        s = lines[i]
        if not s.strip():
            continue
        if not s.startswith(" ") and s.endswith(":"):
            end = i
            break

    existing_rules: List[str] = []
    for i in range(start + 1, end):
        stripped = lines[i].strip()
        if stripped.startswith("- "):
            existing_rules.append(stripped[2:].strip())

    return lines, start, end, infer_proxy_policy(existing_rules)


def build_rules_for_config(parsed: ParsedGFWList, policy: str) -> List[str]:
    out: List[str] = []
    out.extend(f"DOMAIN-SUFFIX,{domain},DIRECT" for domain in parsed.allow_domains)
    out.extend(f"DOMAIN-SUFFIX,{domain},{policy}" for domain in parsed.block_domains)
    out.extend(f"PROCESS-NAME,{proc},{policy}" for proc in GOOGLE_PLAY_PROCESS_NAMES)
    out.append("MATCH,DIRECT")
    return out


def build_rules_provider_payload(parsed: ParsedGFWList) -> List[str]:
    rules: List[str] = []
    rules.extend(f"DOMAIN-SUFFIX,{domain}" for domain in parsed.allow_domains)
    rules.extend(f"DOMAIN-SUFFIX,{domain}" for domain in parsed.block_domains)
    rules.extend(f"PROCESS-NAME,{proc}" for proc in GOOGLE_PLAY_PROCESS_NAMES)
    return rules


def dump_yaml_payload(rules: Iterable[str], output_path: str) -> None:
    with open(output_path, "w", encoding="utf-8") as f:
        f.write("payload:\n")
        for rule in rules:
            f.write(f"  - {rule}\n")


def dump_clash_config_with_replaced_rules(
    original_text: str,
    output_path: str,
    parsed: ParsedGFWList,
) -> int:
    lines, start, end, inferred_policy = parse_existing_rules_from_clash_yaml(original_text)
    new_rules = build_rules_for_config(parsed, inferred_policy)
    block = ["rules:"] + [f"  - {rule}" for rule in new_rules]
    final_lines = lines[:start] + block + lines[end:]

    with open(output_path, "w", encoding="utf-8") as f:
        text = "\n".join(final_lines)
        if not text.endswith("\n"):
            text += "\n"
        f.write(text)

    return len(new_rules)


def load_and_parse_gfwlist(gfwlist_url: str) -> ParsedGFWList:
    raw_gfwlist = fetch_bytes(gfwlist_url)
    decoded_text = decode_gfwlist(decode_text(raw_gfwlist))
    return parse_gfwlist(decoded_text.splitlines())


def run_mode_replace_clash_rules(gfwlist_url: str, clash_url: str, output: str) -> int:
    parsed = load_and_parse_gfwlist(gfwlist_url)
    clash_text = decode_text(fetch_bytes(clash_url))
    return dump_clash_config_with_replaced_rules(clash_text, output, parsed)


def run_mode_rules_only(gfwlist_url: str, output: str) -> int:
    parsed = load_and_parse_gfwlist(gfwlist_url)
    rules = build_rules_provider_payload(parsed)
    dump_yaml_payload(rules, output)
    return len(rules)


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Convert gfwlist to Clash rules. "
            "Mode1: -gfwlist + -crash + -o replaces rules in fetched Clash config. "
            "Mode2: -gfwlist + -o outputs rules-only payload YAML."
        )
    )
    parser.add_argument("-gfwlist", required=True, help="gfwlist URL")
    parser.add_argument("-crash", "--clash", dest="clash_url", help="Clash config URL for mode1")
    parser.add_argument("-o", required=True, help="output path, supports {date} placeholder")
    return parser


def main() -> None:
    args = build_arg_parser().parse_args()
    output_path = expand_output_path(args.o)

    if args.clash_url:
        count = run_mode_replace_clash_rules(args.gfwlist, args.clash_url, output_path)
        print(f"Mode1 done. Replaced Clash rules with {count} lines -> {output_path}")
    else:
        count = run_mode_rules_only(args.gfwlist, output_path)
        print(f"Mode2 done. Generated {count} rules -> {output_path}")


if __name__ == "__main__":
    main()
