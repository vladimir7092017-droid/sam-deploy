#!/usr/bin/env python3
"""Forced command with a role fixed in the server's authorized_keys."""
import os
import sys
from pathlib import Path
ROLES={"canary":{"site007-canary"},"prepare":{"site007-prepare"},
       "release":{"site007-publish","site007-rollback"}}
def command(role, original):
    if original not in ROLES.get(role,set()):
        raise ValueError("command denied")
    return original.removeprefix("site007-")
if __name__=="__main__":
    if os.getuid()==0 or os.geteuid()==0 or len(sys.argv)!=2:
        sys.exit("denied")
    op=command(sys.argv[1],os.environ.get("SSH_ORIGINAL_COMMAND",""))
    script=str(Path(__file__).resolve().with_name("release.py"))
    os.execv("/usr/bin/python3",["python3","-I",script,op])
