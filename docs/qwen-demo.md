# Enable Qwen in the FPT demo

The **Định danh sản phẩm** screen offers DeepSeek and Qwen4-35B-A3B. Each run uses the selected model through the same Harness, checks its answer against product evidence, and records which model was used. DeepSeek is the initial selection when both models are available. Qwen becomes selectable when the server has its Alibaba Model Studio key and budget settings.

## 1. Get an Alibaba Model Studio key

1. Register on the Alibaba Cloud international site. Use your actual country or region for the account. Complete account verification and add a payment method when Alibaba asks. [Account registration guide](https://www.alibabacloud.com/help/en/dws/user-guide/how-to-register-an-alibaba-cloud-international-account)
2. Open Model Studio, choose **Singapore**, and activate the service if prompted. In the default workspace, select **API Key → Create API Key** and copy the pay-as-you-go key, whose prefix is `sk-`. [Singapore API Key page](https://modelstudio.console.alibabacloud.com/ap-southeast-1/settings/api-key), [Model Studio key instructions](https://www.alibabacloud.com/help/en/model-studio/get-api-key)
3. If the console offers model-specific permissions, allow **qwen4-35b-a3b**. To stop hosted inference when your free tokens run out, enable **Free Quota Only** for this model in Model Studio. [Free quota settings](https://www.alibabacloud.com/help/en/model-studio/new-free-quota)

## 2. Configure the existing server

SSH into the EC2 instance as usual. On EC2, run:

```sh
cd ~/fdx-digital-worker
nano .env
```

Set `QWEN_API_KEY` to your key. If the other lines below already appear in your file, edit them in place. Leave the existing DeepSeek settings in place.

```dotenv
FDX_QWEN_ENABLED=1
FDX_QWEN_MODEL=qwen4-35b-a3b
QWEN_BASE_URL=https://dashscope-intl.aliyuncs.com/apps/anthropic
QWEN_API_KEY=PASTE_YOUR_KEY_HERE
FDX_QWEN_MAX_SPEND_USD=0.10
FDX_QWEN_INPUT_USD_PER_MILLION=0.06
FDX_QWEN_OUTPUT_USD_PER_MILLION=0.36
```

The URL is Alibaba's Singapore Messages endpoint for the default workspace. For a Singapore workspace with its own endpoint, use the workspace's **Anthropic-compatible** URL ending in `/apps/anthropic`. The example rates are for Singapore realtime Qwen4-35B-A3B. The spend setting is an FDX per-run guardrail based on configured rates. Alibaba applies the free quota and bills the account based on its own metered usage. [Singapore endpoints](https://www.alibabacloud.com/help/en/model-studio/singapore-regional-access-information), [Model pricing](https://www.alibabacloud.com/help/en/model-studio/model-pricing)

Save with **Ctrl+O**, press **Enter**, then exit with **Ctrl+X**.

## 3. Test and demo

While still on EC2, run:

```sh
make qwen-live
```

This sends two synthetic product cases to Qwen. With the example configuration, their combined FDX spend ceiling is **$0.20**. Wait for both cases to pass, then apply the new settings:

```sh
sudo systemctl restart fdx
```

Open the existing demo URL and sign in as an analyst. In **Định danh sản phẩm**, open **I131**, choose **Qwen · qwen4-35b-a3b** under **Mô hình AI**, and click **Đề xuất bằng AI**. Run the same record with **DeepSeek** to compare the cited evidence. **I-CONFLICT** shows how the app handles a conflicting product specification. FDX still requires the applicable review before accepting a proposed match.

## If the live check reports `provider_http_400`

An Alibaba response of `AccessDenied.Unpurchased` was observed for this status. Open Model Studio with the primary Alibaba Cloud account, choose **Singapore**, and complete activation if prompted. Use **Try Now** on the Qwen4-35B-A3B page to check model access. If the console works, confirm that the server is using a pay-as-you-go key from the same Singapore workspace. [Alibaba error codes](https://www.alibabacloud.com/help/en/model-studio/error-code), [Singapore Model Studio](https://modelstudio.console.alibabacloud.com/ap-southeast-1)
