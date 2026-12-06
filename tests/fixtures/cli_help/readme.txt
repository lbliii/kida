usage: kida readme [-h] [-o FILE] [--preset {default,minimal,library,cli}]
                   [--template FILE] [--set KEY=VALUE] [--depth DEPTH]
                   [--json]
                   [root]

positional arguments:
  root                  Project root directory (default: current directory)

options:
  -h, --help            show this help message and exit
  -o, --output FILE     Write to file instead of stdout
  --preset {default,minimal,library,cli}
                        Built-in template preset (default: auto-detected from
                        project type)
  --template FILE       Path to a custom Kida template (overrides --preset)
  --set KEY=VALUE       Override detected values (value is parsed as JSON,
                        falls back to string). Repeatable.
  --depth DEPTH         Directory tree depth (default: 2)
  --json                Dump auto-detected context as JSON instead of
                        rendering
