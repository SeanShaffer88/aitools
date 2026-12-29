# Check one local AI draft

Use a clean Git work area from `git-task`. Give the model a short task for
one tracked file. Use a private policy to name the file and any reference
files it can read. The command previews the work before it starts a model.

In a configured Windows Toolbox session:

    $tool = 'E:\DevTools\Toolbox.ps1'
    $plan = & $tool draft-review --workspace $taskArea --policy $policyFile --file README.md --task 'Make the first sentence shorter' | ConvertFrom-Json
    & $tool draft-review --workspace $taskArea --policy $policyFile --file README.md --task 'Make the first sentence shorter' --run --approve-sha256 $plan.plan_sha256

A preview does not call a model. It identifies the exact Git commit, file
bytes, policy, local program, and task text hash. If these change before
the run, the Toolbox refuses that run. It checks resources before it starts
the local AI. It records the prompt in the private audit folder.

The Toolbox makes one draft attempt. It checks the proposed patch at its
exact line positions and refuses a wrong or ambiguous match. If the files
change during work, it stops and reports that the result needs review.
It does not retry, apply the patch, start build tests, or send the result
to another service. Use the project checks after you review a proposal.

The approved local helper writes the draft to its review folder, not to
the Git work area. This workflow does not run the code the model proposes.
Do not give it secrets, even in a reference file. A patch that fits its
lines is not proof that the change is correct.

For a direct preview use `python -B tools/testing/toolbox-draft-review.py --help`.
Use the configured Toolbox command for the actual draft, so the local
model prompt and selected tools can be audited.

Use the [synthetic acceptance check](TOOLBOX-LOCAL-AI-ACCEPTANCE.md) to verify
the full draft and sandbox workflow without using project files.

After a reviewed patch is saved as a commit, use the optional `check-plan
--coverage` and `--review-evidence` workflow to track the changed paths and
supplied review claims. See [review coverage](TOOLBOX-CHECK-PLAN.md#record-review-coverage-for-the-same-saved-change).
This is a separate read-only check; it does not apply a model draft or verify
semantic review quality.
