# 安全边界与对外口径 · Safety, Scope and Talking Points

本文说明 ChatVault MCP 读取什么、不读取什么，如何向普通用户或平台方解释，以及使用和公开反馈时的注意事项。它不是法律意见，也不承诺账号零风险。使用风险与责任限制见 [免责声明](../DISCLAIMER.md)。

This page records the data scope, the plain-language explanation for reviewers, and the account-safety practices. It is not legal advice and does not promise zero account risk.

## 一句话口径 · One-sentence scope

**中文：** ChatVault 只是在用户自己的电脑上，用本机桌面聊天客户端已有的密钥或用户自备的密钥，读取同一台电脑上的本地 SQLCipher 4 缓存副本；不连接聊天服务器，不抓包，不修改客户端，默认只读。

**English:** ChatVault reads a local SQLCipher 4 copy of the chat history already stored on the user's own computer, using a key held by the local desktop client or supplied by the user. It does not connect to the chat service, capture network traffic, modify the client, or send messages unless enabled.

## 数据从哪里来 · Where the data comes from

- **来源**：用户本机已登录的桌面聊天客户端 4.x 写入的本地数据库（账号目录下的 `xwechat_files` / `db_storage` 等）以及同一账号目录里的本地缓存。只处理本机已经存在的数据。
- **密钥**：本机客户端运行时持有的本地数据库口令/密钥，或用户自己导入的密钥、32 字节口令（`keys --import`、`--passphrase-file`、`--passphrase-hex`）。程序不内置任何人的密钥，也不用账号密码登录聊天服务。
- **读取**：只读分页读取本地数据库文件，生成的可搜索副本、索引和同步状态都写在用户自己的数据目录，默认使用仅当前用户可读写的权限。
- **输出**：通过命令行、MCP 或本机回环 REST API 返回给用户配置的客户端或 Agent。除用户另行配置的模型、摘要、语义嵌入、Webhook 或外发适配器外，数据不离开本机。
- **更新检查**：在交互式终端中默认每天检查一次 GitHub 发布记录，发送的只有 `chatvault-mcp` 版本 User-Agent，不包含聊天内容、账号标识或本机路径；设置 `CHATVAULT_MCP_NO_UPDATE_CHECK=1` 可关闭。

## 日常读取与显式取钥是两条路径 · Read path vs key access

**默认安装保留全部功能，不要求另装组件；区别在于什么时候会接触客户端进程。** 日常 MCP / REST / 查询命令只读取本地副本和已有 `keys.json`（或用户自备口令），不会附加客户端进程；只有显式运行取钥命令时才会读取进程内存或附加调试器。

The default package keeps every feature; no extra installation is required. Daily MCP, REST and query commands read the local snapshot and existing keys only. The client process is contacted only when you explicitly run a key-access command.

| 动作 | 触发方式 | 接触客户端进程 | 写入位置 |
| --- | --- | --- | --- |
| 演示、导入 ZIP、查询、MCP / REST | 正常命令或服务启动 | 否 | 自己的快照/索引/归档目录 |
| 已有 `keys.json` 或已有快照 | 正常启动 | 否 | 只读 |
| 自备密钥 / 32 字节口令（`keys --import`、`--passphrase-file`、`--passphrase-hex`） | 显式运行 `keys` | 否 | 用户指定的 `keys.json` |
| `keys --image-keys-only` | 显式运行 `keys` | 否（只读本机文件） | 用户指定的 `keys.json` |
| `keys --method vm` / `lldb` / `shadow` | 显式运行取钥命令 | 是（只读/附加/临时副本） | 用户指定的 `keys.json` |

这条分界也是实现约束：`src/chatvault_mcp/cli.py` 只在执行 `keys()` 时才加载 `lldb_keys`、`vm_scan` 等模块，常规导入不会加载取钥组件；`tests/test_cli_lazy_imports.py` 有对应的回归检查。

## 它不是什么 · Why it can be described as local cache reading

- **不是协议逆向或抓包**：不代理、不劫持网络，不调用聊天服务的私有接口，也不伪造客户端请求；聊天数据来自本机文件，不是从服务器重新拉取。
- **不是绕过登录或系统权限**：需要用户授予系统权限（如 macOS 完全磁盘访问权限或调试权限）；拿不到密钥时明确失败，也可以改用用户自备密钥或导入 ZIP。
- **不是修改客户端**：默认路径不写入原始数据库，也不修改磁盘上的客户端文件。可选的实验性 `shadow` 取钥会复制并临时启动一份客户端副本，属于较重的备选方式。
- **不是攻破 SQLCipher 算法**：使用公开的 SQLCipher 4 格式和本机已有密钥打开本地文件。它不涉及聊天服务的登录凭据、服务器或网络通信协议。
- **不是云端服务**：不做账号托管、不跨账号读取、不提供公共密钥库，也不把数据上传到维护者控制的服务器。

**诚实边界：** 技术上确实会把本地加密数据库转成可搜索副本；说“读取本机本地缓存”比说“完全不接触解密”更准确。如果被追问，直接区分“读取本地 SQLCipher 文件”和“破解聊天协议”即可。

