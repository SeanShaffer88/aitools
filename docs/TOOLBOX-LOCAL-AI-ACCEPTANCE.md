# Check the installed local AI workflow

This Windows harness uses a fixed synthetic Python file. Supply the full
path to a trusted installed Toolbox.ps1 and a new scratch folder. Without
Run it reports the plan without creating files or invoking the Toolbox.
Add the Run switch to start one local model draft and one sandbox check.

    pwsh -NoProfile -File harnesses/testing/test_toolbox_local_ai_workflow.ps1 -Launcher E:\DevTools\Toolbox.ps1 -Scratch E:\DevWork\NewSyntheticAI

The model must change only the return value from 41 to 42. The harness
checks it in a disposable copy and asks the pinned Toolbox sandbox to
verify output. It never applies the draft to the original. Git and the
existing configured local model and sandbox are required for an actual
run. This does not test a real project or certify the model. No installer,
cloud call, or repeat model attempt is part of the harness.
