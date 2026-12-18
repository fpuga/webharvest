# CLI

Development rules when writing code for the CLI. "Interface" here means how the CLI is modeled: arguments, options, commands. It could also be called the "CLI API".

The CLI is built with `argparse`. The entry point is `webharvest.cli:main(argv: list[str] | None = None) -> int`.

## Help is the manual

webharvest's help is the reference for agents and the output contract: flags, environment variables, configuration precedence, exit codes and the output format. It has two layers, as `gh`'s has, decided in [ticket 42](../../.scratch/harvester-v2/issues/42-help-progressive-disclosure.md):

- **Layer 1, each command's `--help`**: what changes how webharvest is called, or what to look at first. `webharvest --help` lists the commands, the help topics each with when to read it, and the exit codes. A command's `--help` holds its usage and options, the configuration table, what `--out-dir` holds in a few lines, the exit codes, a pointer to each topic that applies to it, and two examples. Its own options stay there, never in a topic.
- **Layer 2, `webharvest help <topic>`**: what is needed to interpret one result. The topics are `TOPICS` in `help_topics.py`, each with its name, the "when to read it" line the layer-1 helps print, and its text. Add to an existing topic first; a new topic only when a case asks for one. Commands and topics share one namespace: no topic is named like a command.
- `webharvest help` and `webharvest help <command>` print the same as `--help`; an unknown name is an error that lists the commands and topics.
- **Line cap.** Each layer-1 help has a line cap, measured at 80 columns: `HELP_MAX_LINES` in `tests/test_cli.py`, applied by `TestHelp`. It is only ever lowered. Raising it needs the human's approval, in the same commit that adds the text; text that does not fit goes to a topic. Topics have no cap.
- Help text is hand-wrapped within 80 columns, the width argparse falls back to when an agent reads through a pipe.
- Long help lives in module-level constants with `RawDescriptionHelpFormatter`.
- The `cli` tests assert where each documented fact lives: the configuration precedence in a command's `--help`, every `ExitCode` in each layer-1 help, everything else in its topic. Extend them when the help gains a contract. `TestSkill` checks the skill's actions against `webharvest help diagnostics`.
- The version is exposed as `--version`, not as a subcommand.

## CLI parameters

- Each command is an argparse subcommand (`webharvest page`). Options shared by the harvest commands are declared once in a parent parser and go after the command (`webharvest page --log-level debug …`); `help` takes none of them, and only `--version` and `--help` go before a command.
- Long option names only, no short flags (`-v` is ambiguous between `--verbose` and `--version`). argparse's own `-h` is the exception.
- The variable name equals the option name: `--log-level` is `args.log_level`, with no remapping.
- Modeling the parameters:
  - If a command has more than two required parameters, use options for all of them.
  - If a command has one or two required parameters, and other, less important parameters, use positional arguments for the required ones and options for the others.
  - If all parameters are optional, use options for all.
  - An exception decided by the output contract ([ticket 04](../../.scratch/harvester-v2/issues/04-output-contract.md)): `--out-dir` is a required option, not a positional.
- Every option that can also come from the environment has a `WEBHARVEST_<OPTION>` variable. The precedence is flag > environment variable > default, documented in the command's `--help`.
- A yes/no option is a pair, `--<option>` and `--no-<option>` (`argparse.BooleanOptionalAction`), so that the flag can override its variable either way. The values a yes/no variable accepts are in `config.py` and documented in the command's `--help`.
- Secrets are never accepted as flags.
- Validation that needs no network runs before any network work, so `--help` or a wrong option never triggers I/O.

## Output streams

- stdout carries results only.
- stderr carries everything else: errors, notices and logs.
- Errors are printed as `webharvest: error: <message>`, matching argparse's own style; logs as `webharvest: <level>: <message>`.

The output format comes from the output contract ([ticket 04](../../.scratch/harvester-v2/issues/04-output-contract.md)); webharvest's help owns it: `webharvest help output` (the output directory, the summary) and `webharvest help diagnostics` (the diagnostic codes). Each implementation slice documents there what it adds for reading a result, and its options in its command's `--help`. `summary(manifest, manifest_path)` builds stdout and `cli.py` prints it.

## Exit codes

Exit codes are values of `webharvest.exit_code.ExitCode`, never magic numbers. What each one means, and the rule that picks 0, 1 or 3 for a harvest (`exit_code_for(records)`), are documented only in the layer-1 helps. A new error path takes the code whose meaning there fits it; if none fits, that is a change to the output contract.
