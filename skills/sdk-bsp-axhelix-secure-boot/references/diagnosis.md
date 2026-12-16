# 日志诊断与验证

## 信任边界

| 校验者 | 对象与依据 |
| --- | --- |
| BootROM | 早期 SPL/Download FDL1 属于硬件根信任边界；当前 AXHELIX SDK 不含可直接证明所有 ROM 行为的源码，需对应芯片 BootROM 规格与板测确认算法、trace 和强制策略 |
| BL1 SPL | `spl/spl_main.c` 列出 ATF、可选 OP-TEE、U-Boot；`core/boot/boot.c` 负责头、公钥、解密、SHA/RSA以及失败返回 |
| FDL1 | `core/fdl/fdl_engine.c` 对接收镜像校验；`pfile->secure_en=is_secure_enable()`，校验分支不因 SW 头位自动开启。未烧 eFuse 的软件测试不能证明 Download 强制验签 |
| U-Boot | `cmd/axera/boot/axera_boot.c` 对 Kernel 和 DTB 调用 `axera_secboot_image_check()`，header 公钥校验与 `secure_verify()` |
| Linux/rootfs | 两个工程的 EXT4 rootfs 不因启动镜像签名就自动受保护；`X6_emmc` + buildroot 的 dm-verity 按实际映射与破坏数据块测试验收 |

本技能核对 eMMC 启动路径；启用直启或启动优化选项时，须重新跟踪实际调用链。

## 先收集证据

板型/芯片版本、`PROJECT`、eMMC Boot/UDA/GPT 布局、`ROOTFS_FLAVOR`、完整从复位开始的日志、当前 slot、每个子仓库版本与本地修改、有效 `.config`、最终包映射与文件 SHA256，以及已获授权的 eFuse 控制状态和公开 PKH。保留最早失败点，避免只截最后的重启或超时。不采集密钥区全量 dump。

普通头检查：

```bash
python3 <SKILL_ROOT>/scripts/inspect_image.py <image>
sha256sum <image>
```

脚本只读，并显示 payload 范围、位数、SW/cipher位及头公钥hash是否一致。通过不证明签名有效、设备接受该PKH、全部payload已读取或硬件已强制。加密头仍保留公钥，所以公钥hash可检查，但该脚本不做解密。

## 公钥检查与 payload 验签分别定位

若硬件已经绑定 PKH，仍接受其他密钥的签名镜像，先检查 U-Boot `secureboot.c` 的 `SECURE_BOOT_TEST` 是否被定义，再核对 `public_key_verify()` 是否进入 eFuse PKH 分支，最后跟踪 `secure_verify()` 的 payload 验签。`SECURE_BOOT_TEST` 与构建选项 `SUPPORT_SW_SECURE_BOOT_TEST` 的区别见[公钥校验分支](keys-and-efuse.md#u-boot-公钥校验分支)。下载与正常启动由不同阶段执行，需分别提供实际调用与失败证据。

## 当前代码中的原始日志

保留源码原拼写（包括 `faield`/`sucess`），按校验者和当前镜像名解释：

| 关键字 | 定位与下一步 |
| --- | --- |
| `read img data public_key_verify faield` / `img verify_img_public_key faield` | BL1 公钥检查失败；区分 eFuse 读失败、头公钥hash与PKH不匹配、软件头hash不一致 |
| `read img data cipher_sha256 faield` | BL1 SHA/HSM操作失败，先查CE状态和读入范围 |
| `read img data cipher_rsa_verify faield` / `verify_img_signature failed` | BL1 签名验证失败；核对位数、密钥、实际payload与签名后改写 |
| `cipher_aes_decrypto failed` | BL1 解密路径失败，核对EFEK、FEK Asset、密文映射与镜像位；错误FEK也可能直到后续验签才暴露 |
| `SPL FEK Asset created: id=...` | Asset建立日志，不等于镜像已经解密/验签通过 |
| `spl_load_images failed, loop till wdt reboot` | SPL加载失败的汇总，看前一条及镜像名，不能直接断定RSA错误 |
| `public key verify failed` | U-Boot公钥/PKH检查失败 |
| `decrypto %s image failed` | U-Boot具体镜像解密失败 |
| `%s image verify failed` | U-Boot对指定镜像RSA验证失败 |
| `secboot verify is enabled, CONFIG option is not match` | 设备/镜像要求验签，但U-Boot未编入相应能力；检查最终.config及复用FDL2构建 |
| `invalid FEK id in normal boot` | 正常启动没有收到有效FEK Asset，追查SPL创建/共享IRAM状态 |
| `FDL FEK Asset creation failed` | FDL模式重建Asset失败，核对设备状态、EFEK读取及cipher返回值 |

BootROM `BS/DS` trace 的字段序号和位掩码必须来自匹配版本的 AXHELIX ROM 定义。字段位置和错误码按当前匹配定义核对。缺定义时列明缺口并保留原日志。

## 验收分层

1. **源码/产物**：确认各阶段真实校验调用、最终.config、头SW位、RSA位数与PKH；每个实际AXP映射对应本次产物。加密时检查cipher位及所有正常启动组件选择。
2. **未烧硬件位的软件测试**：启用明确的软件测试配置，确认ATF/OP-TEE/U-Boot/Kernel/DTB按实际链成功；逐个篡改受保护payload，记录负责阶段和失败。公钥hash自校验并非硬件根信任，不把软件拒绝测试等同硬件绑定。
3. **专用测试芯片的硬件强制测试**：在具体不可逆操作获授权且依赖项已验证后，确认BootROM对SPL/FDL1及FDL1对后级的拒绝行为，公钥不匹配与签名破坏分别测试。Download使用匹配PKH的签名FDL，接口可握手不等于能够执行FDL。
4. **密文/恢复**：实际密文包启动，验证FEK Asset跨阶段传递；确认恢复Download包可用。A/B分别验证，并确认失败后的slot选择/回退不绕过验签。
5. **可选完整性机制**：dm-verity核对签名root hash、Linux映射与读取破坏块的错误；防回滚核对版本单调策略和已签名旧包拒绝。不能由正常启动成功推断这些机制有效。

篡改测试只使用复制出的测试镜像和获授权设备，先记录原始SHA256和具体改动范围；避免直接改生产包或签名后重新生成签名而失去负例意义。只读咨询仅分析已有证据；构建、板测和烧写按使用者明确授权的任务范围执行。
