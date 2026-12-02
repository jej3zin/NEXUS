"""Administrator-selected cleanup entry for the dedicated worker service."""
import sys

sys.path.insert(0, '/opt/nexus-maintenance/backend')
from nexus.selfdev_job_cleanup import main

if __name__ == '__main__':
    raise SystemExit(main())
