# CLI

Development rules when writing code for the CLI. "Interface" here means how the CLI is modeled: arguments, options, commands. It could also be called the "CLI API".

The CLI is built with `argparse`. The entry point is `webharvest.cli:main(argv: list[str] | None = None) -> int`.

## Help is the manual

- `webharvest --help` is the reference for agents: flags, environment variables, configuration precedence, exit codes and, once defined, the output format.
- Long help lives in module-level constants with `RawDescriptionHelpFormatter`.
- A `cli` test asserts that the help keeps documenting the configuration precedence and every `ExitCode`. Extend it when the help gains a contract.
- The version is exposed as `--version`, not as a subcommand.

## CLI parameters

- Each command is an argparse subcommand (`webharvest page`). Options shared by every command are declared once in a parent parser and go after the command (`webharvest page --log-level debug …`); only `--version` and `--help` go before it.
- Long option names only, no short flags (`-v` is ambiguous between `--verbose` and `--version`). argparse's own `-h` is the exception.
- The variable name equals the option name: `--log-level` is `args.log_level`, with no remapping.
- Modeling the parameters:
  - If a command has more than two required parameters, use options for all of them.
  - If a command has one or two required parameters, and other, less important parameters, use positional arguments for the required ones and options for the others.
  - If all parameters are optional, use options for all.
- Every option that can also come from the environment has a `WEBHARVEST_<OPTION>` variable. The precedence is flag > environment variable > default, documented in `--help`.
- Secrets are never accepted as flags.
- Validation that needs no network runs before any network work, so `--help` or a wrong option never triggers I/O.

## Output streams

- stdout carries results only.
- stderr carries everything else: errors, notices and logs.
- Errors are printed as `webharvest: error: <message>`, matching argparse's own style; logs as `webharvest: <level>: <message>`.

The output format comes from the output contract ([ticket 04](../../.scratch/harvester-v2/issues/04-output-contract.md)); `--help` owns it (the output directory, the summary, the diagnostic codes), and each implementation slice documents there what it adds. `summary(report)` builds stdout and `cli.py` prints it.

## Exit codes

Exit codes are values of `webharvest.exit_code.ExitCode`, never magic numbers:

| Code | Name             | Meaning                                                                         |
| ---- | ---------------- | ------------------------------------------------------------------------------- |
| 0    | `SUCCESS`        | Success.                                                                        |
| 1    | `BUSINESS_ERROR` | The harvest failed for a reason outside webharvest.                             |
| 2    | `ANOMALY`        | Invalid usage or configuration, or an internal error. argparse's errors exit 2. |
| 3    | `PARTIAL`        | Some page harvested, but not all that the run had to harvest.                   |

What decides 0, 1 and 3 for a harvest is `exit_code_for(records)` in `webharvest.exit_code`; `--help` documents the rule for agents.
