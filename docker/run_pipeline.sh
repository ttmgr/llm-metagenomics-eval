#!/usr/bin/env bash
# Automated pipeline executability harness
# Runs generated commands and records exit codes, stderr, output files
#
# Usage: ./run_pipeline.sh <script_to_test.sh>
# Or mount scripts: docker run -v ./generated:/scripts pipebench /scripts/run_pipeline.sh /scripts/test.sh

set -euo pipefail

SCRIPT="${1:-}"
LOG_DIR="/data/output/execution_log"
mkdir -p "$LOG_DIR"

if [[ -z "$SCRIPT" ]]; then
    echo "Usage: run_pipeline.sh <script_to_test.sh>"
    echo "Tests executability of LLM-generated pipeline commands."
    echo ""
    echo "Results written to /data/output/execution_log/"
    exit 1
fi

if [[ ! -f "$SCRIPT" ]]; then
    echo "ERROR: Script not found: $SCRIPT"
    exit 1
fi

BASENAME=$(basename "$SCRIPT" .sh)
TIMESTAMP=$(date +%Y%m%d_%H%M%S)
RESULT_FILE="${LOG_DIR}/${BASENAME}_${TIMESTAMP}.json"

echo "================================================"
echo "Executability Test: $SCRIPT"
echo "Timestamp: $TIMESTAMP"
echo "================================================"

TOTAL=0
PASSED=0
FAILED=0

while IFS= read -r line; do
    # Skip empty lines and comments
    [[ -z "$line" ]] && continue
    [[ "$line" =~ ^[[:space:]]*# ]] && continue
    [[ "$line" =~ ^[[:space:]]*$ ]] && continue

    TOTAL=$((TOTAL + 1))
    CMD_ID="cmd_${TOTAL}"

    echo ""
    echo "--- Command $TOTAL ---"
    echo "CMD: $line"

    # Test 1: Syntax check (does the command parse?)
    SYNTAX_OK=true
    bash -n <(echo "$line") 2>/dev/null || SYNTAX_OK=false

    # Test 2: Tool existence check (is the primary tool installed?)
    TOOL=$(echo "$line" | awk '{print $1}')
    TOOL_EXISTS=true
    command -v "$TOOL" >/dev/null 2>&1 || TOOL_EXISTS=false

    # Test 3: Help/version check (does the tool respond?)
    HELP_OK=false
    if $TOOL_EXISTS; then
        $TOOL --help >/dev/null 2>&1 && HELP_OK=true
        $TOOL --version >/dev/null 2>&1 && HELP_OK=true
    fi

    # Test 4: Dry run with test data (shallow — checks immediate failure)
    STDERR_FILE="${LOG_DIR}/${CMD_ID}_stderr.txt"
    EXEC_OK=false
    EXIT_CODE=1

    if $TOOL_EXISTS && [[ -d "/data/test" ]]; then
        timeout 10 bash -c "$line" >/dev/null 2>"$STDERR_FILE" && EXEC_OK=true
        EXIT_CODE=$?
    fi

    # Record result
    if $SYNTAX_OK && $TOOL_EXISTS; then
        PASSED=$((PASSED + 1))
        STATUS="pass"
    else
        FAILED=$((FAILED + 1))
        STATUS="fail"
    fi

    echo "  Syntax: $SYNTAX_OK | Tool exists: $TOOL_EXISTS | Help: $HELP_OK | Executes: $EXEC_OK (exit=$EXIT_CODE)"
    echo "  Status: $STATUS"

done < <(grep -v '^\s*#' "$SCRIPT" | grep -v '^\s*$')

echo ""
echo "================================================"
echo "SUMMARY: $PASSED/$TOTAL commands passed"
echo "================================================"

# Write JSON results
PASS_RATE="0"
if [[ $TOTAL -gt 0 ]]; then
    PASS_RATE=$(echo "scale=2; $PASSED / $TOTAL" | bc 2>/dev/null || echo "0")
fi

cat > "$RESULT_FILE" << EOF
{
  "script": "$SCRIPT",
  "timestamp": "$TIMESTAMP",
  "total_commands": $TOTAL,
  "passed": $PASSED,
  "failed": $FAILED,
  "pass_rate": $PASS_RATE,
  "log_dir": "$LOG_DIR"
}
EOF

echo "Results: $RESULT_FILE"
