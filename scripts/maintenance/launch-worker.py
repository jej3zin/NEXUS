"""Install from independently reviewed root-owned code only."""
import sys

sys.path.insert(0, '/opt/nexus-maintenance/backend')
from nexus.selfdev_worker_entry import main

if __name__ == '__main__':
    raise SystemExit(main())