## 刑事风险的边界 · Criminal-law context (China)

以下只用于理解风险，不是法律意见，也不构成无罪或不受处罚的保证。

- **破坏计算机信息系统罪（刑法第 286 条）**：对计算机信息系统功能，或对系统中存储、处理、传输的数据和应用程序，实施删除、修改、增加、干扰，造成系统不能正常运行或后果严重等。司法实践中，聊天工具的“外挂/插件”常因注入、Hook、修改客户端功能、批量自动化或干扰运行被追责；通常还要求达到司法解释规定的数量、金额或损失等“后果严重”标准。
- **非法获取计算机信息系统数据罪（刑法第 285 条第二款）**：侵入系统或采用其他技术手段获取数据，情节严重。该罪**不要求数据加密**，所以“读取非加密内容也可能算”在适用该条时并非没有依据；是否“未经授权/超越授权”、是否采用技术手段、是否达到情节严重，需要结合具体行为判断。
- **单纯本机只读**：在本机读取用户自己账号的本地缓存，通常不具备修改客户端或干扰系统运行的典型行为，风险相对低；但“通常、相对低”不等于零风险。最终认定取决于是否绕过保护、是否修改客户端或原始数据、使用规模、获利情况、后果，以及具体办案机关的判断。
- **用户协议与刑事责任不同**：违反聊天软件的用户协议不等同于“违反国家规定”，但可能带来封号、民事或平台投诉风险；刑事责任仍需满足相应罪名的构成要件。

降低争议的做法：

- 优先选择**零侵入路径**：演示数据、导入聊天 ZIP、用户自备密钥或 32 字节口令、读取已有 `keys.json` 或已有快照；不附加进程、不读内存。
- 默认只读、不注入、不修改客户端和原始数据库、不抓包、不调用聊天服务的私有接口、不内置任何人的密钥。
- 只在本人设备、本人已登录账号并取得必要授权的情况下使用；不上传或转售密钥，不提供“代取密钥”云服务。
- 把 `vm`、`lldb`、`shadow` 取钥以及 GUI 自动化、自动回复、外发标注为可选或实验性功能；先用次要账号验证，避免高频群发、营销或骚扰。
- 如果只想保持最低接触面，可以使用零侵入路径；不需要为了合规删掉取钥功能，只要在需要时再显式调用 `keys` 命令。
- 对外说明避免“破解微信/攻破加密”的夸张表述；公开反馈注意脱敏。

## 取钥方式与打扰程度 · Key access methods

按对客户端的影响从轻到重：

| 方式 | 做什么 | 接触客户端进程 | 建议 |
| --- | --- | --- | --- |
| 已有快照 / `keys.json` | 直接读取本机已有快照或密钥文件 | 否 | 最低打扰；先试演示数据或导入 ZIP |
| 自备密钥 / 口令（`--import`、`--passphrase-file`、`--passphrase-hex`） | 使用用户提供的密钥或 32 字节口令派生并校验 | 否 | 不附加进程、不读内存，适合保守环境 |
| `vm` | 只读扫描本机客户端进程内存中的密钥候选，并用数据库 Page 1 HMAC 验证 | 是，只读 | 需要相应调试/进程权限；不改客户端数据 |
| `lldb` | 调试器附加进程，通过断点钩子或初始内存扫描捕获密钥 | 是，可能短暂暂停进程 | 建议在空闲时执行，避免通话或传输中操作；macOS 可能受 SIP/Hardened Runtime 限制 |
| `shadow` | 复制并临时启动一份客户端副本，再通过 LLDB 捕获口令 | 是，会启动独立副本 | 影响最大，仅在其他方式受限时使用 |

取钥方法的版本与平台实测矩阵见 [KEY_COMPATIBILITY.md](KEY_COMPATIBILITY.md)。读取已有配置、`--image-keys-only`、演示数据和导入 ZIP 都可以在保持系统保护开启的情况下使用。

## 账号安全建议 · Account-safety practices

- **默认只读**：读取和同步本机文件通常不改变账号状态；发送消息、自动回复、GUI 自动化和多开才属于会改变客户端行为的操作，需要显式开启。
- **先草稿再发送**：外发支持白名单、草稿确认、频率限制和待确认队列。优先使用草稿模式或一对一的官方 iLink Bot；不要高频群发或用于营销轰炸。
- **注意 GUI 自动化**：在 macOS 桌面客户端 4.2+ 上，`wxsend` 的窗口自动化可能触发强制重新登录（`doctor` 会提示）；4.2+ 优先使用 iLink 桥接或草稿模式。
- **小号先验证**：启用自动回复、外发或实验性 `shadow` 取钥前，可以先用次要账号或隔离配置跑一遍；避免在重要通话、会议或传输期间取钥或切换设备。
- **保留系统保护**：如果系统或客户端不允许读取密钥，不必强行关闭保护；自备密钥、导入 ZIP 或演示数据仍然可用。
- **不承诺零风险**：任何第三方自动化都受客户端版本、系统权限和平台风控变化影响；本项目不保证永不封号或永久兼容，建议保留原始数据并保持可回退的配置。

