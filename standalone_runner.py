"""
Standalone Zero-Setup Runner for University Wi-Fi Connectivity Manager.
Can be executed directly from any Windows terminal, command prompt, or by double-clicking.
"""

import os
import sys

# Ensure local proxy settings don't block localhost loopback
os.environ["NO_PROXY"] = "*"
os.environ["no_proxy"] = "*"
os.environ["HTTP_PROXY"] = ""
os.environ["HTTPS_PROXY"] = ""

from src.app.main import main

if __name__ == "__main__":
    sys.exit(main())
