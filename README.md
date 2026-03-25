# gfwlist2clash

将 gfwlist 拉取、解码并转换为 Clash 规则的 Python 脚本，支持两种模式：

- **模式 1**：拉取 Clash 配置并替换其中 `rules` 段
- **模式 2**：仅输出 gfwlist 转换后的规则文件（`payload` 格式）

## 功能特性

- 自动拉取远程 gfwlist（支持 base64 内容自动解码）
- 将 gfwlist 规则转换为 Clash 可用 `DOMAIN-SUFFIX` 规则
- 支持 `@@` 白名单规则（在模式 1 中转换为 `DIRECT`）
- 支持输出文件名中的 `{date}` 占位符（自动展开为 `YYYYMMDD`）

## 环境要求

- Python 3.8+
- 无第三方依赖（仅使用标准库）

## 文件结构

```text
.
├── gfwlist2clash.py
└── README.md
```

## 使用方式

### 参数说明

```bash
python gfwlist2clash.py -h
```

主要参数：

- `-gfwlist`：gfwlist URL（必填）
- `-crash` / `--clash`：Clash 配置 URL（仅模式 1 需要）
- `-o`：输出文件路径（必填，支持 `{date}`）

---

### 模式 1：替换 Clash 配置中的 rules

执行命令：

```bash
python gfwlist2clash.py \
  -gfwlist https://raw.githubusercontent.com/gfwlist/gfwlist/master/gfwlist.txt \
  -crash https://s1.trojanflare.one/clashx/xxx-xxx \
  -o shadowsocks_{date}.yaml
```

效果：

1. 拉取 Clash 配置
2. 拉取并解码 gfwlist
3. 转换为 Clash 规则
4. 替换 Clash 配置中的 `rules:` 段并输出到 `shadowsocks_YYYYMMDD.yaml`

---

### 模式 2：只输出规则文件

执行命令：

```bash
python gfwlist2clash.py \
  -gfwlist https://raw.githubusercontent.com/gfwlist/gfwlist/master/gfwlist.txt \
  -o shadowsocks_rules_{date}.yaml
```

效果：

1. 拉取并解码 gfwlist
2. 转换为 Clash 规则
3. 输出 `payload` 结构 YAML 到 `shadowsocks_rules_YYYYMMDD.yaml`

输出示例（模式 2）：

```yaml
payload:
  - DOMAIN-SUFFIX,example.com
  - DOMAIN-SUFFIX,example.org
```

## 注意事项

- 模式 1 要求远程 Clash 配置中存在顶层 `rules:` 字段，否则会报错。
- `-crash` 参数名与常见单词 `clash` 不同，这是为了兼容当前脚本设计；也可使用别名 `--clash`。
- 规则转换以域名匹配为主，复杂正则/路径级规则不会一一等价还原。

## 快速验证

```bash
# 查看帮助
python gfwlist2clash.py -h

# 语法检查
python -m py_compile gfwlist2clash.py
```

---

如果你准备上传到 GitHub，建议再补充：

- `LICENSE`
- `.gitignore`
- （可选）示例输出文件或截图
