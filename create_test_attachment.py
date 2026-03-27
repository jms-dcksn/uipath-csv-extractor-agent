from __future__ import annotations

import argparse
import json
import mimetypes
import os
from pathlib import Path

from uipath.platform import UiPath


def load_env_file(env_path: Path) -> None:
    if not env_path.exists():
        return

    for raw_line in env_path.read_text().splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue

        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()

        if key and key not in os.environ:
            os.environ[key] = value


def build_input_payload(file_path: Path, attachment_id: str) -> dict[str, object]:
    mime_type, _ = mimetypes.guess_type(file_path.name)
    return {
        "paystub_file": {
            "ID": attachment_id,
            "FullName": file_path.name,
            "MimeType": mime_type or "application/octet-stream",
            "Metadata": {},
        }
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Upload a local PDF as a UiPath attachment and refresh input.json."
    )
    parser.add_argument(
        "file",
        nargs="?",
        default="loan_app_paystub.pdf",
        help="Local file to upload. Defaults to loan_app_paystub.pdf",
    )
    parser.add_argument(
        "--input-json",
        default="input.json",
        help="Path to the input JSON file to write. Defaults to input.json",
    )
    args = parser.parse_args()

    project_root = Path(__file__).resolve().parent
    load_env_file(project_root / ".env")

    file_path = (project_root / args.file).resolve()
    if not file_path.exists():
        raise FileNotFoundError(f"Local file not found: {file_path}")

    input_json_path = (project_root / args.input_json).resolve()

    sdk = UiPath()
    attachment_id = sdk.attachments.upload(
        name=file_path.name,
        source_path=str(file_path),
    )

    payload = build_input_payload(file_path, str(attachment_id))
    input_json_path.write_text(json.dumps(payload, indent=2) + "\n")

    print(f"Uploaded attachment: {attachment_id}")
    print(f"Wrote input file: {input_json_path}")
    print("Next step:")
    print("uv run uipath run main.py --file input.json")


if __name__ == "__main__":
    main()