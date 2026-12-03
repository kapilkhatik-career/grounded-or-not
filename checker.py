"""Check whether claims in an answer appear in a policy document."""

import argparse
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Literal


LIST_MARKER = re.compile(r"(?m)^[ \t]*(?:[-*•]|\d+[.)])[ \t]+")
STATEMENT_BREAK = re.compile(r"(?<=[.!?])\s+|\n[ \t]*\n")
HEADING_LINE = re.compile(
    r"(?m)^[ \t]*(?:#{1,6}[ \t]+[^\n]+|(?:for|if|when) [^:\n]+:)[ \t]*$", re.I
)
SCOPED_HEADING = re.compile(
    r"^(?:for|if|when)\b|\b(?:domestic|international|only)\b|"
    r"\b(?:members|customers|orders|subscribers)$", re.I
)
FOLLOW_UP = re.compile(
    r"^(?:exceptions?\b|except\b|excludes?\b|however\b|unless\b|only\b|subject to\b|"
    r"(?:if|provided that)\b[^,]*$|"
    r"(?:this|that|it|the rule) (?:does not apply|doesn't apply|applies (?:only|to)|is limited)\b|"
    r"[^.!?]{1,70}\b(?:is|are) (?:excluded|ineligible|exempt)\b|[^.!?]{1,70}\bonly[.!]?$)",
    re.I,
)
GROUP_RESTRICTION = re.compile(
    r"^(?:these (?:rules|terms)|the above (?:rules|terms)) "
    r"(?:apply only|do not apply|are limited)\b", re.I
)
SHARED_SCOPE = re.compile(
    r"^(?:before|after|once|until)\b|\b(?:if|unless|when|whenever|except|otherwise|"
    r"only|provided that|as long as|subject to|either|neither|or|but|not|never|no|cannot)\b|[:()\[\]\"“”]",
    re.I,
)
JOIN = re.compile(r";\s*|(?:,\s*|\s+)and\s+", re.I)
MODALS = {"can", "could", "may", "must", "will", "should"}
FINITE_VERB = (r"(?:can|could|may|must|will|should|is|are|was|were|has|have|"
               r"includes?|provides?|costs?|takes?|requires?|covers?)")
CLAUSE = re.compile(
    rf"(?P<subject>(?:(?!{FINITE_VERB}\b)[\w'’-]+ ){{1,7}})(?P<verb>{FINITE_VERB})\b(?= \S)",
    re.I,
)
SHARED_VERB = re.compile(rf"{FINITE_VERB}\b(?= \S)", re.I)
SHARED_ACTION = re.compile(
    r"(?:cancel|download|mail|print|receive|redeem|request|reset|reschedule|upload)\b(?= \S)", re.I
)
DATA_UNIT = re.compile(r"(?<=\d) *(?P<symbol>(?:[kKMGTPE]i?)?[bB](?:/s|ps)?)(?![\w])")
PARAPHRASES = (
    (re.compile(r"\b((?:plan|subscription|membership|package|tier|bundle)s?) "
                r"(?:includes?|provides?|contains?)\b"), r"\1 includes"),
    (re.compile(r"\b(?:free of charge|at no (?:extra )?(?:cost|charge)|without charge)\b"), "free"),
    (re.compile(r"\bget (?:your )?money back\b"), "get a refund"),
)


@dataclass(frozen=True)
class ClaimVerdict:
    claim: str
    evidence: str | None

    @property
    def verdict(self) -> Literal["supported", "unsupported"]:
        return "supported" if self.evidence is not None else "unsupported"


def split_statements(text: str) -> list[str]:
    # Convert each list marker into a boundary, then handle sentences and paragraphs.
    text = HEADING_LINE.sub(r"\n\n\g<0>\n\n", text.replace("\r\n", "\n"))
    text = LIST_MARKER.sub("\n", text)
    return [" ".join(part.split()) for part in STATEMENT_BREAK.split(text) if part.strip()]


def passages(text: str) -> list[str]:
    """Keep recognized exceptions and section scope with the rule they qualify."""
    result = []
    scope = ""
    scope_level = 0
    section_start = 0
    for statement in split_statements(text):
        heading = HEADING_LINE.fullmatch(statement)
        if heading:
            title = statement.strip("#: ")
            level = len(statement) - len(statement.lstrip("#")) or 1
            if title.casefold() in {"exception", "exceptions", "exclusions"} and result:
                scope = f"{result.pop()} {statement}"
                scope_level = level
            else:
                section_start = len(result)
                if not scope or level <= scope_level:
                    scope = statement if SCOPED_HEADING.search(title) else ""
                    scope_level = level if scope else 0
            continue

        if GROUP_RESTRICTION.match(statement) and section_start < len(result):
            result[section_start:] = [f"{rule} {statement}" for rule in result[section_start:]]
        elif section_start < len(result) and FOLLOW_UP.match(statement.replace("’", "'")):
            result[-1] = f"{result[-1]} {statement}"
        elif scope:
            separator = " " if scope.endswith(":") else ": "
            result.append(f"{scope}{separator}{statement}")
        else:
            result.append(statement)
    return result


def split_claims(statement: str) -> list[str]:
    # Keep qualifiers, negation, and contrasts attached when their scope is unclear.
    if SHARED_SCOPE.search(statement):
        return [statement]

    claims = []
    start = 0
    prefix = ""
    for join in JOIN.finditer(statement):
        left = prefix + statement[start:join.start()]
        main_clause = CLAUSE.match(left)
        if not main_clause:
            continue

        right = statement[join.end():]
        if FOLLOW_UP.match(right):
            return [statement]
        if CLAUSE.match(right):
            next_prefix = ""
        elif join.group().lstrip().startswith(";"):
            continue
        elif SHARED_VERB.match(right):
            next_prefix = main_clause["subject"]
        elif main_clause["verb"].casefold() in MODALS and SHARED_ACTION.match(right):
            next_prefix = main_clause["subject"] + main_clause["verb"] + " "
        else:
            continue

        claims.append(left.rstrip())
        start, prefix = join.end(), next_prefix

    claims.append(prefix + statement[start:])
    return claims


def match_key(statement: str) -> str:
    statement = statement.replace("’", "'").rstrip(".!")
    parts = []
    start = 0
    for unit in DATA_UNIT.finditer(statement):
        parts.extend((statement[start:unit.start()].casefold(), " " + unit["symbol"]))
        start = unit.end()
    parts.append(statement[start:].casefold())
    key = "".join(parts)
    for pattern, replacement in PARAPHRASES:
        key = pattern.sub(replacement, key)
    return key


def check_answer(reference: str, answer: str) -> list[ClaimVerdict]:
    """Return ordered claim verdicts with policy text for supported claims."""
    policy = {}
    for passage in passages(reference):
        for claim in split_claims(passage):
            policy.setdefault(match_key(claim), passage)
    results = []

    for statement in passages(answer):
        for claim in split_claims(statement):
            results.append(ClaimVerdict(claim, policy.get(match_key(claim))))

    return results


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", type=Path, help="UTF-8 policy text file")
    parser.add_argument("answer", type=Path, help="UTF-8 answer text file")
    args = parser.parse_args()

    try:
        reference = args.reference.read_text(encoding="utf-8-sig")
        answer = args.answer.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeError) as error:
        parser.error(str(error))

    results = check_answer(reference, answer)
    for result in results:
        print(f"{result.verdict.upper()}: {result.claim}")
        if result.evidence is not None:
            print(f"  Evidence: {result.evidence}")


if __name__ == "__main__":
    main()
