#!/usr/bin/env python3
"""
Automated executability scoring using Docker.

Runs LLM-generated pipeline commands inside a Docker container
with all bioinformatics tools pre-installed and reports results.

Usage:
    python scripts/auto_executability.py --build
    python scripts/auto_executability.py --script path/to/generated.sh
    python scripts/auto_executability.py --batch path/to/scripts_dir/
"""

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Optional

DOCKER_IMAGE = "pipebench:latest"
DOCKER_DIR = Path(__file__).resolve().parent.parent / "docker"


def build_image() -> bool:
    """Build the Docker image for executability testing."""
    print(f"Building Docker image '{DOCKER_IMAGE}' from {DOCKER_DIR}...")
    result = subprocess.run(
        ["docker", "build", "-t", DOCKER_IMAGE, str(DOCKER_DIR)],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        print(f"Build failed:\n{result.stderr}")
        return False
    print("Build successful.")
    return True


def image_exists() -> bool:
    """Check if the Docker image exists."""
    result = subprocess.run(
        ["docker", "image", "inspect", DOCKER_IMAGE],
        capture_output=True,
        text=True,
    )
    return result.returncode == 0


def test_script(script_path: Path) -> dict:
    """Run a single script through the Docker executability harness."""
    if not script_path.exists():
        return {"error": f"Script not found: {script_path}", "pass_rate": 0.0}

    abs_script = script_path.resolve()
    script_dir = abs_script.parent
    script_name = abs_script.name

    try:
        result = subprocess.run(
            [
                "docker", "run", "--rm",
                "-v", f"{script_dir}:/mounted_scripts:ro",
                DOCKER_IMAGE,
                "/scripts/run_pipeline.sh",
                f"/mounted_scripts/{script_name}",
            ],
            capture_output=True,
            text=True,
            timeout=120,
        )
    except subprocess.TimeoutExpired:
        return {
            "script": str(script_path),
            "error": "Execution timed out (120s)",
            "exit_code": -1,
        }

    return {
        "script": str(script_path),
        "stdout": result.stdout,
        "stderr": result.stderr,
        "exit_code": result.returncode,
    }


def test_batch(scripts_dir: Path) -> list[dict]:
    """Run all .sh scripts in a directory through the harness."""
    results = []
    scripts = sorted(scripts_dir.glob("*.sh"))
    if not scripts:
        print(f"No .sh files found in {scripts_dir}")
        return results

    for script in scripts:
        print(f"\nTesting: {script.name}")
        result = test_script(script)
        results.append(result)
        exit_code = result.get("exit_code", "N/A")
        print(f"  Exit code: {exit_code}")

    return results


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Automated executability scoring via Docker"
    )
    parser.add_argument("--build", action="store_true",
                        help="Build the Docker image")
    parser.add_argument("--script", type=Path,
                        help="Path to a single script to test")
    parser.add_argument("--batch", type=Path,
                        help="Path to directory of scripts to test")
    parser.add_argument("--output", type=Path,
                        help="Path to output JSON results file")
    args = parser.parse_args()

    if args.build:
        success = build_image()
        if not success:
            sys.exit(1)
        if not args.script and not args.batch:
            return

    if not image_exists() and not args.build:
        print(f"Docker image '{DOCKER_IMAGE}' not found. Run with --build first.")
        sys.exit(1)

    results: list[dict] = []
    if args.script:
        results.append(test_script(args.script))
    elif args.batch:
        results = test_batch(args.batch)
    else:
        parser.print_help()
        return

    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(results, indent=2))
        print(f"\nResults written to {args.output}")
    else:
        for r in results:
            print(json.dumps(r, indent=2))


if __name__ == "__main__":
    main()
