# Verifying releases

**Planned:** there is no release yet. This is what the [release workflow](../.github/workflows/release.yml) publishes for each `vX.Y.Z` tag: a wheel, an sdist, `SHA256SUMS`, an SPDX SBOM (`sbom.spdx.json`), a `.sigstore.json` signature bundle for each, and build provenance.

Checksums:

```bash
sha256sum -c SHA256SUMS
```

Signature, with [cosign](https://docs.sigstore.dev/):

```bash
cosign verify-blob \
  --bundle learnyourcode-X.Y.Z.tar.gz.sigstore.json \
  --certificate-identity https://github.com/HoneyBearTech/learnyourcode/.github/workflows/release.yml@refs/tags/vX.Y.Z \
  --certificate-oidc-issuer https://token.actions.githubusercontent.com \
  learnyourcode-X.Y.Z.tar.gz
```

Build provenance:

```bash
gh attestation verify learnyourcode-X.Y.Z.tar.gz --repo HoneyBearTech/learnyourcode
```

If something doesn't match, don't install it, and report it as described in [SECURITY.md](../SECURITY.md).
