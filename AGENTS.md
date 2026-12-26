# Agent instructions

## Hardware verification before push or pull request

For changes that add support for a device or change how the integration
communicates with a device, test the proposed code in Home Assistant against a
real, locally available device of each affected model before pushing the branch
or opening a pull request. This applies to work on contributor branches too.
This requirement takes precedence over the beta procedure and the untested-hardware
checklist option in [CONTRIBUTING.md](CONTRIBUTING.md) for agent-assisted changes.

Exercise the affected behavior end to end. For a new device, verify discovery,
initial setup, and the readings and controls the change exposes. For a changed
command, verify the device's response and, where available, that Home Assistant
reads back the resulting state. Run the relevant automated checks in
[CONTRIBUTING.md](CONTRIBUTING.md) as well.

Record the tested device model, its firmware version, the Home Assistant
version, and the results in the pull request. List every skipped automated
or manual check by name and explain why it was skipped. If the required
hardware verification is incomplete or the firmware version is unknown, keep
the changes local and ask for access to the device or for a hands-on test of
the proposed revision. Reports from other revisions, mocked tests, and CI
results do not satisfy the hardware requirement.
