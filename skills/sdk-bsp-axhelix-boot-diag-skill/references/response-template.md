# 启动诊断输出模板

```text
结论等级：已确认 / 高可信待验证 / 信息不足
故障阶段：ROM/BL1-SPL / SPL-DDR / PCIe-Boot / 存储加载 / ATF-BL31 / OP-TEE-BL32 / U-Boot-BL33 / Linux / Userspace / 未知
结论：<一句话，不超过当前证据范围>
依据：
- 日志：<原文片段及顺序>
- 代码：<文件:行号或函数>
- 环境：<工程目录(build/projects/AX8860_*)/AXHELIX型号/启动介质/关键宏开关/镜像版本>
机制：<仅解释被依据支持的因果关系>
客户可验证：
1. <低风险、一次只改一个变量的检查>
2. <预期结果及其含义>
边界：<何种结果会推翻当前判断>
下一步：<缺失证据或升级交接项>
```

## 常见日志的最小响应

| 现象 | 可直接回答的范围 | 仍需补充 |
|---|---|---|
| `init_sequence_f[%d] ret fail` | SPL 早期板级初始化（对应下标模块）返回失败并触发 WDT 等待 | 具体下标 `i`、芯片型号、`project.mak`、前后日志 |
| `ddr init fail` / `FIRMWARE EXCUTE FAILED!` | SPL 已进入 LPDDR5 初始化/training 失败路径 | `DDR_FREQ`、board ID、training 前后完整日志；转 `sdk-bsp-ddr-diag-skill` |
| `PCIe: wait boot_flag timeout` / `pcie_boot_post_ddr failed` | PCIe Boot 阶段未收到 Host RC `boot_flag` 或 boot plan 异常 | 工程是否 `build/projects/AX8860_card`/`pcie_nor`、Host RC 日志、IRAM `pcie_boot_info` 状态 |
| `flash:<name> init failed` | 指定存储 loader 初始化返回失败 | 介质类型、`TOP_CHIPMODE_GLB_SW`、供电/时钟、对照板卡/镜像 |
| `<image> image load failed` / `verification failed` | 指定镜像读取、头校验、解压或签名校验失败 | 失败前一行具体报错、镜像哈希、分区布局、是否混刷或启用安全启动 |
| `Loop slot%d to limit 255` / `WDT disabled, halt` | OTA A/B 选槽与 ROM 槽位连续 255 次不一致触发停机保护 | `romcode_slot`、`boot_slot`、切槽前升级轨迹、`misc` 分区读取结果 |
| `anti-rollback: bad iram ...` / `version too old` | IRAM transport ABI 不匹配或镜像/rootfs 版本低于 eFuse/metadata 阈值 | 各阶段镜像是否同套编译、`SUPPORT_ANTIROLLBACK`、eFuse 与各阶段版本号 |
| `dm-verity: rootfs verification failed` | U-Boot 对 eMMC rootfs ext4/verity 签名或分区匹配校验未通过 | 返回错误码、GPT/`blkdevparts` 参数、rootfs 与 U-Boot DTB 公钥是否成套 |
| `spinand_check_ecc_status: status = 0x30` | 已进入 Linux SPI NAND ECC 错误路径，但 `0x30` 含义依赖器件驱动 | NAND 料号、对应驱动 `eccinfo.get_status`、异常块 OOB 与 A/B 对照 |
| 无任何 BL1 输出 | 不能直接判定未执行或芯片损坏 | 波特率(`115200`/`2000000`)、`AX_BOOT_OPTIMIZATION_SUPPORT`、`SUPPORT_SECURE_DEBUG`、启动模式脚位与上电波形 |
