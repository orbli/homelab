# telegram-lexidus: read-only Telegram MCP server

Serves `https://telegram-lexidus.orbb.li/mcp` as a claude.ai custom connector for
the `@elixedus` Telegram account. What "read-only" means and how it is enforced is
at the top of `files/server.py`.

```
claude.ai ──► Cloudflare tunnel ──► Traefik ──► telegram-lexidus pod ──► Telegram
                                                   │ validates Keycloak JWT
                                                   │ (aud + group telegram-lexidus)
```

## Secret (out-of-band, never in git)

The pod reads one Secret, `telegram-session`, with three keys: `API_ID`,
`API_HASH`, `SESSION`. The session string is the whole Telegram account, not a
read-only token, so it is minted inside the cluster and piped straight into the
Secret without touching a workstation disk.

1. Get `api_id` / `api_hash`: sign in at https://my.telegram.org as the
   `@elixedus` account → *API development tools* → create an app.
2. Turn on a 2FA password for the account (Settings → Privacy and Security →
   Two-Step Verification) if it has none.
3. Mint the session from a throwaway pod (same egress IP the server will use):

   ```bash
   kubectl create namespace telegram-lexidus
   kubectl -n telegram-lexidus run tg-login --image=python:3.12-slim --restart=Never -- sleep 1800
   kubectl -n telegram-lexidus wait --for=condition=Ready pod/tg-login --timeout=120s
   kubectl -n telegram-lexidus cp kubernetes/manifests/telegram-lexidus/files/login.py tg-login:/tmp/login.py
   kubectl -n telegram-lexidus exec -it tg-login -- sh -c 'pip install -q telethon==1.46.0 && python /tmp/login.py'
   ```

   It asks for api_id, api_hash, the phone number, the login code Telegram sends
   to the account's other devices, and the 2FA password. It refuses any account
   other than `@elixedus`.
4. Create the Secret and remove the pod:

   ```bash
   kubectl -n telegram-lexidus exec tg-login -- cat /tmp/secret.env \
     | kubectl -n telegram-lexidus create secret generic telegram-session --from-env-file=/dev/stdin
   kubectl -n telegram-lexidus delete pod tg-login
   ```

To revoke: Telegram → Settings → Devices → end the `telegram-lexidus-mcp`
session. To rotate: revoke, `kubectl -n telegram-lexidus delete secret telegram-session`,
repeat steps 3-4, then `kubectl -n telegram-lexidus rollout restart deployment/telegram-lexidus`.

## Static bearer token (out-of-band, never in git)

For curl and scripts, the server also accepts one shared token from the
`telegram-lexidus-bearer` Secret (claude.ai cannot send a static token; it uses
the Keycloak flow below). Create or rotate it, then restart the pod:

```bash
openssl rand -hex 32 | kubectl -n telegram-lexidus create secret generic telegram-lexidus-bearer \
  --from-file=token=/dev/stdin --dry-run=client -o yaml | kubectl apply -f -
kubectl -n telegram-lexidus rollout restart deployment/telegram-lexidus
```

Use it:

```bash
TOKEN=$(kubectl -n telegram-lexidus get secret telegram-lexidus-bearer -o jsonpath='{.data.token}' | base64 -d)
curl -s https://telegram-lexidus.orbb.li/mcp \
  -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' -H 'Accept: application/json, text/event-stream' \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"list_chats","arguments":{"limit":5}}}'
```

## Deploy

After the Secret exists, merge to `master` and apply the Application once:

```bash
kubectl apply -f kubernetes/argocd/telegram-lexidus/telegram-lexidus-app.yaml
```

The same merge carries the Keycloak client (`keycloak-config/realms/orbb.li.yaml`),
the tunnel hostname (`cloudflared-namespace/public-hostnames/telegram-lexidus.yaml`)
and the DNSControl IGNOREs (`dns/dnsconfig.js`).

## Connect from claude.ai

Settings → Connectors → Add custom connector:

- URL: `https://telegram-lexidus.orbb.li/mcp`
- Advanced → OAuth Client ID: `telegram-lexidus` (no secret; public client + PKCE)

Sign in through Keycloak as a user in the `telegram-lexidus` group.

## Checks

```bash
kubectl -n telegram-lexidus logs deploy/telegram-lexidus | grep 'connected to Telegram'
curl -s https://telegram-lexidus.orbb.li/healthz                                  # {"status":"ok"}
curl -si -X POST https://telegram-lexidus.orbb.li/mcp | grep -i www-authenticate  # 401 + resource_metadata
```
