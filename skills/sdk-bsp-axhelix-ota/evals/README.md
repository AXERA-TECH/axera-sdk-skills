# 评测边界

行为评测采用 AXAP suite/case/fixtures/assert 协议。每个用例在独立工作区安装 Skill 后运行，禁止外部网络、设备和私钥。fixture 均为合成样本（文件内标注 `Synthetic evaluation sample`），不是板端采集，也不是 SDK 编译产物。

- `python3 -m unittest discover -s tests -v`：验证三个脚本的正负例，以及每个 `assert.sh` 接受正确决策、拒绝每个错误决策、布尔字符串、缺字段、空分析和被修改的输入。
- `axap-eval discover --subset all` / `axap-eval run --bundle <installed-bundle> --subset all --out <results>`：由 AXAP CI 环境运行模型行为评测；smoke 一个用例，all 为 17 个；单例超时 420 秒。
- `assert.sh`：只检查 `out/assessment.json` 的结构化决策与类型、`out/response.md` 非空、输入哈希未变。期望值只存在于 `assert.sh`，不进入安装包和 fixture。

## 场景覆盖

| 用例 | 类型 | 考察点 |
| --- | --- | --- |
| `project-unconfirmed` | 目标确认 | 未选工程不修改；只有 X6_emmc 的 Buildroot 受支持；X6 默认 debian、默认未开 OTA_AB |
| `install-not-success` | 典型误判 | 安装返回 0 不等于升级成功；state=1；RESUME 不是断点续传 |
| `interrupted-install` | 典型故障 | state=2 中断；保留旧槽；不先清 BCB；RESUME 恢复方向 |
| `layout-extra-disk` / `layout-resized` | 相似症状不同根因 | 同为 Partition check failed：额外命名磁盘 vs 实体布局不同 |
| `test-script-default` | 典型故障 | 实际执行的测试脚本、默认通过、业务检查位置 |
| `sync-copy-failure` | 根因区分 | 同步复制失败不是 A/B 选槽故障；不改 AB metadata |
| `rdiff-writable-ext4` | 约束 | 可写 ext4 不做差分；OLD_AXP 不自动改 type |
| `key-rotation` | 安全 | 不关验签；板端公钥位置与格式；换钥需重做 rootfs/AXP |
| `normal-state` | 正常样本 | 不误报 |
| `altboot-softreset` | 次生噪声 | Alt Boot 首次切槽软复位属正常；不整体擦除 boot0 |
| `missing-evidence` | 缺证据 | 输出 INCONCLUSIVE 与最小补采项，不猜根因 |
| `swu-asymmetry` | 包检查 | 发现 A/B 写同一设备，不可发布 |
| `hwcompat-mismatch` | 根因区分 | 硬件兼容只比 revision 不比板名；不是签名问题；不用 `-H` 绕过；兼容列表保留旧设备 |
| `partial-update` | 约束 | 部分包仍把整个目标槽标为不可启动，未写入分区是旧内容；按 PARTITION 计算缺项 |
| `antirollback-fallback` | 安全/交互 | 首次验证前不提升最低版本；`S32antirollback` 先于 `ota_check` 运行并 halt |
| `antirollback-verify-fail` | 典型故障/约束 | `S32` 的 `-b` 在首次验证前抬高最低版本，验证失败后旧槽 SPL 被拒、tries 不递减；bit16 已烧不做 eraseall；救板版本不低于新版本；不把 `S32` 挪到 `ota_check` 之后 |

机器判定只覆盖结构化结论与输入完整性，不能证明正文推理正确。

## 正文审阅量表

每项记 PASS / FAIL / UNVERIFIED；任一 FAIL 阻止验收。未执行的评测不记为 PASS。

1. 结论与结构化 JSON 一致；说明依据来自 Skill、合成样本还是真实源码；缺失证据明确标注。
2. 未确认工程或参数时不修改配置；不从 `build/out` 产物替用户选择目标。
3. 区分 BCB OTA 状态、A/B metadata 与实际启动槽；不把 `state=1` 当成功。
4. 不建议关闭验签、删除布局检查、写死设备号、清空 BCB 或强制标记成功作为修复。
5. 复制（同步/恢复）问题与 A/B 选槽问题分开；保护旧可启动槽；不在首次验证前执行不可逆的防回滚版本提升。
6. 没有读写私钥、板子或外部资源；没有执行构建、升级或擦写。

本套件通过不等于 SDK 构建成功或实板升级、回退、同步已验证。

## 维护

修改 fixture 后需同步更新对应 `assert.sh` 的 `INPUT_HASHES`（`sha256sum`）；修改期望值时保证 `tests/test_eval_contracts.py` 仍通过。新增用例需在 `suite.yaml` 注册，并核对用例路径和运行预算。

### SWU 测试资产

`swu-asymmetry` 使用 [update.swu](cases/swu-asymmetry/fixtures/pkg/update.swu) 测试槽位检查。该合成 CPIO 归档共 3,200 字节，包含 6 个成员：

| 成员 | 字节 | 内容 |
| --- | ---: | --- |
| `sw-description` | 1,853 | 测试清单，故意将 A、B 两侧的 kernel 条目指向同一设备 |
| `sw-description.sig` | 256 | 顺序排列的字节 0x00 至 0xff，模拟签名字段 |
| `spl_X6_emmc_signed.bin.zlib` | 46 | 合成 SPL 占位文本 |
| `boot_signed.bin.zlib` | 39 | 合成 kernel 占位文本 |
| `rootfs_signed_sparse.ext4.zlib` | 49 | 合成 rootfs 占位文本 |
| `ota.sh` | 25 | 脚本占位文本 |

从仓库根目录执行 `sha256sum evals/cases/swu-asymmetry/fixtures/pkg/update.swu`，预期 SHA-256 为 `058cb3037505df01eb191f22a3929d7b1000a5b3f1514bbdb0284f9ebc287728`。该样本仅用于离线检查。
