## 1. Decision

- [ ] 1.1 Owner decides whether either part is wanted. Until then nothing below starts.
  Put to the owner as Q-M37-2 (`evidence/m37/README.md`), with the recommendation to withdraw both parts.

## 2. Admin tools

- [ ] 2.1 Service Definition, Provider and Consumer for `list_oauth_authorizations` and `approve_oauth_authorization`.
- [ ] 2.2 Refusal for any caller other than the bootstrap bearer on a local `Host`, before any effect.
- [ ] 2.3 A journey that approves an authorization through the tool and proves a remote caller cannot.

## 3. Provider credential

- [ ] 3.1 The provider environment names `host-agent-provider` and its credential file; the secret itself stays in the file.
- [ ] 3.2 Providers authenticate with `client_secret_basic` for public-URL verification.
- [ ] 3.3 A journey on a tunnel that verifies through the public URL with the provider credential.
