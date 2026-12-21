# Deploy FDX on AWS EC2 with live DeepSeek

This runbook uses one Ubuntu ARM64 cloud server and one password-protected ngrok URL. Your Mac is used to send the first copy of `fdx-digital-worker` and to administer the server. AWS runs the app, worker, SQLite database, Docker and tunnel after you disconnect. The Proterial files travel inside `fdx-digital-worker/vendor/proterial`.

To use Qwen4-35B-A3B alongside DeepSeek for product identity on an existing server, follow the [Qwen setup guide](qwen-demo.md).

## Quick path

Create the server in Step 1. Gather its public IP, the `.pem` SSH key, your [ngrok Dev Domain and Authtoken](https://dashboard.ngrok.com/), and the DeepSeek key you already used locally. Then run this on your Mac:

```sh
cd "$HOME/FPT Digital/fdx-digital-worker"
chmod 400 "$HOME/Downloads/fdx-demo.pem"
bash scripts/deploy_aws.sh PASTE_PUBLIC_IP "$HOME/Downloads/fdx-demo.pem"
```

The command installs and uploads the app, guides you through the credentials and demo password, builds FDX and DeepSeek Harness, and starts both services on the VM. It offers an optional paid DeepSeek check and confirms that the public link requires authentication. Use the printed HTTPS URL and username `demo` with the password you chose. The manual procedure below is available for inspecting or troubleshooting individual steps.

If you already created an **Amazon Linux 2023 x86-64** instance and sign in as `ec2-user`, keep the instance. Use `bash scripts/deploy_aws.sh ec2-user@YOUR_EC2_HOST "$HOME/Downloads/YOUR_KEY.pem"` from your Mac. The installer selects the Amazon Linux packages and the x86 Node binary automatically. It adds 2 GiB of disk-backed swap if the VM has no swap. Check any CPU, disk and IP costs using the instance type you actually launched. The manual commands below target Ubuntu. [Docker on Amazon Linux](https://docs.aws.amazon.com/serverless-application-model/latest/developerguide/install-docker.html), [x86 DeepSeek runtime release](https://pypi.org/project/deepseek-harness-runtime-bin/0.3.0rc2/)

## 1. Create the EC2 instance in your browser

1. Sign in to AWS. If you're new to AWS and want the spending guardrail, select the **Free account plan** at sign-up. Check **Billing and Cost Management** for your plan and credits. The Free account plan ends after six months or when credits run out. The separate T4g offer covers qualifying compute hours. Storage, public IPv4 and other usage have separate pricing, and DeepSeek uses its own API balance. [AWS account plans](https://docs.aws.amazon.com/awsaccountbilling/latest/aboutv2/free-tier-plans.html), [EC2 free offer and regions](https://aws.amazon.com/ec2/faqs/), [IPv4 pricing](https://aws.amazon.com/vpc/pricing/)
2. Open **EC2 → Instances → Launch instances**. In the top-right region selector, choose **Asia Pacific (Singapore)**.
3. Name it `fdx-demo`. In **Application and OS Images**, choose the standard **Ubuntu Server 24.04 LTS** from Quick Start, architecture **64-bit (Arm)**. Choose **`t4g.small`**. This gives the app 2 GiB RAM and uses the architecture already tested for the Harness. This size is for a small demo. [EC2 launch wizard](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/ec2-launch-instance-wizard.html), [EC2 instance specifications](https://docs.aws.amazon.com/ec2/latest/instancetypes/gp.html)
4. Under **Key pair**, choose **Create new key pair**, name it `fdx-demo`, and download the `.pem` file. The commands below assume it's in `~/Downloads/fdx-demo.pem`. Keep this file private.
5. Under **Network settings**, choose a public subnet in the default VPC and enable **Auto-assign public IP**. Create a security group that allows **SSH, port 22, from My IP**. Leave HTTP, HTTPS and the FDX ports without inbound rules. ngrok opens an outgoing connection from the VM. [AWS SSH instructions](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/connect-to-linux-instance.html)
6. In **Configure storage**, use a **25 GiB gp3** root volume. Confirm the volume and public IP fit your credits or budget. Under **Advanced details**, set **Credit specification → Standard** if offered, to cap bursts at available CPU credits. Launch the instance. Wait until it is **Running** and status checks pass. Copy its **Public IPv4 address**. [Standard CPU credit mode](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/burstable-performance-instances-standard-mode.html)

## 2. Prepare the Mac terminal and connect over SSH

On your **Mac**, replace `PASTE_PUBLIC_IP_HERE` with the address from EC2. Keep this terminal open. The `FDX_HOST` and `FDX_KEY` variables are local to this terminal window.

```sh
FDX_HOST='PASTE_PUBLIC_IP_HERE'
FDX_KEY="$HOME/Downloads/fdx-demo.pem"
chmod 400 "$FDX_KEY"
ssh -i "$FDX_KEY" "ubuntu@$FDX_HOST"
```

Your terminal is now connected to **Ubuntu on AWS**. Confirm the architecture with `uname -m`. It should print `aarch64`. `exit` returns you to your Mac.

## 3. Install the server tools

On the **EC2 server**, install the tools used by the rest of the guide.

```sh
sudo apt-get update
sudo apt-get install -y ca-certificates curl git make nano pipx python3.12 \
  python3.12-venv rsync sqlite3 xz-utils
pipx install uv
```

Install the Node version pinned by FDX. The checksum below is for the official ARM64 download. [Node.js 24.18.0](https://nodejs.org/en/blog/release/v24.18.0), [uv installation](https://docs.astral.sh/uv/getting-started/installation/)

```sh
fdx_node_dir=$(mktemp -d)
(
  set -e
  cd "$fdx_node_dir"
  curl -fsSLO https://nodejs.org/dist/v24.18.0/node-v24.18.0-linux-arm64.tar.xz
  printf '%s\n' '58c9520501f6ae2b52d5b210444e24b9d0c029a58c5011b797bc1fe7105886f6  node-v24.18.0-linux-arm64.tar.xz' \
    | sha256sum -c -
  mkdir -p "$HOME/.local/opt/node"
  tar -xJf node-v24.18.0-linux-arm64.tar.xz -C "$HOME/.local/opt/node" --strip-components=1
)
export PATH="$HOME/.local/bin:$HOME/.local/opt/node/bin:$PATH"
npm install --global --prefix "$HOME/.local" pnpm@11.16.0
python3.12 --version
uv --version
node --version
pnpm --version
```

On this fresh **EC2 server**, install Docker Engine from Docker's Ubuntu repository. The Python worker uses the local Docker engine to start one isolated Harness container per AI session. Adding `ubuntu` to the `docker` group grants that Unix account administrative access through Docker. Keep SSH access limited to trusted administrators. [Docker Ubuntu installation](https://docs.docker.com/engine/install/ubuntu/#install-using-the-apt-repository), [Docker Linux permissions](https://docs.docker.com/engine/install/linux-postinstall/)

```sh
sudo install -m 0755 -d /etc/apt/keyrings
sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
sudo chmod a+r /etc/apt/keyrings/docker.asc
sudo tee /etc/apt/sources.list.d/docker.sources >/dev/null <<'EOF'
Types: deb
URIs: https://download.docker.com/linux/ubuntu
Suites: noble
Components: stable
Architectures: arm64
Signed-By: /etc/apt/keyrings/docker.asc
EOF
sudo apt-get update
sudo apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin
sudo systemctl enable --now docker
sudo usermod -aG docker ubuntu
exit
```

You are back on your **Mac**. Reconnect so Ubuntu applies the new group membership. Run the `export PATH` command again in the new SSH session. A successful `docker info` confirms that the `ubuntu` account can use Docker. [Docker group setup](https://docs.docker.com/engine/install/linux-postinstall/)

```sh
# On the Mac
ssh -i "$FDX_KEY" "ubuntu@$FDX_HOST"
```

```sh
# On EC2
export PATH="$HOME/.local/bin:$HOME/.local/opt/node/bin:$PATH"
docker info --format '{{.ServerVersion}} {{.Architecture}}'
free -h
```

The `t4g.small` has 2 GiB of RAM. If `free -h` shows no swap, add a 2 GiB swap file to give the initial build extra room. The file uses space on the existing root volume.

```sh
if [ ! -e /swapfile-fdx ]; then
  sudo fallocate -l 2G /swapfile-fdx &&
  sudo chmod 600 /swapfile-fdx &&
  sudo mkswap /swapfile-fdx &&
  sudo swapon /swapfile-fdx &&
  printf '%s\n' '/swapfile-fdx none swap sw 0 0' | sudo tee -a /etc/fstab >/dev/null
fi
swapon --show
exit
```

## 4. Copy one project directory to EC2

On your **Mac**, run this in the same terminal as Step 2. It sends the bundled code and skips local dependencies, credentials, logs and database. The server will install its own dependencies and seed its own synthetic data.

```sh
cd "$HOME/FPT Digital"
rsync -az -e "ssh -i $FDX_KEY" \
  --include='.env.example' --exclude='.env*' --exclude='.venv' \
  --exclude='.fdx' --exclude='.cache' --exclude='.next' --exclude='node_modules' \
  --exclude='artifacts' --exclude='__pycache__' \
  fdx-digital-worker/ "ubuntu@$FDX_HOST:~/fdx-digital-worker/"
ssh -i "$FDX_KEY" "ubuntu@$FDX_HOST"
```

Check on **EC2** that the bundle arrived.

```sh
cd ~/fdx-digital-worker
ls Makefile vendor/proterial/LICENSE
```

## 5. Set up ngrok and the demo password

In your **browser**, sign in to a free ngrok account. Copy your assigned **Dev Domain** from **Domains** and your **Authtoken** from the dashboard. The domain is the HTTPS URL viewers will receive. [ngrok agent quickstart](https://ngrok.com/docs/gateway/endpoints/agent-cli-quickstart), [Free dev domain and limits](https://ngrok.com/docs/pricing-limits/free-plan-limits)

On **EC2**, install ngrok. The apt source below limits the ngrok signing key to its own package repository.

```sh
sudo curl -fsSL https://ngrok-agent.s3.amazonaws.com/ngrok.asc -o /etc/apt/keyrings/ngrok.asc
sudo chmod a+r /etc/apt/keyrings/ngrok.asc
printf '%s\n' 'deb [signed-by=/etc/apt/keyrings/ngrok.asc] https://ngrok-agent.s3.amazonaws.com buster main' \
  | sudo tee /etc/apt/sources.list.d/ngrok.list >/dev/null
sudo apt-get update
sudo apt-get install -y ngrok
command -v ngrok
```

Enter your ngrok Authtoken at the hidden prompt. This token is for the tunnel agent. The demo password and DeepSeek API key are separate credentials.

```sh
read -rsp 'Paste ngrok Authtoken, then press Enter: ' FDX_NGROK_TOKEN
printf '\n'
ngrok config add-authtoken "$FDX_NGROK_TOKEN"
unset FDX_NGROK_TOKEN
ngrok config check
(umask 077; touch "$HOME/fdx-ngrok-policy.yml")
nano "$HOME/fdx-ngrok-policy.yml"
```

In nano, paste this YAML and replace `CHOOSE_A_LONG_UNIQUE_PASSWORD` with a unique demo password. Use **Ctrl+O**, **Enter**, then **Ctrl+X** to save and close. The `demo` login protects every page and API route that ngrok forwards. [ngrok Basic Auth policy](https://ngrok.com/docs/gateway/traffic-policy/actions/basic-auth)

```yaml
on_http_request:
  - actions:
      - type: basic-auth
        config:
          credentials:
            - "demo:CHOOSE_A_LONG_UNIQUE_PASSWORD"
```

## 6. Configure and verify DeepSeek on AWS

Still on **EC2**, open the application environment file.

```sh
cd ~/fdx-digital-worker
test -f .env || (umask 077; cp .env.example .env)
nano .env
```

Set these values, replacing the two placeholders. Use the same DeepSeek account and settings that passed the test locally. The `.env` stays on EC2. The `$0.10` limit applies to one AI session. With this sample configuration, `make dsh-live` has a combined FDX ceiling of `$0.20` for the two synthetic test cases. [DeepSeek Messages endpoint](https://api-docs.deepseek.com/guides/anthropic_api/), [DeepSeek pricing](https://api-docs.deepseek.com/quick_start/pricing/)

```dotenv
FDX_PUBLIC_ORIGIN=https://YOUR_ASSIGNED_NGROK_DOMAIN
FDX_SYNTHETIC=1
FDX_DSH_ENABLED=1
FDX_DSH_LIVE_OPT_IN=1
FDX_PROVIDER=deepseek
FDX_MODEL=deepseek-flash
FDX_APPROVED_PROVIDER_HOST=api.deepseek.com
DEEPSEEK_BASE_URL=https://api.deepseek.com/anthropic
DEEPSEEK_API_KEY=YOUR_EXISTING_DEEPSEEK_API_KEY
FDX_DSH_MAX_REQUESTS=6
FDX_DSH_MAX_SPEND_USD=0.10
FDX_DSH_INPUT_USD_PER_MILLION=0.30
FDX_DSH_OUTPUT_USD_PER_MILLION=1.20
```

Use the exact ngrok address, with `https://` and without a trailing slash. Keep the default three ports from `.env.example`. Save and then run these in order. The first builds can take several minutes on the small VM.

```sh
make setup && make fixtures && make seed && make build &&
make dsh-build && make dsh-check &&
make dsh-live
```

The expected last line is `PASS real FPT identity sessions and source receipts.` A `provider_http_402` result means the configured DeepSeek account needs API credit. [DeepSeek error codes](https://api-docs.deepseek.com/quick_start/error_codes/)

## 7. Run both services in the background

On **EC2**, create the two systemd units. These examples use `ubuntu` as the VM user and `/usr/bin/ngrok` from the apt installation. Use the path from `command -v ngrok` if yours differs. The first unit starts the web app, API, worker and local Harness gateway. The second exposes the web app through the password-protected ngrok URL. [systemd service settings](https://www.freedesktop.org/software/systemd/man/latest/systemd.service.html)

```sh
sudo tee /etc/systemd/system/fdx.service >/dev/null <<'EOF'
[Unit]
Description=FDX demo
After=network-online.target docker.service
Wants=network-online.target
Requires=docker.service

[Service]
User=ubuntu
WorkingDirectory=/home/ubuntu/fdx-digital-worker
Environment=PATH=/home/ubuntu/.local/bin:/home/ubuntu/.local/opt/node/bin:/usr/local/bin:/usr/bin:/bin
ExecStart=/home/ubuntu/fdx-digital-worker/.venv/bin/python /home/ubuntu/fdx-digital-worker/scripts/dev.py --production
Restart=on-failure
RestartSec=5

[Install]
WantedBy=multi-user.target
EOF

sudo tee /etc/systemd/system/fdx-ngrok.service >/dev/null <<'EOF'
[Unit]
Description=FDX password-protected HTTPS link
After=network-online.target fdx.service
Wants=network-online.target fdx.service

[Service]
User=ubuntu
ExecStart=/usr/bin/ngrok http 127.0.0.1:3210 --traffic-policy-file /home/ubuntu/fdx-ngrok-policy.yml --log stdout
Restart=on-failure
RestartSec=5

[Install]
WantedBy=multi-user.target
EOF

sudo systemctl daemon-reload
sudo systemctl enable --now fdx.service fdx-ngrok.service
sudo systemctl status fdx.service fdx-ngrok.service --no-pager
curl -fsS http://127.0.0.1:3210/api/capabilities
```

Both units should show `active (running)`. The readiness response should show the database ready and DeepSeek `configured` or `verified`. If you edit `.env` later, restart the FDX service with `sudo systemctl restart fdx.service`.

## 8. Check the link from a browser and share it

1. Open your assigned HTTPS URL in a private browser window or on your phone using mobile data. If you see ngrok's free-plan interstitial, click **Visit Site**. At the password prompt, enter username `demo` and the password from Step 5. [ngrok browser interstitial](https://ngrok.com/docs/faq/browser-warning)
2. Open **Trợ giúp**, select **Quang Minh**, and check **Giá mua nội bộ**. A blank chart or a blocked session usually means the public URL and `FDX_PUBLIC_ORIGIN` differ.
3. Search `I131` under **Định danh sản phẩm** and click **Đề xuất bằng AI**. Open the evidence from both tools. This is your live DeepSeek check through the public URL. Then try the quote workflow under **Hồ sơ mua sắm bổ trợ** as **Minh Anh**.
4. Close the SSH window and reopen the website. When the same link still loads, AWS is hosting the demo independently of your Mac. Share the URL and the demo login with your invited viewers. They share the synthetic database and can trigger paid DeepSeek runs with the demo login.

## Quick troubleshooting

| Symptom | What to check |
| --- | --- |
| SSH times out | Check the current public IPv4, the inbound rule for your current IP, and the instance status. |
| SSH says `Permission denied (publickey)` | Use login `ubuntu` and the `.pem` file selected when launching this instance. |
| `make dsh-build` cannot access Docker | Reconnect after adding `ubuntu` to the `docker` group and run `docker info`. |
| Build exits with `Killed` or code 137 | Check `free -h`, `swapon --show`, and `df -h /`. Build one step at a time. |
| ngrok shows a gateway error | On EC2, check whether the local FDX web service responds on port 3210. |
| Website opens but creating a demo session fails | Use the exact HTTPS host from the link in `.env`, then restart `fdx.service`. |
| AI button is disabled | Check **Trạng thái hệ thống** for missing settings and confirm the service was restarted after editing `.env`. |

If the app and Docker builds finished and the installer stopped on an invalid DeepSeek key, edit `DEEPSEEK_API_KEY` in `~/fdx-digital-worker/.env` on EC2. Then run `bash ~/fdx-digital-worker/scripts/deploy_aws.sh --finish-vm` to retry the test and start the website using the existing builds. Keep the API key in the `.env` file.

These commands show recent startup and tunnel errors on EC2.

```sh
sudo journalctl -u fdx.service -n 60 --no-pager
sudo journalctl -u fdx-ngrok.service -n 60 --no-pager
```

Back up the SQLite data before your AWS Free account plan ends. From `~/fdx-digital-worker` on EC2, run `sqlite3 .fdx/fdx.sqlite3 ".backup '$HOME/fdx-demo-backup.sqlite3'"` and download the backup over SSH. [AWS Free account plan expiration](https://docs.aws.amazon.com/awsaccountbilling/latest/aboutv2/free-tier-plans.html)
