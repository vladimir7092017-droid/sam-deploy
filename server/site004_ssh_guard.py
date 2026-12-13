#!/usr/bin/env python3
"""Install root-owned with a fixed role in each SITE-004 key's forced command.

No shell, arguments, arbitrary docroot, or caller-provided manifest are accepted.
The private key belongs ONLY in protected GitHub Environment Secrets.
"""
import os
import sys

COMMANDS = {
    'probe': ('probe-write', 'probe-read', 'probe-remove'),
    'prepare': ('inventory', 'prepare'),
    'publish': ('publish', 'rollback'),
}


def select_operation(role, original_command):
    for operation in COMMANDS.get(role, ()):
        if original_command == f'site004-{operation}':
            return operation
    raise ValueError('Command not allowed for this SITE-004 key')


if __name__ == '__main__':
    if os.geteuid() == 0 or os.getuid() == 0:
        sys.exit('The release command must run as site-deploy, never root')
    if len(sys.argv) != 2:
        sys.exit('Exactly one fixed SITE-004 key role is required')
    try:
        operation = select_operation(sys.argv[1], os.environ.get('SSH_ORIGINAL_COMMAND', ''))
    except ValueError as error:
        sys.exit(str(error))
    os.execv('/usr/bin/python3',
             ['/usr/bin/python3', '/usr/local/libexec/site004_release.py', operation])