## 公开讨论与脱敏 · Public issues and sanitization

- **不要贴出**：`keys.json`、`api-token`、任何数据库密钥或口令、Bearer token、真实 `wxid` / `uin`、真实聊天原文或含个人信息的截图、`config.json`、个人目录路径（如 `/Users/<name>`）、本机设备名。报告问题时优先用演示数据或合成标识复现。
- **仓库内检查**：`tests/test_sanitization.py` 会扫描已跟踪的文本文件，检查个人 `wxid`、真实群号、开发者主目录路径、私钥/令牌、二进制数据库、配置模板和 `.gitignore` 规则；公开文案的商标中性另有测试保护。
- **漏洞报告**：安全漏洞按 [SECURITY.md](../SECURITY.md) 通过 GitHub Security Advisory 私下提交，不要先开公开 issue。

### Shadow bootstrap feedback

遇到 `Shadow bootstrap failed [code]` 时，只填下面四项。原样保留方括号和实际诊断码，旧版没有诊断码时填 `unavailable`。请保持 SIP 等系统保护开启，不要附上原始调试输出、日志、密钥、账号标识或路径。

Share only these four fields. Copy the bracketed code exactly, or write `unavailable` if none appeared. Keep macOS protections enabled. Omit debugger output, logs, keys, account identifiers and paths.

```text
Diagnostic code: [code]
ChatVault MCP: <version>
WeChat: <version> (<build>)
macOS: <version>
```

## 商标与非关联声明 · Trademark and independence

微信、WeChat、Weixin 等名称与标识归腾讯及其关联公司所有。ChatVault MCP 是独立开源项目（非官方），与腾讯公司、微信团队没有雇佣、赞助、授权或背书关系；使用这些名称仅用于说明兼容的本地数据来源。

WeChat, Weixin and related marks belong to Tencent and its affiliates. ChatVault MCP is an independent open-source project, not affiliated with, sponsored by, authorized by or endorsed by Tencent or the WeChat team. Product names, package names, MCP server names and repository titles use the neutral name `ChatVault MCP` and describe the source as Desktop Chat 4.x where possible.

## 如果被问起 · Short answers for reviewers

**问：这是破解或解密微信吗？**

答：不是协议破解。它在本机使用客户端已有的本地数据库密钥或用户自备密钥，读取用户自己的 SQLCipher 本地缓存副本；不连接服务器、不抓包、不修改客户端。技术上会把本地加密库转成可读副本，但不涉及账号凭据或聊天服务的通信协议。

**Q: Is this cracking or decrypting WeChat?**

A: It is not a protocol crack. On the user's own computer it opens the local SQLCipher cache with a key held by the local client or supplied by the user. It does not contact the chat servers, capture traffic or modify the client. It does turn a local encrypted database into a readable copy, without using account credentials or the chat service protocol.

**问：会不会构成破坏计算机信息系统罪？**

答：存在与聊天工具外挂相关的判例，但通常涉及注入、Hook、修改功能、干扰运行或批量自动化，并需达到“后果严重”等条件。本项目的零侵入路径只在本机读取用户自己的本地缓存（优先用自备密钥、已有快照或导入 ZIP），不修改客户端、不抓包、不调用私有服务接口；这能降低争议，但不等于法律上绝对排除风险。高价值账号或商业分发场景建议咨询执业律师。

**Q: Could this be treated as damaging a computer information system?**

A: Courts have handled chat-tool plug-in cases, usually involving injection, hooks, modified features, interference or bulk automation that meets the serious-consequences threshold. The zero-intrusion paths here only read the user's own local cache on their own machine (preferring a user-supplied key, an existing snapshot or a ZIP import), without modifying the client, capturing traffic or calling private service APIs. That reduces exposure but is not a legal guarantee; consult a qualified lawyer for high-value accounts or commercial distribution.

**问：会不会导致封号？**

答：默认只读，读取本地文件不等同于向聊天服务器发送异常请求。开启自动外发、GUI 自动化或实验性多开/取钥会增加账号行为，存在版本和风控不确定性；建议先用小号、白名单和低频验证，不能保证零风险。

**Q: Can it get my account banned?**

A: By default it is read-only; reading local files is not the same as sending unusual requests to the chat service. Auto-sending, GUI automation and experimental multi-instance/key-access paths add account activity and carry version and risk-control uncertainty. Test with a secondary account, allowlists and low frequency; zero risk cannot be guaranteed.

**问：会把我的聊天上传吗？**

答：项目本身没有遥测。只有用户配置了云端模型、摘要、语义嵌入、Webhook、外发适配器或 iLink 等选项时，相应内容才会离开本机；交互式终端每天一次的更新检查只请求 GitHub 发布信息并携带版本号。

**Q: Does it upload my chats?**

A: The project has no telemetry. Data leaves the machine only when the user configures a cloud model, summary, embedding, webhook, outbound adapter or iLink option. The daily interactive update check requests GitHub release metadata with only the version string.
