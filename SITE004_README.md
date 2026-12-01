# SITE-004 — смартангар.рф: restricted public-email release candidate

This repo is public. Never commit private keys, server source archives, backup files, customer data, or mail/form recipient configuration.

## Approved public contacts

| Domain | Public email | SITE-004 change? |
| --- | --- | --- |
| smartangar.ru | Angarlp@yandex.ru | No |
| смартангар.рф (without hyphen) | smartangar@yandex.ru | Yes |
| смарт-ангар.рф (with hyphen) | Angarlp@yandex.ru | No |

The server-side form recipients and handlers, PHP, API, SMTP, and CRM remain unchanged. A separate issue SITE-002 covers the two-email concern on the hyphenated site.

## Included files

- server/site004_release.py — inventories .html/.htm files and supports prepare/publish/rollback **only after an exact-byte reviewed manifest** is installed. It checks the original SHA-256, refuses symlinks and unexpected file changes, preserves the original for rollback, and blocks form/script edits.
- server/site004_ssh_guard.py — separates fixed commands by SSH-key role. Install root-owned in a locked path and invoke using a restricted authorized_keys command for the unprivileged site-deploy user.
- .github/workflows/site004-tests.yml — PR unit tests, no deployment.
- .github/workflows/site004-release.yml — manual workflow_dispatch. Each role uses its own GitHub Environment and distinct SSH key, with approval rules and host-key pinning configured before use.

## Required first: authorized technical Work / server administrator

1. Verify the **actual nginx configuration**, document root, ownership, form handlers, and public contact content for смартангар.рф; proposed root is /var/www/smartangar-rf/public_html. Do not assume the URL and directory match just from the name.
2. On SAM, install the two reviewed Python scripts as root-owned, user-non-writable files under /usr/local/libexec. Create an actual reviewed manifest in /etc/site-deploy/site004-manifest.json, owned by root. Do not use a manifest with dummy hashes, and do not send private customer data to public GitHub.
3. Grant site-deploy the *minimal* ownership and directory rename rights needed for **only reviewed HTML files**, not all /var/www, PHP, or other clients. Check backup parent /home/site-deploy and existing backups before setting up /home/site-deploy/site004-backup. Do not chown the whole document root.
4. Configure one distinct public key per approved role, using the table below. Preserve the existing check-smartangar key. Store each private key under its role-specific secret name only in its corresponding protected GitHub Environment. Set SAM_HOST and SAM_HOST_FINGERPRINT for each environment. Keep the publish key unavailable until separately approved.
5. With appropriate Environment approval, run inventory and prepare; verify hashes and private backup before approving a **separate** publish run. Then check all three public domains including cache bypass and the existing form-delivery route. Keep rollback enabled.
6. If live content is generated from PHP, CMS, Tilda, JavaScript, or templates rather than actual editable HTML files, stop — this HTML-only release candidate is unsuitable and needs a different reviewed implementation.

| Forced-command role | Exact SSH commands | GitHub Environment | Secret |
| --- | --- | --- | --- |
| probe | site004-probe-write, site004-probe-read, site004-probe-remove | production-smartangar-probe | SITE004_PROBE_SSH_KEY |
| prepare | site004-inventory, site004-prepare | production-smartangar-prepare | SITE004_PREPARE_SSH_KEY |
| publish | site004-publish, site004-rollback | production-smartangar | SITE004_PUBLISH_SSH_KEY |

Use one line per key, for example: `restrict,command="/usr/local/libexec/site004_ssh_guard.py probe" ssh-ed25519 <probe-public-key>`. Replace the role and key together for each of the other lines. The role is part of the installed forced command, while the client supplies only one exact SSH command from its row.

## One-file probe and cleanup

After approval, root installs /etc/site-deploy/site004-probe.json as a root-owned regular file in the root-owned configuration directory, mode 0644. Set `nonce` to a new 32-character lowercase hex value and `expires_at` to a Unix timestamp in seconds within the next 24 hours. The file is `sam29-deploy-probe-<nonce>.html` in the fixed site root. Its deterministic HTML body contains only the nonce. Provision enough time to clean up before expiration.

1. Verify the path is absent and the canonical HTTPS URL returns 404 with normal TLS validation.
2. With the probe key, run `site004-probe-write` and `site004-probe-read`. The two JSON receipts must agree on path and SHA-256. Fetch the HTTPS URL with a fresh query and cache bypass, require HTTP 200 without redirects, and compare the hash of the response bytes with the receipts.
3. Use `site004-probe-remove`, then confirm on disk and via a fresh HTTPS GET that the probe is absent and returns 404. Confirm the original HTML hash is unchanged. Revoke the probe key and remove its root-owned config after acceptance.
4. On failure, stop the sequence and use the exact-path remove command while the window is open. If the window has closed or the file differs from its receipt, the administrator must inspect it and perform cleanup separately. The probe never overwrites an existing file.

## Manifest format (illustrative only)

Do not use the placeholder SHA-256 below. Build the actual manifest from reviewed SAM files.

~~~json
{
  "domain": "смартангар.рф",
  "root": "/var/www/smartangar-rf/public_html",
  "files": [
    {
      "path": "index.html",
      "sha256": "REAL_64_CHARACTER_SHA256_OF_CURRENT_FILE",
      "edits": [{"before": "mailto:Angarlp@yandex.ru"}]
    }
  ]
}
~~~

The tool permits ONLY the exact replacement Angarlp@yandex.ru → smartangar@yandex.ru within a unique reviewed HTML fragment. It refuses to change any inline script, form or PHP source and requires source files to be owned by the unprivileged publisher.

## Tests and release status

Run as an **unprivileged** user:

~~~sh
python3 -m unittest discover -s tests -p 'test_site004_*.py' -v
~~~

The synthetic tests cover inventory, backup, publish/rollback, unchanged form contents, bad manifests and hashes, symlink protection, probe creation/read/removal and role separation. Production access, actual HTML compatibility, delivery of leads and publication require separate acceptance. The server component is installed in its own approved change window.
