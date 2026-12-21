# Share the FPT demo

Deploy one folder, `fdx-digital-worker`. It includes the web app, API, worker, SQLite schema, synthetic fixtures, DeepSeek Harness build files and reviewed Proterial dependency. The API and worker use the bundled sources directly. Use an access-controlled preview with synthetic internal records and keep the upstream license with the source bundle. [Bundled source and license](reuse.md)

## Recommended Oracle alternative: AWS EC2 `t4g.small`

For the full AWS console and Terminal checklist, use the [AWS deployment runbook](deploy-aws.md).

Use an Ubuntu 24.04 ARM64 EC2 `t4g.small` in Singapore for a small demo. This is the same Linux architecture already tested for the DeepSeek runner. AWS lists the `t4g.small` compute offer at 750 hours per month through December 31, 2027, including its Singapore region. With 2 GiB of RAM, plan for a small preview and test the build and live runner on the VM before sharing. Disk, public IP and surplus CPU credit charges have separate terms. If you are eligible for the new AWS Free account plan, it starts with $100 in credits and lasts up to six months or until credits run out. Back up SQLite before the plan ends. DeepSeek inference uses your separate provider balance. [T4g offer and regions](https://aws.amazon.com/ec2/faqs/), [EC2 VM sizes](https://docs.aws.amazon.com/ec2/latest/instancetypes/gp.html), [AWS Free account plan](https://docs.aws.amazon.com/awsaccountbilling/latest/aboutv2/free-tier-plans.html), [AWS public IPv4 pricing](https://aws.amazon.com/vpc/pricing/)

In the EC2 launch wizard choose the **Ubuntu Server 24.04 LTS (64-bit Arm)** image, `t4g.small`, a persistent `gp3` boot volume and an SSH key. Review the costs for your account before launching. Choose **Standard** CPU credit mode if you want to cap burst usage. Allow inbound SSH from your IP. Configure ngrok on the VM for the authenticated browser link and keep the FDX ports on loopback. Use the deployment steps below after the VM is ready. [Launch EC2](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/EC2_GetStarted.html), [EC2 SSH instructions](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/connect-to-linux-instance.html), [CPU credit modes](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/burstable-performance-instances-standard-mode.html)

## Run the demo on a cloud VM with DeepSeek

The VM runs the web app, Python API, worker, gateway, database and Docker. It keeps serving after you disconnect SSH or shut down your Mac. Run the free ngrok agent **on the VM** for a stable HTTPS preview address. [ngrok free limits](https://ngrok.com/docs/pricing-limits/free-plan-limits)

1. Start with an SSH-accessible Ubuntu 24.04 ARM64 VM. If using Oracle Cloud, create an Always Free `VM.Standard.A1.Flex` in your home region with 2 OCPUs and 12 GB RAM within your tenancy's free allowance. Oracle's free VM availability depends on region capacity and Oracle can reclaim idle instances. Give the VM outbound internet access and an SSH key. Allow SSH from your network and sign in with `ssh ubuntu@SERVER_IP`. [Oracle Always Free](https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm)
2. Install Git, rsync, make, Python 3.12 with venv, uv, Node 24.18.0, pnpm 11.16.0, the ARM64 Docker Engine and the Linux ngrok agent. Give the `ubuntu` user access to Docker and confirm `docker info` works in a new SSH session as that user. Record `command -v pnpm` and `command -v ngrok` for the service definitions. [Docker on Ubuntu](https://docs.docker.com/engine/install/ubuntu/), [Linux ngrok installation](https://ngrok.com/download/linux?tab=download)
3. From the Mac, transfer `fdx-digital-worker`. The bundled source travels with it under `vendor/proterial`. Set up the VM's Python and Node environments and secrets on the VM.

   ```sh
   cd "$HOME/FPT Digital"
   rsync -az --include='.env.example' --exclude='.env*' --exclude='.venv' \
     --exclude='.fdx' --exclude='.cache' --exclude='.next' --exclude='node_modules' \
     --exclude='artifacts' --exclude='__pycache__' fdx-digital-worker/ ubuntu@SERVER_IP:~/fdx-digital-worker/
   ```

4. On the VM, create `.env` from `.env.example` with restrictive permissions and enter the same approved DeepSeek settings used on the Mac. Set `FDX_PUBLIC_ORIGIN` to the exact HTTPS dev domain shown in the ngrok dashboard. Set `FDX_DSH_ENABLED=1`, `FDX_DSH_LIVE_OPT_IN=1` and `FDX_SYNTHETIC=1`. Keep the DeepSeek key in `.env`. Start with a fresh SQLite database on the VM's persistent boot volume.

   ```sh
   cd ~/fdx-digital-worker
   test -f .env || (umask 077; cp .env.example .env)
   nano .env
   make setup fixtures seed build
   make dsh-build
   make dsh-check
   make dsh-live
   ```

5. Configure `ngrok config add-authtoken` as the `ubuntu` user. Save this policy at `/home/ubuntu/fdx-ngrok-policy.yml`, set its permissions to `600`, and choose a long unique demo password. Visitors authenticate in a browser. The demo role picker is available to them after sign-in. [ngrok HTTP endpoint and authentication](https://ngrok.com/docs/gateway/endpoints/http)

   ```yaml
   on_http_request:
     - actions:
         - type: basic-auth
           config:
             credentials:
               - "demo:REPLACE_WITH_A_LONG_UNIQUE_PASSWORD"
   ```

6. Save `/etc/systemd/system/fdx.service` with the following contents. If `pnpm` lives outside the listed directories, add its parent directory to `PATH`.

   ```ini
   [Unit]
   Description=FDX Vietnamese purchasing demo
   After=network-online.target docker.service
   Wants=network-online.target
   Requires=docker.service

   [Service]
   User=ubuntu
   WorkingDirectory=/home/ubuntu/fdx-digital-worker
   Environment=PATH=/home/ubuntu/.local/bin:/usr/local/bin:/usr/bin:/bin
   ExecStart=/home/ubuntu/fdx-digital-worker/.venv/bin/python /home/ubuntu/fdx-digital-worker/scripts/dev.py --production
   Restart=on-failure
   RestartSec=3

   [Install]
   WantedBy=multi-user.target
   ```

   Save `/etc/systemd/system/fdx-ngrok.service` with the following contents. Replace `/usr/bin/ngrok` with the installed path reported by `command -v ngrok` if it differs.

   ```ini
   [Unit]
   Description=FDX authenticated HTTPS demo link
   After=network-online.target fdx.service
   Wants=network-online.target

   [Service]
   User=ubuntu
   ExecStart=/usr/bin/ngrok http http://127.0.0.1:3210 --traffic-policy-file /home/ubuntu/fdx-ngrok-policy.yml --log stdout
   Restart=on-failure
   RestartSec=3

   [Install]
   WantedBy=multi-user.target
   ```

   Enable both services and check them.

   ```sh
   sudo systemctl daemon-reload
   sudo systemctl enable --now fdx.service fdx-ngrok.service
   sudo systemctl status fdx.service fdx-ngrok.service --no-pager
   ```

7. Open the ngrok URL from an independent browser. Click **Visit Site** if ngrok displays its free-tier interstitial, then use the `demo` login. Verify **Trợ giúp**, the role picker and **Giá mua nội bộ**. As Quang Minh, open `I131` and click **Đề xuất bằng AI** to verify one live run through the public URL. Request and spend limits apply per run. Give access to people who should be able to use paid inference. [ngrok browser interstitial](https://ngrok.com/docs/faq/browser-warning)

## Share a private HTTPS link from your computer

1. Build and start FDX. Use the existing `.env` if you have one. The app starts on `http://127.0.0.1:3210` with three loopback listeners. Stop a previous instance with `make stop` if it already runs on those ports.

   ```sh
   make fixtures
   make build
   make serve
   ```

2. Install Tailscale and sign in on the host and viewers' devices. Use an approved Tailscale network with HTTPS certificates and access permissions for the intended viewers. In a second terminal, run `tailscale serve --bg 3210`. Copy the HTTPS URL shown. [Tailscale team preview instructions](https://tailscale.com/docs/use-cases/application-testing/share-local-dev-server-with-team)
3. In the project's `.env`, set `FDX_PUBLIC_ORIGIN` to that exact HTTPS origin, such as `https://your-computer.your-tailnet.ts.net`, with the trailing slash removed. Restart FDX so its API accepts session and write requests from that URL. Send the URL to viewers and verify it from one other device. Open **Trợ giúp**, then start a demo session and check that changing roles works.
4. Keep the computer awake and both FDX and Tailscale running while viewers use the link. When the demo ends, disable this Serve listener with `tailscale serve --https=443 off`. [Tailscale Serve command reference](https://tailscale.com/docs/reference/tailscale-cli/serve)

## Keep the demo accessible on a server

Use one host or VM with an HTTPS domain and sign-in at the reverse proxy. Copy `fdx-digital-worker`, including `vendor/proterial`. The host needs Python 3.12, uv, Node and pnpm, plus Docker for live DeepSeek. Run `make setup fixtures seed build`, then use `make serve` for a foreground check. The systemd example above runs the same supervisor after reboot. Set `FDX_DATA_DIR` to persistent storage if you use a separate volume for the demo database. Store the `.env` on the host and restrict its permissions.

Set `FDX_PUBLIC_ORIGIN=https://demo.example.com` in `.env` to match the viewer URL. Route HTTPS traffic to `127.0.0.1:3210` and keep the API and gateway on loopback. Use your organization's sign-in or, for a small approved demo, protect the whole site with a Caddy login. Configure the real DNS name and create a password hash with `caddy hash-password`. [Caddy HTTPS reverse proxy](https://caddyserver.com/docs/quick-starts/reverse-proxy), [Caddy sign-in configuration](https://caddyserver.com/docs/caddyfile/directives/basic_auth)

```caddyfile
demo.example.com {
	basic_auth {
		presenter REPLACE_WITH_CADDY_PASSWORD_HASH
	}
	reverse_proxy 127.0.0.1:3210
}
```

Open the hosted URL in a fresh browser. Check that the edge prompts for sign-in, the FDX role selector works, the charts load and Help opens. If you plan to import files or run AI jobs with viewers, test those through the same URL before presenting. Viewers on the same instance share dataset changes and analyst confirmations. A fresh database gives a repeatable rehearsal. [Demo scripts and fixture details](demo.vi.md)

## Decide whether to turn on live DeepSeek

The standalone roles, imports, product matching rules, charts, evidence, negotiations and rule-based procurement workflows run with DeepSeek off. Leave it off for a shared self-service preview that only needs those features. Enable it on the host to show a real **Đề xuất bằng AI** recommendation and the AI-only procurement features. A model proposal still needs a separate human confirmation to enter the benchmark.

1. Start Docker on the host and run `make dsh-build && make dsh-check`. This builds the pinned runner and proves the SDK tool calls with the test provider.
2. Use an approved HTTPS Anthropic-compatible Messages provider and credential. If direct DeepSeek is approved for your demo, its documented `DEEPSEEK_BASE_URL` is `https://api.deepseek.com/anthropic`, its `FDX_APPROVED_PROVIDER_HOST` is `api.deepseek.com`, and `deepseek-flash` is an example `FDX_MODEL`. The app appends `/v1/messages` to the base. Use your approved model and current input and output rates. [DeepSeek Messages endpoint](https://api-docs.deepseek.com/guides/anthropic_api/)
3. Set `DEEPSEEK_API_KEY`, `FDX_DSH_ENABLED=1`, `FDX_DSH_LIVE_OPT_IN=1`, `FDX_PROVIDER=deepseek`, `FDX_DSH_MAX_REQUESTS` (1 to 6), `FDX_DSH_MAX_SPEND_USD` and the two USD-per-million-token fields in `.env`. Keep the key on the host. Request and spend limits apply per model session, so give paid inference access only to approved viewers. [Environment template](../.env.example)
4. Run `make dsh-live` to check two paid identity scenarios and confirm evidence receipts. Restart the app, then use the analyst role to open `I-ALIAS` and click **Đề xuất bằng AI**. Open **Trạng thái hệ thống** to check whether DSH was verified. The optional **Đánh giá bằng AI** action in **Cải tiến** uses the same DeepSeek configuration, with a ceiling of one request and the lower of the configured budget and US$0.03.

If the test prints `provider_http_402`, check the API balance in the provider account that issued the key. FDX's local spend ceiling limits a run and provider billing supplies the API credit. After the account balance is available, rerun `make dsh-live`. [DeepSeek error codes](https://api-docs.deepseek.com/quick_start/error_codes/), [DeepSeek top-up](https://platform.deepseek.com/top_up)
