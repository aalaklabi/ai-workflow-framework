"""Run the end-to-end example and assert that three failure cases block release."""

import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def call(*args, expected=0):
    result = subprocess.run([sys.executable, str(ROOT / "workflow.py"), *map(str, args)], capture_output=True, text=True)
    if result.returncode != expected:
        raise RuntimeError(result.stdout + result.stderr)


def main():
    brief = ROOT / "examples/brief.json"
    data = ROOT / "examples/fixture.csv"
    with tempfile.TemporaryDirectory() as directory:
        folder = Path(directory)
        context, draft, review, approval, report = (folder / name for name in (
            "context.json", "draft.json", "review.json", "approval.json", "report.md"))
        call("prepare", brief, data, "--out", context)
        call("draft", context, "--out", draft)
        call("verify", brief, data, draft, "--out", review)
        call("approve", review, "--reviewer", "Demonstration reviewer", "--out", approval)
        call("release", brief, data, draft, review, approval, "--out", report)
        contents = report.read_text(encoding="utf-8")
        assert "2868051.21" in contents and "3462361.51" in contents
        print(contents)

        tampered = json.loads(draft.read_text(encoding="utf-8"))
        tampered["claims"][0]["total"] = "1.00"
        bad_draft = folder / "bad-draft.json"
        bad_draft.write_text(json.dumps(tampered), encoding="utf-8")
        call("verify", brief, data, bad_draft, "--out", folder / "bad-review.json", expected=2)

        tampered_review = json.loads(review.read_text(encoding="utf-8"))
        tampered_review["periods_checked"] = 0
        bad_review = folder / "tampered-review.json"
        bad_review.write_text(json.dumps(tampered_review), encoding="utf-8")
        call("release", brief, data, draft, bad_review, approval, "--out", folder / "blocked.md", expected=2)

        changed_data = folder / "revised.csv"
        changed_data.write_text(data.read_text().replace("1577305.81", "1577305.80"), encoding="utf-8")
        redo_context, redo_draft, redo_review = (folder / name for name in ("new-context.json", "new-draft.json", "new-review.json"))
        call("prepare", brief, changed_data, "--out", redo_context)
        call("draft", redo_context, "--out", redo_draft)
        call("verify", brief, changed_data, redo_draft, "--out", redo_review)
        call("release", brief, changed_data, redo_draft, redo_review, approval, "--out", folder / "blocked.md", expected=2)
        assert not (folder / "blocked.md").exists()
        print("Verified that a changed claim, altered review, and stale approval all block release.")


if __name__ == "__main__":
    main()
