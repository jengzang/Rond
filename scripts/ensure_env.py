#!/usr/bin/env python3
from env_utils import ENV_PATH, ensure_local_env


def main() -> None:
    created = ensure_local_env()
    if created:
        print(f"created {ENV_PATH}")
    else:
        print(f"{ENV_PATH} already exists")


if __name__ == "__main__":
    main()
