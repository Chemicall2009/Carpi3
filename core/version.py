import os
import subprocess

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SEMVER = "v2.4.0"

def get_version_info():
    try:
        short_hash = subprocess.check_output(
            ["git", "-C", BASE_DIR, "rev-parse", "--short", "HEAD"],
            text=True, stderr=subprocess.DEVNULL
        ).strip()
        count = subprocess.check_output(
            ["git", "-C", BASE_DIR, "rev-list", "--count", "HEAD"],
            text=True, stderr=subprocess.DEVNULL
        ).strip()
        msg = subprocess.check_output(
            ["git", "-C", BASE_DIR, "log", "-1", "--pretty=%s"],
            text=True, stderr=subprocess.DEVNULL
        ).strip()
        return {
            "version": f"{SEMVER}.{count}",
            "commit": short_hash,
            "full": f"{SEMVER}.{count} ({short_hash})",
            "last_commit_msg": msg
        }
    except Exception:
        return {
            "version": SEMVER,
            "commit": "local",
            "full": f"{SEMVER} (local)",
            "last_commit_msg": "Локальная сборка"
        }
