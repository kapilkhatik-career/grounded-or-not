# Grounded or Not

A Python CLI that checks each claim in an AI answer against a policy document. It prints a verdict for each claim in order and shows the matching policy text for supported claims.

## Run it

From this directory, run the command below with Python 3.10 or newer. The CLI uses only the Python standard library.

```sh
python checker.py examples/mixed/reference.txt examples/mixed/answer.txt
```

```text
SUPPORTED: Guests can cancel a desk reservation up to 24 hours before it starts
  Evidence: Guests can cancel a desk reservation up to 24 hours before it starts.
UNSUPPORTED: guests can request a cash refund at the front desk.
```

To check your own answer, pass the reference file first and the answer file second. Save both files as UTF-8 plain text.

## Examples and tests

| Example | Expected verdicts |
| --- | --- |
| `examples/supported` | Supported, supported |
| `examples/unsupported` | Unsupported |
| `examples/mixed` | Supported, unsupported |

Run the tests with one command. They cover all three examples, the mixed example’s CLI output, compound claims, exceptions, data units, and paraphrases.

```sh
python -m unittest -v
```

## How it works

The checker splits both the answer and the policy into statements and detects common compound claims. For example, “Members can print receipts and request refunds” becomes two claims. When the policy joins two independent rules, each rule can cite the original passage. The checker keeps recognized exceptions and conditional wording with the rules they qualify.

Matching uses normalized text and a short list of paraphrases. For example, a plan that “includes” a benefit can “provide” it, and “at no cost” can match “free.” Prose matching ignores capitalization while data-unit symbols retain their case. `8 MB` and `8 Mb` are different quantities.

An unsupported verdict means the checker found no matching evidence. Unfamiliar paraphrases, abbreviations, and exceptions far from the rule they qualify can still lead to incorrect verdicts. Clauses with ambiguous scope sometimes receive one combined verdict.

With more time, I would build a held-out set of real support answers with claim-level labels and measure how often the checker approves an answer that broadens a policy rule.
