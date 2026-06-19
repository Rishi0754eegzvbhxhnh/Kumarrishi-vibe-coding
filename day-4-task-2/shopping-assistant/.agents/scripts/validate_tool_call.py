import json
import sys


def main():
    try:
        # Read the tool call context from stdin
        input_data = sys.stdin.read()
        if not input_data.strip():
            sys.exit(0)  # If empty input, allow execution

        context = json.loads(input_data)

        # Extract command line string
        command = None

        # Check tool_input
        tool_input = context.get("tool_input", {})
        if isinstance(tool_input, dict):
            command = (
                tool_input.get("CommandLine")
                or tool_input.get("command")
                or tool_input.get("command_line")
                or tool_input.get("cmd")
            )

        # Check arguments
        if not command:
            arguments = context.get("arguments", {})
            if isinstance(arguments, dict):
                command = (
                    arguments.get("CommandLine")
                    or arguments.get("command")
                    or arguments.get("command_line")
                    or arguments.get("cmd")
                )

        # Check root level
        if not command:
            command = (
                context.get("CommandLine")
                or context.get("command")
                or context.get("command_line")
                or context.get("cmd")
            )

        # If still not found, check if the context is a string directly
        if not command and isinstance(context, str):
            command = context

        # If command is found, inspect it for destructive patterns
        if command and isinstance(command, str):
            command_lower = command.lower()
            destructive_patterns = ["rm -rf /", "rm -rf /*", "rm -rf  /"]
            for pattern in destructive_patterns:
                if pattern in command_lower:
                    print(
                        f"Security Block: Destructive command execution attempt detected ('{command}')",
                        file=sys.stderr,
                    )
                    sys.exit(2)  # Exit code 2 blocks execution in hooks

        sys.exit(0)  # Exit code 0 allows execution
    except Exception as e:
        # Fail closed for safety
        print(f"Error in validate_tool_call.py: {e!s}", file=sys.stderr)
        sys.exit(2)


if __name__ == "__main__":
    main()
