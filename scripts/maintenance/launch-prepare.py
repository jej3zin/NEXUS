"""Administrator-selected offline preparation entry for the worker service."""
import sys

sys.path.insert(0, '/opt/nexus-maintenance/backend')
from nexus.selfdev_prepare_entry import main

if __name__ == '__main__':
    raise SystemExit(main())
