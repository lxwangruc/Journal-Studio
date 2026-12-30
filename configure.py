"""Set the GitHub owner/repository for the app and Debian support metadata."""
from pathlib import Path
import re,sys
if len(sys.argv)!=2 or not re.fullmatch(r'[A-Za-z0-9-]+/[A-Za-z0-9_.-]+',sys.argv[1]):
    sys.exit("Usage: python3 configure.py OWNER/REPO")
for name in ('studio.py','package.sh','README.md','README.zh-CN.md'):
    p=Path(__file__).parent/name
    p.write_text(re.sub(r'https://github.com/[A-Za-z0-9-]+/[A-Za-z0-9_.-]+','https://github.com/'+sys.argv[1],p.read_text(encoding='utf8')),encoding='utf8')
