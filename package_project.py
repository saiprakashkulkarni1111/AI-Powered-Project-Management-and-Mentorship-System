import os
import zipfile
from pathlib import Path

def create_project_zip():
    base_dir = Path(__file__).resolve().parent
    output_zip = base_dir / "Reusable_AI_Scope_Agent.zip"

    exclude_dirs = {".venv", "__pycache__", ".pytest_cache", ".git", "venv", "env"}
    exclude_extensions = {".pyc", ".pyd", ".pyo", ".log"}
    exclude_files = {"Reusable_AI_Scope_Agent.zip", "scope_agent.db"}

    print(f"Packaging project from {base_dir} to {output_zip}...")
    file_count = 0

    with zipfile.ZipFile(output_zip, "w", zipfile.ZIP_DEFLATED) as zipf:
        for root, dirs, files in os.walk(base_dir):
            # Prune excluded directories in-place
            dirs[:] = [d for d in dirs if d not in exclude_dirs]

            for file in files:
                file_path = Path(root) / file
                if file in exclude_files:
                    continue
                if file_path.suffix in exclude_extensions:
                    continue

                rel_path = file_path.relative_to(base_dir)
                zipf.write(file_path, arcname=str(rel_path))
                file_count += 1

    size_mb = output_zip.stat().st_size / (1024 * 1024)
    print(f"Successfully packaged {file_count} files into {output_zip.name} ({size_mb:.2f} MB)")
    return output_zip

if __name__ == "__main__":
    create_project_zip()
