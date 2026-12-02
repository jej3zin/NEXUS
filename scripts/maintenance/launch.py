"""Installed only from an independently reviewed, root-owned release."""
import sys

sys.path.insert(0, '/opt/nexus-maintenance/backend')
from nexus.selfdev_startup_daemon import main

if __name__ == '__main__':
    main()
