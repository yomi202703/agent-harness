# Keys

## macbook-id_ed25519.pub

The MacBook's SSH public key, generated 2026-07-29. Fingerprint
`SHA256:DFqGNVq8ecwX2XojYYkiqfGIDiGJOIufUE9xbcyqZa0`.

A public key is not a secret. It is here so the Windows host and the guest can install
it without anyone retyping a hundred characters and losing a byte. The matching private
key never leaves the MacBook, is passphrase-protected, and sits on a FileVault volume.

Section 01 installs it on the Windows host:

```powershell
$pub = Get-Content -Raw "_dev\plan\always-on-host\keys\macbook-id_ed25519.pub"
```

Section 03 installs it for `agent` on the guest:

```bash
sudo install -d -m 700 -o agent -g agent /home/agent/.ssh
sudo install -m 600 -o agent -g agent \
  _dev/plan/always-on-host/keys/macbook-id_ed25519.pub /home/agent/.ssh/authorized_keys
```

If this key is ever replaced, replace it here too and re-run both installs. A stale copy
here is worse than none: it looks authoritative and grants nothing.
