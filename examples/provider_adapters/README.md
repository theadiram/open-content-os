# Provider Adapter Examples

These files show how a customizer can implement live providers without changing the rest of the framework.

They are examples, not default runtime adapters.

Before using one:

1. Choose a vendor.
2. Add the required env vars to your shell or `.env`.
3. Implement the HTTP call.
4. Normalize the response into `ProviderCallResult`.
5. Run `ocf doctor`.

See `docs/PROVIDER_ADAPTERS.md` for the design contract.

